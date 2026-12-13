"""Pydantic 请求/响应模型 —— 闲鱼商品抓取系统。"""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict, Field


# ============================================================
# 搜索关键词
# ============================================================

class SearchKeyword(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    keyword: str
    search_count: int
    last_searched_at: datetime
    created_at: datetime


class SearchKeywordCreate(BaseModel):
    keyword: str = Field(..., min_length=1, max_length=200)


# ============================================================
# 爬虫任务
# ============================================================

class SearchTask(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    keyword: str
    source: str
    page_count: int
    items_fetched: int
    items_new: int
    items_updated: int
    status: str  # running / completed / failed
    error_message: Optional[str] = None
    started_at: datetime
    finished_at: Optional[datetime] = None
    duration_ms: Optional[int] = None


class SearchTaskCreate(BaseModel):
    keyword: str = Field(..., min_length=1, max_length=200)
    page_count: int = Field(1, ge=1, le=10)
    only_personal: bool = Field(True, description="只抓个人卖家，过滤二手商家/贩子（通过闲鱼官方『个人闲置』筛选）")


# ============================================================
# 商品（带快照）
# ============================================================

class ProductSnapshot(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    snapshot_at: datetime
    price: float
    status: Optional[str] = None


class Product(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: str
    title: str
    description: Optional[str] = None
    price: float
    price_original: Optional[float] = None
    condition: Optional[str] = None
    seller_nickname: Optional[str] = None
    location: Optional[str] = None
    category: Optional[str] = None
    item_url: Optional[str] = None
    cover_image: Optional[str] = None
    status: str
    views_count: Optional[int] = None
    favorite_count: Optional[int] = None
    review_count: Optional[int] = None
    good_rate: Optional[float] = None
    is_fish_shop: bool = False
    first_seen_at: datetime
    last_seen_at: datetime
    last_price_change_at: Optional[datetime] = None


class ProductWithHistory(Product):
    """商品详情 + 价格历史"""
    snapshots: List[ProductSnapshot] = []
    price_change_count: int = 0
    min_price: Optional[float] = None
    max_price: Optional[float] = None


class ProductListResponse(BaseModel):
    items: List[Product]
    total: int
    page: int
    page_size: int


# ============================================================
# 爬虫登录/状态
# ============================================================

class CrawlerStatus(BaseModel):
    source: str
    cookies_valid: bool
    last_login_at: Optional[datetime] = None
    last_crawl_at: Optional[datetime] = None
    total_products: int
    total_tasks: int


class CrawlerLoginResult(BaseModel):
    success: bool
    message: str
    cookies_saved: bool = False


# ============================================================
# 搜索结果预览（爬虫实时返回）
# ============================================================

class CrawlerResult(BaseModel):
    task_id: int
    keyword: str
    status: str
    items_fetched: int
    items_new: int
    items_updated: int
    duration_ms: Optional[int] = None
    error: Optional[str] = None
    preview: List[dict] = Field(default_factory=list, description="前5个商品的预览")


# ============================================================
# 统计/趋势
# ============================================================

class PriceTrendPoint(BaseModel):
    date: str
    avg_price: float
    min_price: float
    max_price: float
    count: int


class PriceTrendResponse(BaseModel):
    keyword: str
    data: List[PriceTrendPoint]


class CategoryStats(BaseModel):
    category: str
    count: int
    avg_price: Optional[float] = None
    min_price: Optional[float] = None
    max_price: Optional[float] = None


class DashboardStats(BaseModel):
    total_products: int
    total_snapshots: int
    total_keywords: int
    total_tasks: int
    products_active: int
    products_sold: int
    avg_all_price: Optional[float] = None
    top_keywords: List[dict]
    top_categories: List[CategoryStats]
    recent_tasks: List[SearchTask]


# ============================================================
# 价格区间监控
# ============================================================

class PriceMonitorBase(BaseModel):
    keyword: str = Field(..., min_length=1, max_length=200, description="要监控的商品关键词")
    min_price: float = Field(..., ge=0, description="价格下限（元）")
    max_price: float = Field(..., gt=0, description="价格上限（元）")
    description: Optional[str] = Field(None, max_length=500)


class PriceMonitorCreate(PriceMonitorBase):
    pass


class PriceMonitorUpdate(BaseModel):
    keyword: Optional[str] = Field(None, min_length=1, max_length=200)
    min_price: Optional[float] = Field(None, ge=0)
    max_price: Optional[float] = Field(None, gt=0)
    description: Optional[str] = None
    is_active: Optional[bool] = None


class LowestPriceInfo(BaseModel):
    """区间内最低价商品信息"""
    product_id: int
    item_id: str
    title: str
    price: float
    seller_nickname: Optional[str] = None
    location: Optional[str] = None
    item_url: Optional[str] = None
    cover_image: Optional[str] = None


class PriceMonitor(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    keyword: str
    min_price: float
    max_price: float
    description: Optional[str] = None
    is_active: bool
    current_min_price: Optional[float] = None
    current_min_product_id: Optional[int] = None
    lowest_ever_price: Optional[float] = None
    last_checked_at: Optional[datetime] = None
    total_items_in_range: int
    created_at: datetime
    updated_at: datetime


class PriceMonitorDetail(PriceMonitor):
    """监控详情 + 最低价商品信息 + 区间内商品列表"""
    lowest_product: Optional[LowestPriceInfo] = None
    products_in_range: List[Product] = Field(default_factory=list, description="区间内所有商品（按价格升序）")


class PriceMonitorCheckResult(BaseModel):
    """手动触发检查的返回"""
    monitor_id: int
    keyword: str
    min_price: float
    max_price: float
    items_found: int
    current_min_price: Optional[float] = None
    lowest_product: Optional[LowestPriceInfo] = None
    lowest_price_changed: bool = False
    message: str


# ============================================================
# 两步式搜索：预览 → 筛选 → 确认入库
# ============================================================

class SearchCommitPayload(BaseModel):
    """确认入库的筛选条件：item_ids（显式选中） 或 min_price/max_price（价格区间）"""
    preview_id: int = Field(..., gt=0, description="预览会话 ID")
    item_ids: Optional[List[str]] = Field(None, description="显式选中的 item_id 列表")
    min_price: Optional[float] = Field(None, ge=0, description="价格下限")
    max_price: Optional[float] = Field(None, gt=0, description="价格上限")
