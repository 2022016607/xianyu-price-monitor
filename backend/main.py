"""API 路由层 —— 闲鱼商品抓取 + 搜索 + 分析系统。"""
import sys, os
from datetime import datetime
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, HTTPException, Query, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

# 确保能 import backend 模块
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend import models, schemas, crud
from backend.database import engine, get_db, ensure_preview_columns, ensure_product_columns
from backend.crawler import XianyuCrawler, LOGIN_READY, LOGIN_CONFIRM


# =====================================================================
# 启动生命周期 —— 自动建表 + 补列迁移
# =====================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    models.Base.metadata.create_all(bind=engine)
    ensure_preview_columns()
    ensure_product_columns()
    print("Database tables ensured.")
    yield

app = FastAPI(
    title="闲鱼商品抓取分析系统",
    description="基于 Playwright 的闲鱼爬虫 + SQLite 存储 + 价格趋势分析",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS —— 开发时前端跑 5174，允许跨域
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =====================================================================
# 健康检查
# =====================================================================

@app.get("/api/health", tags=["System"])
def health():
    return {"status": "ok", "version": "1.0.0", "source": "xianyu"}


# =====================================================================
# 爬虫登录 & 状态
# =====================================================================

@app.get("/api/crawler/status", response_model=schemas.CrawlerStatus, tags=["Crawler"])
def crawler_status(db: Session = Depends(get_db)):
    cfg = crud.get_or_create_config(db)
    total_products = db.query(models.Product).count()
    total_tasks = db.query(models.SearchTask).count()
    return schemas.CrawlerStatus(
        source=cfg.source,
        cookies_valid=bool(cfg.cookies_valid),
        last_login_at=cfg.last_login_at,
        last_crawl_at=cfg.last_crawl_at,
        total_products=total_products,
        total_tasks=total_tasks,
    )


@app.post("/api/crawler/login", response_model=schemas.CrawlerLoginResult, tags=["Crawler"])
def crawler_login(db: Session = Depends(get_db)):
    """打开有头浏览器让用户手动登录闲鱼，cookie 自动保存。"""
    crawler = XianyuCrawler(db)
    result = crawler.login()
    return schemas.CrawlerLoginResult(**result)


# =====================================================================
# 触发搜索爬取
# =====================================================================

_crawler_running = False  # 简单互斥：一次只跑一个爬虫任务

@app.post("/api/search", response_model=schemas.CrawlerResult, tags=["Crawler"])
def trigger_search(payload: schemas.SearchTaskCreate, db: Session = Depends(get_db)):
    global _crawler_running
    if _crawler_running:
        raise HTTPException(409, "爬虫正在运行中，请稍后再试")

    _crawler_running = True
    try:
        crawler = XianyuCrawler(db)
        result = crawler.search(payload.keyword, page_count=payload.page_count,
                                only_personal=payload.only_personal)
        return schemas.CrawlerResult(**result)
    finally:
        _crawler_running = False


# =====================================================================
# 两步式：搜索预览 → 筛选 → 确认入库
# =====================================================================

@app.post("/api/search-preview", tags=["Preview"])
def search_preview(payload: schemas.SearchTaskCreate, db: Session = Depends(get_db)):
    """只抓不存：打开闲鱼搜索页面 → 返回预览商品列表 + 价格范围。
    用户筛选条件（价格区间）通过后续 /api/search-commit 提交。"""
    global _crawler_running
    if _crawler_running:
        raise HTTPException(409, "爬虫正在运行中")

    _crawler_running = True
    try:
        crawler = XianyuCrawler(db)
        raw = crawler.fetch_products_raw(payload.keyword, payload.page_count,
                                         only_personal=payload.only_personal)
    finally:
        _crawler_running = False

    # 无论成功失败都建一条 PreviewSession 供后续 commit 使用
    import json as _json
    session = models.PreviewSession(
        keyword=payload.keyword,
        items_json=_json.dumps(raw["items"], ensure_ascii=False),
        item_count=len(raw["items"]),
        price_min=raw.get("price_min"),
        price_max=raw.get("price_max"),
        market_price_min=raw.get("market_price_min"),
        market_price_max=raw.get("market_price_max"),
        num_found=raw.get("num_found"),
        cookies_valid=raw.get("cookies_valid", raw["status"] != "failed"),
        error_message=raw.get("error"),
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    return {
        "preview_id": session.id,
        "keyword": payload.keyword,
        "status": raw["status"],
        "error": raw.get("error"),
        "items": raw["items"],              # 完整列表，前端本地筛选
        "item_count": len(raw["items"]),
        "price_min": raw.get("price_min"),  # 本次抓取结果的价格范围
        "price_max": raw.get("price_max"),
        "price_avg": raw.get("price_avg"),      # 本次抓取真实均价
        "price_median": raw.get("price_median"),  # 本次抓取真实中位数
        "market_price_min": raw.get("market_price_min"),  # 闲鱼官方全网行情价
        "market_price_max": raw.get("market_price_max"),
        "num_found": raw.get("num_found"),
        "has_next_page": raw.get("has_next_page", False),
        "duration_ms": raw.get("duration_ms"),
        "cookies_valid": raw.get("cookies_valid", raw["status"] != "failed"),
    }


@app.post("/api/search-commit", tags=["Preview"])
def search_commit(
    payload: schemas.SearchCommitPayload,
    db: Session = Depends(get_db),
):
    """确认入库：接收 preview_id + 筛选条件 → 从预览里挑商品 → upsert 到正式 products 表。
    筛选条件：min_price / max_price（价格区间），或者 item_ids（显式选中的 ID 列表）。
    二者至少提供一个。"""
    session = db.query(models.PreviewSession).filter(models.PreviewSession.id == payload.preview_id).first()
    if not session:
        raise HTTPException(404, "Preview session not found")
    if session.committed_at:
        raise HTTPException(400, "该预览已确认入库，请重新搜索")

    import json as _json
    try:
        all_items = _json.loads(session.items_json)
    except Exception:
        raise HTTPException(400, "预览数据损坏")

    # 筛选
    selected = all_items
    if payload.item_ids:
        id_set = set(payload.item_ids)
        selected = [p for p in selected if p["item_id"] in id_set]
    if payload.min_price is not None:
        selected = [p for p in selected if p.get("price", 0) >= payload.min_price]
    if payload.max_price is not None:
        selected = [p for p in selected if p.get("price", 0) <= payload.max_price]

    if not selected:
        raise HTTPException(400, "筛选后没有任何商品，请调整价格区间")

    # 建 SearchTask 记录
    task = models.SearchTask(
        keyword=session.keyword,
        source="xianyu",
        page_count=1,
        status="running",
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # upsert 入库 —— 复用 XianyuCrawler._upsert_products
    crawler = XianyuCrawler(db)
    items_new, items_updated = crawler._upsert_products(task, selected)

    task.items_fetched = len(selected)
    task.items_new = items_new
    task.items_updated = items_updated
    task.status = "completed"
    task.finished_at = datetime.utcnow()
    task.duration_ms = 0
    db.commit()

    # 触发关键词统计 + 活跃监控检查
    try:
        crawler._touch_keyword(session.keyword)
    except Exception:
        pass
    try:
        crud.check_all_active_monitors(db)
    except Exception:
        pass

    # 标记 preview session 已提交
    session.committed_at = datetime.utcnow()
    db.commit()

    return {
        "preview_id": session.id,
        "task_id": task.id,
        "keyword": session.keyword,
        "items_selected": len(selected),
        "items_new": items_new,
        "items_updated": items_updated,
        "message": f"已将 {len(selected)} 件商品（新增 {items_new}，更新 {items_updated}）纳入数据库",
    }


@app.get("/api/preview/{preview_id}", tags=["Preview"])
def get_preview(preview_id: int, db: Session = Depends(get_db)):
    """查看某个预览会话的商品（已提交或未提交都能看）"""
    session = db.query(models.PreviewSession).filter(models.PreviewSession.id == preview_id).first()
    if not session:
        raise HTTPException(404, "Preview session not found")
    import json as _json
    items = _json.loads(session.items_json)
    return {
        "preview_id": session.id,
        "keyword": session.keyword,
        "items": items,
        "item_count": session.item_count,
        "price_min": session.price_min,
        "price_max": session.price_max,
        "committed": session.committed_at is not None,
        "committed_at": session.committed_at,
        "created_at": session.created_at,
    }


# =====================================================================
# 商品查询
# =====================================================================

@app.get("/api/products", response_model=schemas.ProductListResponse, tags=["Products"])
def list_products(
    keyword: str | None = None,
    category: str | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    status: str | None = None,
    seller: str | None = None,
    sort_by: str = Query("price_asc", pattern="^(price_asc|price_desc|newest)$"),
    only_personal: bool = Query(True, description="只看个人卖家，过滤商家/贩子"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    items, total = crud.search_products(
        db, keyword, category, min_price, max_price,
        status, seller, sort_by,
        only_personal=only_personal, page=page, page_size=page_size,
    )
    return schemas.ProductListResponse(
        items=[schemas.Product.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@app.get("/api/products/{product_id}", response_model=schemas.ProductWithHistory, tags=["Products"])
def get_product(product_id: int, db: Session = Depends(get_db)):
    result = crud.get_product_with_history(db, product_id)
    if not result:
        raise HTTPException(404, f"Product {product_id} not found")
    p = result["product"]
    return schemas.ProductWithHistory(
        id=p.id, item_id=p.item_id, title=p.title, description=p.description,
        price=p.price, price_original=p.price_original,
        condition=p.condition, seller_nickname=p.seller_nickname,
        location=p.location, category=p.category,
        item_url=p.item_url, cover_image=p.cover_image,
        status=p.status, views_count=p.views_count,
        favorite_count=p.favorite_count,
        review_count=p.review_count, good_rate=p.good_rate,
        is_fish_shop=bool(p.is_fish_shop),
        first_seen_at=p.first_seen_at, last_seen_at=p.last_seen_at,
        last_price_change_at=p.last_price_change_at,
        snapshots=[schemas.ProductSnapshot.model_validate(s) for s in result["snapshots"]],
        price_change_count=result["price_change_count"],
        min_price=result["min_price"], max_price=result["max_price"],
    )


# =====================================================================
# 任务 & 关键词历史
# =====================================================================

@app.get("/api/tasks", response_model=list[schemas.SearchTask], tags=["Tasks"])
def list_tasks(limit: int = Query(30, ge=1, le=200), db: Session = Depends(get_db)):
    return crud.list_tasks(db, limit)


@app.get("/api/tasks/{task_id}", response_model=schemas.SearchTask, tags=["Tasks"])
def get_task(task_id: int, db: Session = Depends(get_db)):
    t = crud.get_task(db, task_id)
    if not t:
        raise HTTPException(404, f"Task {task_id} not found")
    return t


@app.get("/api/keywords", response_model=list[schemas.SearchKeyword], tags=["Keywords"])
def list_keywords(limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db)):
    return crud.list_keywords(db, limit)


# =====================================================================
# 统计 & 趋势
# =====================================================================

@app.get("/api/statistics/dashboard", response_model=schemas.DashboardStats, tags=["Statistics"])
def dashboard(db: Session = Depends(get_db)):
    stats = crud.dashboard_stats(db)
    # recent_tasks 需要手动转换
    recent = stats.pop("recent_tasks", [])
    stats["recent_tasks"] = [schemas.SearchTask.model_validate(t) for t in recent]
    return schemas.DashboardStats(**stats)


@app.get("/api/statistics/trend", response_model=schemas.PriceTrendResponse, tags=["Statistics"])
def price_trend(
    keyword: str = Query(..., description="搜索关键词"),
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
):
    return crud.price_trend(db, keyword, days)


@app.get("/api/statistics/categories", tags=["Statistics"])
def category_stats(db: Session = Depends(get_db)):
    stats = crud.dashboard_stats(db)
    return {"categories": stats["top_categories"]}


# =====================================================================
# 价格区间监控 —— 自动发现最低价
# =====================================================================

@app.get("/api/monitors", response_model=list[schemas.PriceMonitor], tags=["Monitors"])
def list_monitors(
    active_only: bool = Query(True, description="只显示启用的监控"),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    return crud.list_monitors(db, active_only, limit)


@app.post("/api/monitors", response_model=schemas.PriceMonitorCheckResult, tags=["Monitors"])
def create_monitor(payload: schemas.PriceMonitorCreate, db: Session = Depends(get_db)):
    """创建价格监控区间，创建后立即自动检查一次最低价"""
    if payload.min_price >= payload.max_price:
        raise HTTPException(400, "min_price 必须小于 max_price")
    m = crud.create_monitor(db, payload)
    return schemas.PriceMonitorCheckResult(**crud.check_monitor_lowest(db, m.id))


@app.get("/api/monitors/{monitor_id}", response_model=schemas.PriceMonitorDetail, tags=["Monitors"])
def get_monitor_detail(monitor_id: int, db: Session = Depends(get_db)):
    try:
        result = crud.get_monitor_with_details(db, monitor_id)
    except ValueError as e:
        raise HTTPException(404, str(e))
    m = result["monitor"]
    return schemas.PriceMonitorDetail(
        id=m.id, keyword=m.keyword, min_price=m.min_price, max_price=m.max_price,
        description=m.description, is_active=m.is_active,
        current_min_price=m.current_min_price, current_min_product_id=m.current_min_product_id,
        lowest_ever_price=m.lowest_ever_price, last_checked_at=m.last_checked_at,
        total_items_in_range=m.total_items_in_range,
        created_at=m.created_at, updated_at=m.updated_at,
        lowest_product=result["lowest_product"],
        products_in_range=[schemas.Product.model_validate(p) for p in result["products_in_range"]],
    )


@app.put("/api/monitors/{monitor_id}", response_model=schemas.PriceMonitor, tags=["Monitors"])
def update_monitor(monitor_id: int, payload: schemas.PriceMonitorUpdate, db: Session = Depends(get_db)):
    try:
        return crud.update_monitor(db, monitor_id, payload)
    except ValueError as e:
        raise HTTPException(404, str(e))


@app.delete("/api/monitors/{monitor_id}", tags=["Monitors"])
def delete_monitor(monitor_id: int, db: Session = Depends(get_db)):
    ok = crud.delete_monitor(db, monitor_id)
    if not ok:
        raise HTTPException(404, "Monitor not found")
    return {"status": "ok", "deleted": monitor_id}


@app.post("/api/monitors/{monitor_id}/check", response_model=schemas.PriceMonitorCheckResult, tags=["Monitors"])
def trigger_monitor_check(monitor_id: int, db: Session = Depends(get_db)):
    """手动触发：重新扫描这个区间，发现最低价"""
    try:
        return schemas.PriceMonitorCheckResult(**crud.check_monitor_lowest(db, monitor_id))
    except ValueError as e:
        raise HTTPException(404, str(e))


@app.post("/api/monitors/check-all", response_model=list[dict], tags=["Monitors"])
def check_all_monitors(db: Session = Depends(get_db)):
    """批量手动检查所有活跃监控的最低价"""
    return crud.check_all_active_monitors(db)


@app.get("/api/monitors/{monitor_id}/lowest", response_model=schemas.LowestPriceInfo, tags=["Monitors"])
def get_monitor_lowest(monitor_id: int, db: Session = Depends(get_db)):
    """快捷：只拿某个监控当前最低价的商品信息"""
    try:
        result = crud.check_monitor_lowest(db, monitor_id)
    except ValueError as e:
        raise HTTPException(404, str(e))
    if not result["lowest_product"]:
        raise HTTPException(404, "该区间暂无匹配的商品")
    return schemas.LowestPriceInfo(**result["lowest_product"])


# =====================================================================
# 调试：手动触发 db rebuild
# =====================================================================

@app.post("/api/admin/rebuild-db", tags=["Admin"])
def rebuild_db(db: Session = Depends(get_db)):
    """开发时使用：清空并重建所有表（会丢失数据！）"""
    models.Base.metadata.drop_all(bind=engine)
    models.Base.metadata.create_all(bind=engine)
    return {"status": "ok", "message": "Database rebuilt"}


@app.post("/api/crawler/login-confirm", tags=["Crawler"])
def confirm_manual_login():
    """Local desktop app: ask the browser-owning thread to save its session."""
    if not LOGIN_READY.is_set():
        raise HTTPException(status_code=409, detail="登录窗口尚未就绪或已关闭，请稍候再试")
    LOGIN_CONFIRM.set()
    return {"message": "已请求保存，请等待登录窗口关闭；如仍未关闭，请检查闲鱼页面是否成功加载"}
