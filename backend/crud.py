"""CRUD —— 闲鱼商品抓取系统的数据库查询操作。"""
from datetime import datetime, timedelta
from typing import Optional, List
from sqlalchemy.orm import Session
from sqlalchemy import func, or_, desc, and_

from . import models, schemas


# =====================================================================
# Product 查询（支持关键词、价格区间、分类、排序、分页）
# =====================================================================

def search_products(
    db: Session,
    keyword: Optional[str] = None,
    category: Optional[str] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    status: Optional[str] = None,
    seller_nickname: Optional[str] = None,
    sort_by: str = "price_asc",  # price_asc / price_desc / newest
    only_personal: bool = False,
    page: int = 1,
    page_size: int = 20,
):
    q = db.query(models.Product)

    if only_personal:
        # 过滤明确的商家：鱼小铺 或 评价数>=200；无画像的（review_count 为空）保留
        q = q.filter(
            (models.Product.is_fish_shop == False)  # noqa: E712
            & ((models.Product.review_count.is_(None)) | (models.Product.review_count < 200))
        )

    if keyword:
        q = q.filter(or_(
            models.Product.title.ilike(f"%{keyword}%"),
            models.Product.description.ilike(f"%{keyword}%") if models.Product.description is not None else False,
        ))
    if category:
        q = q.filter(models.Product.category.ilike(f"%{category}%"))
    if min_price is not None:
        q = q.filter(models.Product.price >= min_price)
    if max_price is not None:
        q = q.filter(models.Product.price <= max_price)
    if status:
        q = q.filter(models.Product.status == status)
    if seller_nickname:
        q = q.filter(models.Product.seller_nickname.ilike(f"%{seller_nickname}%"))

    # 排序
    if sort_by == "price_desc":
        q = q.order_by(models.Product.price.desc())
    elif sort_by == "newest":
        q = q.order_by(models.Product.last_seen_at.desc())
    else:  # price_asc
        q = q.order_by(models.Product.price.asc())

    total = q.count()
    items = q.offset((page - 1) * page_size).limit(page_size).all()

    return items, total


def get_product(db: Session, product_id: int) -> Optional[models.Product]:
    return db.query(models.Product).filter(models.Product.id == product_id).first()


def get_product_with_history(db: Session, product_id: int) -> Optional[dict]:
    product = get_product(db, product_id)
    if not product:
        return None
    snapshots = db.query(models.ProductSnapshot)\
        .filter_by(product_id=product_id)\
        .order_by(models.ProductSnapshot.snapshot_at.asc())\
        .all()
    prices = [s.price for s in snapshots]
    price_changes = sum(1 for i in range(1, len(prices)) if prices[i] != prices[i - 1])
    return {
        "product": product,
        "snapshots": snapshots,
        "price_change_count": price_changes,
        "min_price": min(prices) if prices else product.price,
        "max_price": max(prices) if prices else product.price,
    }


# =====================================================================
# Task / Keyword / Config 查询
# =====================================================================

def list_tasks(db: Session, limit: int = 30):
    return db.query(models.SearchTask)\
        .order_by(models.SearchTask.started_at.desc())\
        .limit(limit).all()


def get_task(db: Session, task_id: int):
    return db.query(models.SearchTask).filter_by(id=task_id).first()


def list_keywords(db: Session, limit: int = 50):
    return db.query(models.SearchKeyword)\
        .order_by(models.SearchKeyword.search_count.desc())\
        .limit(limit).all()


def get_or_create_config(db: Session) -> models.CrawlerConfig:
    cfg = db.query(models.CrawlerConfig).filter_by(source="xianyu").first()
    if not cfg:
        cfg = models.CrawlerConfig(source="xianyu")
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


# =====================================================================
# 统计 / 趋势
# =====================================================================

def dashboard_stats(db: Session) -> dict:
    total_products = db.query(func.count(models.Product.id)).scalar() or 0
    total_snapshots = db.query(func.count(models.ProductSnapshot.id)).scalar() or 0
    total_keywords = db.query(func.count(models.SearchKeyword.id)).scalar() or 0
    total_tasks = db.query(func.count(models.SearchTask.id)).scalar() or 0
    products_active = db.query(func.count(models.Product.id))\
        .filter(models.Product.status == "active").scalar() or 0
    products_sold = db.query(func.count(models.Product.id))\
        .filter(models.Product.status.in_(["sold", "offline"])).scalar() or 0
    avg_price_row = db.query(func.avg(models.Product.price)).scalar()
    avg_all_price = round(float(avg_price_row), 2) if avg_price_row else None

    top_keywords = db.query(models.SearchKeyword)\
        .order_by(models.SearchKeyword.search_count.desc())\
        .limit(10).all()

    top_keywords_list = [
        {"keyword": kw.keyword, "count": kw.search_count,
         "last_searched_at": kw.last_searched_at.isoformat() if kw.last_searched_at else None}
        for kw in top_keywords
    ]

    # 分类统计
    category_rows = db.query(
        models.Product.category,
        func.count(models.Product.id).label("count"),
        func.avg(models.Product.price).label("avg"),
        func.min(models.Product.price).label("min"),
        func.max(models.Product.price).label("max"),
    ).filter(models.Product.category.isnot(None))\
     .group_by(models.Product.category)\
     .order_by(desc("count"))\
     .limit(20).all()

    top_categories = [
        {
            "category": row[0],
            "count": row[1],
            "avg_price": round(float(row[2]), 2) if row[2] else None,
            "min_price": round(float(row[3]), 2) if row[3] else None,
            "max_price": round(float(row[4]), 2) if row[4] else None,
        }
        for row in category_rows
    ]

    recent_tasks = db.query(models.SearchTask)\
        .order_by(models.SearchTask.started_at.desc())\
        .limit(10).all()

    return {
        "total_products": total_products,
        "total_snapshots": total_snapshots,
        "total_keywords": total_keywords,
        "total_tasks": total_tasks,
        "products_active": products_active,
        "products_sold": products_sold,
        "avg_all_price": avg_all_price,
        "top_keywords": top_keywords_list,
        "top_categories": top_categories,
        "recent_tasks": recent_tasks,
    }


def price_trend(db: Session, keyword: str, days: int = 30) -> dict:
    """某关键词下商品的价格趋势（按天聚合）。"""
    since = datetime.utcnow() - timedelta(days=days)

    # 先找到匹配关键词的所有商品
    product_ids = [p[0] for p in db.query(models.Product.id)\
        .filter(models.Product.title.ilike(f"%{keyword}%")).all()]

    if not product_ids:
        return {"keyword": keyword, "data": []}

    # 按天聚合快照
    # SQLite: strftime('%Y-%m-%d', snapshot_at)
    from sqlalchemy import func as sa_func
    snapshots = db.query(
        sa_func.strftime("%Y-%m-%d", models.ProductSnapshot.snapshot_at).label("date"),
        func.avg(models.ProductSnapshot.price).label("avg_price"),
        func.min(models.ProductSnapshot.price).label("min_price"),
        func.max(models.ProductSnapshot.price).label("max_price"),
        func.count(models.ProductSnapshot.id).label("count"),
    ).filter(
        models.ProductSnapshot.product_id.in_(product_ids),
        models.ProductSnapshot.snapshot_at >= since,
    ).group_by("date").order_by("date").all()

    data = []
    for row in snapshots:
        data.append({
            "date": row[0],
            "avg_price": round(float(row[1]), 2) if row[1] else 0,
            "min_price": round(float(row[2]), 2) if row[2] else 0,
            "max_price": round(float(row[3]), 2) if row[3] else 0,
            "count": row[4],
        })

    return {"keyword": keyword, "data": data}


# =====================================================================
# 价格监控
# =====================================================================

def list_monitors(db: Session, active_only: bool = True, limit: int = 100) -> list[models.PriceMonitor]:
    q = db.query(models.PriceMonitor)
    if active_only:
        q = q.filter(models.PriceMonitor.is_active == True)
    return q.order_by(models.PriceMonitor.updated_at.desc()).limit(limit).all()


def get_monitor(db: Session, monitor_id: int) -> models.PriceMonitor | None:
    return db.query(models.PriceMonitor).filter(models.PriceMonitor.id == monitor_id).first()


def create_monitor(db: Session, data: schemas.PriceMonitorCreate) -> models.PriceMonitor:
    # 验证 min < max
    if data.min_price >= data.max_price:
        raise ValueError("min_price 必须小于 max_price")
    m = models.PriceMonitor(
        keyword=data.keyword.strip(),
        min_price=data.min_price,
        max_price=data.max_price,
        description=data.description,
    )
    db.add(m)
    db.commit()
    db.refresh(m)
    # 创建后立即做一次检查
    _run_monitor_check(db, m)
    return m


def update_monitor(db: Session, monitor_id: int, data: schemas.PriceMonitorUpdate) -> models.PriceMonitor:
    m = get_monitor(db, monitor_id)
    if not m:
        raise ValueError("Monitor not found")
    update_data = data.model_dump(exclude_unset=True)
    for k, v in update_data.items():
        setattr(m, k, v)
    db.commit()
    db.refresh(m)
    # 更新后重新检查
    _run_monitor_check(db, m)
    return m


def delete_monitor(db: Session, monitor_id: int) -> bool:
    m = get_monitor(db, monitor_id)
    if not m:
        return False
    db.delete(m)
    db.commit()
    return True


def _find_items_in_range(db: Session, keyword: str, min_price: float, max_price: float) -> list[models.Product]:
    """在 products 表中找：标题包含关键词 AND 价格在区间内 AND status=active"""
    return (
        db.query(models.Product)
        .filter(models.Product.title.ilike(f"%{keyword.strip()}%"))
        .filter(models.Product.price >= min_price)
        .filter(models.Product.price <= max_price)
        .filter(models.Product.status == "active")
        .order_by(models.Product.price.asc())
        .all()
    )


def _run_monitor_check(db: Session, monitor: models.PriceMonitor) -> dict:
    """内部：检查某个监控的当前最低价，更新 monitor 记录。返回变更信息。"""
    now = datetime.utcnow()
    items = _find_items_in_range(db, monitor.keyword, monitor.min_price, monitor.max_price)

    old_min = monitor.current_min_price
    new_min_price = items[0].price if items else None
    lowest_product_id = items[0].id if items else None

    monitor.current_min_price = new_min_price
    monitor.current_min_product_id = lowest_product_id
    monitor.total_items_in_range = len(items)
    monitor.last_checked_at = now

    # 更新历史最低
    if new_min_price is not None:
        if monitor.lowest_ever_price is None or new_min_price < monitor.lowest_ever_price:
            monitor.lowest_ever_price = new_min_price

    db.commit()
    db.refresh(monitor)

    return {
        "items_found": len(items),
        "new_min_price": new_min_price,
        "old_min_price": old_min,
        "changed": old_min != new_min_price,
    }


def check_monitor_lowest(db: Session, monitor_id: int) -> dict:
    """手动触发检查，返回 PriceMonitorCheckResult 格式的 dict"""
    m = get_monitor(db, monitor_id)
    if not m:
        raise ValueError("Monitor not found")

    result = _run_monitor_check(db, m)

    lowest_product = None
    if result["new_min_price"] is not None and m.current_min_product_id:
        p = db.query(models.Product).filter(models.Product.id == m.current_min_product_id).first()
        if p:
            lowest_product = {
                "product_id": p.id,
                "item_id": p.item_id,
                "title": p.title,
                "price": p.price,
                "seller_nickname": p.seller_nickname,
                "location": p.location,
                "item_url": p.item_url,
                "cover_image": p.cover_image,
            }

    return {
        "monitor_id": m.id,
        "keyword": m.keyword,
        "min_price": m.min_price,
        "max_price": m.max_price,
        "items_found": result["items_found"],
        "current_min_price": result["new_min_price"],
        "lowest_product": lowest_product,
        "lowest_price_changed": result["changed"],
        "message": (
            f"在 {m.min_price}~{m.max_price} 区间内找到 {result['items_found']} 件商品"
            + (f"，当前最低价 ¥{result['new_min_price']:.2f}" if result["new_min_price"] is not None else "，暂无匹配商品")
        ),
    }


def check_all_active_monitors(db: Session) -> list[dict]:
    """爬虫爬完后的钩子：批量检查所有活跃监控"""
    monitors = db.query(models.PriceMonitor).filter(models.PriceMonitor.is_active == True).all()
    results = []
    for m in monitors:
        r = _run_monitor_check(db, m)
        results.append({
            "monitor_id": m.id, "keyword": m.keyword,
            "items_found": r["items_found"], "min": r["new_min_price"],
            "changed": r["changed"],
        })
    return results


def get_monitor_with_details(db: Session, monitor_id: int) -> dict:
    """获取监控详情 + 最低价商品 + 区间内所有商品"""
    m = get_monitor(db, monitor_id)
    if not m:
        raise ValueError("Monitor not found")

    items = _find_items_in_range(db, m.keyword, m.min_price, m.max_price)

    lowest_product = None
    if items:
        p = items[0]
        lowest_product = {
            "product_id": p.id, "item_id": p.item_id, "title": p.title,
            "price": p.price, "seller_nickname": p.seller_nickname,
            "location": p.location, "item_url": p.item_url, "cover_image": p.cover_image,
        }

    return {
        "monitor": m,
        "lowest_product": lowest_product,
        "products_in_range": items[:50],  # 限制 50 条
    }
