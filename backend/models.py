"""数据库模型 —— 闲鱼商品抓取 + 存储 + 价格趋势分析系统。"""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, Float, DateTime, Boolean,
    ForeignKey, UniqueConstraint, Index
)
from sqlalchemy.orm import relationship
from .database import Base


# ============================================================
# 关键词与任务
# ============================================================

class SearchKeyword(Base):
    """搜索关键词历史 —— 记录用户搜过什么"""
    __tablename__ = "search_keywords"

    id = Column(Integer, primary_key=True, autoincrement=True)
    keyword = Column(String(200), nullable=False, index=True)
    search_count = Column(Integer, default=1, doc="被搜索的次数")
    last_searched_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("keyword", name="uq_keyword"),
    )


class SearchTask(Base):
    """爬虫任务 —— 记录每次爬取的执行情况"""
    __tablename__ = "search_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    keyword = Column(String(200), nullable=False, index=True)
    source = Column(String(50), default="xianyu", doc="数据源: xianyu")
    page_count = Column(Integer, default=1, doc="爬取的页数")
    items_fetched = Column(Integer, default=0, doc="实际抓到的商品数")
    items_new = Column(Integer, default=0, doc="新增的商品数（去重后）")
    items_updated = Column(Integer, default=0, doc="价格变化的商品数")
    status = Column(String(20), default="running", doc="running/completed/failed")
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)
    duration_ms = Column(Integer, nullable=True)

    products = relationship("Product", back_populates="task")


# ============================================================
# 商品主表 + 快照（价格历史）
# ============================================================

class Product(Base):
    """闲鱼商品主表 —— 按 item_id 去重存储"""
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, autoincrement=True)
    item_id = Column(String(64), unique=True, nullable=False, index=True, doc="闲鱼原始 item_id")
    title = Column(String(300), nullable=False, index=True)
    description = Column(Text, nullable=True)
    price = Column(Float, nullable=False, index=True, doc="当前价格（元）")
    price_original = Column(Float, nullable=True, doc="原价（如果有）")
    condition = Column(String(50), nullable=True, doc="成色: 全新/95新/9成新/8成新等")
    seller_nickname = Column(String(100), nullable=True, index=True)
    seller_id = Column(String(64), nullable=True)
    location = Column(String(100), nullable=True, doc="地理位置（省市区）")
    category = Column(String(100), nullable=True, index=True, doc="分类关键词")
    item_url = Column(String(500), nullable=True)
    cover_image = Column(String(500), nullable=True)
    status = Column(String(20), default="active", doc="active/sold/offline")
    views_count = Column(Integer, nullable=True, doc="浏览量")
    favorite_count = Column(Integer, nullable=True, doc="收藏数")
    # 卖家画像：用于区分个人卖家 / 二手商家（贩子）
    review_count = Column(Integer, nullable=True, doc="卖家评价数（≈交易量，个人通常几十以下，商家动辄成百上千）")
    good_rate = Column(Float, nullable=True, doc="卖家好评率 0~100")
    is_fish_shop = Column(Boolean, default=False, doc="是否鱼小铺商家（闲鱼官方商家标识）")
    _hash = Column(String(32), nullable=True, doc="内容哈希，用于去重判断")

    # 外键
    task_id = Column(Integer, ForeignKey("search_tasks.id", ondelete="SET NULL"), nullable=True)
    first_seen_at = Column(DateTime, default=datetime.utcnow)
    last_seen_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_price_change_at = Column(DateTime, nullable=True, doc="上一次价格变化时间")

    # 关系
    task = relationship("SearchTask", back_populates="products")
    snapshots = relationship(
        "ProductSnapshot",
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ProductSnapshot.snapshot_at"
    )

    __table_args__ = (
        Index("ix_products_title_price", "title", "price"),
    )


class ProductSnapshot(Base):
    """商品快照 —— 每次爬取时记录价格/状态，用于价格趋势图"""
    __tablename__ = "product_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    snapshot_at = Column(DateTime, default=datetime.utcnow, index=True)
    price = Column(Float, nullable=False)
    status = Column(String(20), nullable=True)
    seller_nickname = Column(String(100), nullable=True)

    product = relationship("Product", back_populates="snapshots")

    __table_args__ = (
        UniqueConstraint("product_id", "snapshot_at", name="uq_product_snapshot_time"),
    )


# ============================================================
# 爬虫配置
# ============================================================

class CrawlerConfig(Base):
    """爬虫配置 —— cookie、限速、登录状态"""
    __tablename__ = "crawler_config"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source = Column(String(50), unique=True, default="xianyu")
    cookies_json = Column(Text, nullable=True, doc="Playwright cookie JSON")
    user_agent = Column(String(300), nullable=True)
    last_login_at = Column(DateTime, nullable=True)
    last_crawl_at = Column(DateTime, nullable=True)
    cookies_valid = Column(Boolean, default=False, doc="cookie 是否还有效")
    request_delay_ms = Column(Integer, default=2000, doc="每次请求间隔")
    # 通用 kv 配置（JSON）
    extra_config = Column(Text, nullable=True)


# ============================================================
# 价格区间监控 —— 自动发现最低价
# ============================================================

class PriceMonitor(Base):
    """价格区间监控 —— 用户设定关键词 + 价格范围，系统自动追踪该区间内的最低价"""
    __tablename__ = "price_monitors"

    id = Column(Integer, primary_key=True, autoincrement=True)
    keyword = Column(String(200), nullable=False, index=True, doc="关键词（会匹配 Product.title）")
    min_price = Column(Float, nullable=False, index=True, doc="价格下限")
    max_price = Column(Float, nullable=False, index=True, doc="价格上限")
    description = Column(String(500), nullable=True, doc="备注")
    is_active = Column(Boolean, default=True, doc="是否启用")

    # 自动追踪：系统计算的该区间内当前最低价
    current_min_price = Column(Float, nullable=True, doc="当前最低价（系统计算）")
    current_min_product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    lowest_ever_price = Column(Float, nullable=True, doc="历史最低（监控周期内）")

    last_checked_at = Column(DateTime, nullable=True, doc="上次检查时间")
    total_items_in_range = Column(Integer, default=0, doc="区间内命中的商品数")

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index("ix_monitor_keyword_active", "keyword", "is_active"),
    )


# ============================================================
# 爬虫预览会话 —— 两步式搜索：预览 → 筛选 → 确认入库
# ============================================================

class PreviewSession(Base):
    """爬虫预览会话 —— 抓完暂存这里，等用户筛选后再入库。24h 自动过期。"""
    __tablename__ = "preview_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    keyword = Column(String(200), nullable=False, index=True)
    items_json = Column(Text, nullable=False, doc="抓到的完整商品列表 JSON")
    item_count = Column(Integer, default=0)
    price_min = Column(Float, nullable=True, doc="本次抓取结果的价格下限（元）")
    price_max = Column(Float, nullable=True, doc="本次抓取结果的价格上限（元）")
    market_price_min = Column(Float, nullable=True, doc="闲鱼官方全网行情价下限（元）")
    market_price_max = Column(Float, nullable=True, doc="闲鱼官方全网行情价上限（元）")
    num_found = Column(Integer, nullable=True, doc="闲鱼全网在售总数")
    cookies_valid = Column(Boolean, default=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    committed_at = Column(DateTime, nullable=True, doc="已确认入库的时间")
