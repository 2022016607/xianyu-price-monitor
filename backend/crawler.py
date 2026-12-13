"""闲鱼爬虫引擎 —— Playwright + mtop API 拦截 + Cookie 持久化。

核心流程：
1. 用户登录（有头浏览器扫码）→ cookie 保存到 SQLite
2. 后续搜索自动加载 cookie → 无头模式 → 拦截 API → 解析 JSON → 入库
"""
import json, time, re, hashlib, os, logging
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Callable
from contextlib import contextmanager

import httpx
from sqlalchemy.orm import Session
from sqlalchemy import func

from . import models, crud

logger = logging.getLogger(__name__)

# Local single-worker login handshake. No cookie values are exposed to the UI.
from threading import Event, Lock
LOGIN_LOCK = Lock()
LOGIN_READY = Event()
LOGIN_CONFIRM = Event()



# Cookie 文件（备用，主要存 DB）
COOKIE_FILE = Path(__file__).parent.parent / ".xianyu_cookies.json"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


# =====================================================================
# Cookie 管理（DB + 文件双写）
# =====================================================================

def get_or_create_config(db: Session) -> models.CrawlerConfig:
    """获取或创建爬虫配置记录。"""
    cfg = db.query(models.CrawlerConfig).filter_by(source="xianyu").first()
    if not cfg:
        cfg = models.CrawlerConfig(source="xianyu", user_agent=USER_AGENT)
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def load_cookies_from_db(db: Session) -> Optional[List[dict]]:
    """从 DB 加载 cookie。有 cookie JSON 就用（不看 cookies_valid 状态）。"""
    cfg = get_or_create_config(db)
    if cfg.cookies_json:
        try:
            return json.loads(cfg.cookies_json)
        except Exception:
            pass
    # fallback: 文件
    if COOKIE_FILE.exists():
        return json.loads(COOKIE_FILE.read_text(encoding="utf-8"))
    return None


def save_cookies(db: Session, cookies: List[dict]):
    """保存 cookie 到 DB + 文件。"""
    cfg = get_or_create_config(db)
    cfg.cookies_json = json.dumps(cookies, ensure_ascii=False)
    cfg.cookies_valid = True
    cfg.last_login_at = datetime.utcnow()
    db.commit()
    db.refresh(cfg)
    # 同时写文件（方便调试和手动备份）
    COOKIE_FILE.write_text(json.dumps(cookies, ensure_ascii=False, indent=2), encoding="utf-8")


def mark_cookies_invalid(db: Session):
    """标记 cookie 失效。"""
    cfg = get_or_create_config(db)
    cfg.cookies_valid = False
    db.commit()


# =====================================================================
# 闲鱼 API JSON 解析（核心数据提取）
# =====================================================================

# 闲鱼 mtop API 返回的商品字段名有多种可能
_TITLE_KEYS = ["title", "itemTitle", "item_name", "titleText", "name"]
_PRICE_KEYS = ["price", "priceWan", "priceFen", "realPrice", "priceText", "view_price"]
_ITEM_ID_KEYS = ["itemId", "item_id", "id", "itemID"]
_URL_KEYS = ["itemUrl", "url", "item_url", "detailUrl"]
_IMG_KEYS = ["picUrl", "pic", "imageUrl", "coverUrl", "cover", "imgUrl"]
_SELLER_KEYS = ["nick", "nickname", "sellerNick", "seller_nick", "userNick"]
_SELLER_ID_KEYS = ["userId", "user_id", "sellerId", "seller_id"]
_LOCATION_KEYS = ["location", "city", "area", "shippingLocation", "locationText"]
_STATUS_KEYS = ["itemStatus", "status", "itemStatusStr"]
_CATEGORY_KEYS = ["categoryName", "category", "itemCategory", "cateName"]
_VIEWS_KEYS = ["viewCount", "view_count", "views", "pv"]
_FAV_KEYS = ["favCount", "fav_count", "favorites", "collectCount"]


def _extract_first(d: dict, keys: List[str], default=None):
    for k in keys:
        if k in d:
            v = d[k]
            if v is not None and v != "":
                return v
    return default


def _parse_price(raw, unit: str = "yuan") -> Optional[float]:
    """解析闲鱼价格。

    unit: 'yuan'(默认，元) / 'fen'(分) / 'wan'(万)。
    重要：clickParam.args.price / soldPrice / displayPrice 都是「元」，
    绝对不能按数值大小猜单位（旧逻辑把 >1000 的元当成角除以 10，导致价格全错）。
    """
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        num = float(raw)
    elif isinstance(raw, str):
        s = raw.replace(',', '').replace('¥', '').replace('￥', '').strip()
        m = re.search(r'-?\d+(\.\d+)?', s)
        if not m:
            return None
        num = float(m.group())
    else:
        return None
    if unit == "fen":
        num = num / 100.0
    elif unit == "wan":
        num = num * 10000.0
    if num < 0:
        return None
    return round(num, 2)


def _extract_price(source: dict) -> Optional[float]:
    """从商品节点按字段单位提取价格（元）。"""
    # priceFen → 分
    v = _extract_first(source, ["priceFen"])
    if v is not None:
        p = _parse_price(v, unit="fen")
        if p is not None:
            return p
    # priceWan → 万
    v = _extract_first(source, ["priceWan"])
    if v is not None:
        p = _parse_price(v, unit="wan")
        if p is not None:
            return p
    # 其余默认元
    v = _extract_first(source, ["price", "realPrice", "priceText", "view_price", "displayPrice", "soldPrice"])
    if v is not None:
        p = _parse_price(v, unit="yuan")
        if p is not None:
            return p
    return None


def _find_key(obj, target: str, depth=0, max_depth=8):
    """递归查找 dict 中第一个 key == target 的值。"""
    if depth > max_depth:
        return None
    if isinstance(obj, dict):
        if target in obj:
            return obj[target]
        for v in obj.values():
            r = _find_key(v, target, depth + 1, max_depth)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find_key(v, target, depth + 1, max_depth)
            if r is not None:
                return r
    return None


def _normalize_img_url(url: str) -> str:
    """闲鱼图片 URL 统一升级为 https，避免混合内容被浏览器拦截。"""
    if url.startswith("http://"):
        return "https://" + url[len("http://"):]
    return url


def _extract_seller_profile(raw: dict) -> dict:
    """从搜索结果元素提取卖家画像：评价数、好评率、是否鱼小铺。
    用于区分个人卖家 vs 二手商家（贩子）：个人评价数通常几十以下，
    商家（贩子）动辄成百上千。

    闲鱼结构：exContent.userFishShopLabel.tagList[].data.content
              形如 "1150条评价" / "好评率35%"
              exContent.userIsUseFishShopCard 为是否鱼小铺（PC 端常为 false）。
    """
    review_count = None
    good_rate = None

    label = _find_key(raw, "userFishShopLabel")
    if isinstance(label, dict):
        for tag in label.get("tagList", []) or []:
            content = ""
            if isinstance(tag, dict):
                data = tag.get("data")
                if isinstance(data, dict):
                    content = str(data.get("content", "") or "")
                elif tag.get("content"):
                    content = str(tag.get("content", "") or "")
            if not content:
                continue
            if review_count is None:
                m = re.search(r"(\d+(?:\.\d+)?)\s*条评价", content)
                if m:
                    try:
                        review_count = int(float(m.group(1)))
                        continue
                    except ValueError:
                        pass
            if good_rate is None:
                m = re.search(r"好评率\s*(\d+(?:\.\d+)?)\s*%", content)
                if m:
                    try:
                        good_rate = float(m.group(1))
                    except ValueError:
                        pass

    is_fish_shop = False
    v = _find_key(raw, "userIsUseFishShopCard")
    if v is not None:
        is_fish_shop = str(v).strip().lower() == "true"

    return {"review_count": review_count, "good_rate": good_rate, "is_fish_shop": is_fish_shop}


def _parse_item_id(raw) -> Optional[str]:
    if raw is None:
        return None
    raw = str(raw)
    # 可能是直接的数字 ID 或带前缀
    m = re.search(r'(\d{8,})', raw)
    if m:
        return m.group(1)
    return raw


def extract_products_from_search_response(response_json: dict) -> List[dict]:
    """从闲鱼 mtop 搜索 API 返回的 JSON 中提取商品列表。

    mtop 返回结构（简化后）:
    {
      "ret": ["SUCCESS::调用成功"],
      "data": {
        "resultList": [
          {
            "itemId": "...",
            "title": "...",
            "price": "...",
            ...
          },
          ...
        ]
      }
    }
    """
    products = []
    data = response_json.get("data", {})
    if not isinstance(data, dict):
        return products

    # 尝试多种容器名称
    result_containers = [
        "resultList", "result_list", "items", "itemList", "item_list",
        "result", "list", "cardList", "cards", "searchResult", "search_result",
    ]

    raw_items = None
    for container in result_containers:
        if container in data and isinstance(data[container], list):
            raw_items = data[container]
            break
        # 嵌套一层
        for sub_key, sub_val in data.items():
            if isinstance(sub_val, dict) and container in sub_val:
                candidate = sub_val[container]
                if isinstance(candidate, list):
                    raw_items = candidate
                    break
        if raw_items:
            break

    if not raw_items:
        # 深度递归搜
        raw_items = _deep_find_items(data)

    for raw in raw_items or []:
        if not isinstance(raw, dict):
            continue

        # 递归钻取找到真正含 itemId+title 的节点
        # （闲鱼实际结构：resultList[N].data.item.main.exContent）
        source = _find_product_source(raw) or raw

        item_id = _parse_item_id(_extract_first(source, _ITEM_ID_KEYS))
        title = _extract_first(source, _TITLE_KEYS)
        # 价格：优先 clickParam.args.price（纯数字、单位元，最可靠），再从 source 字段取
        price = _find_click_param_price(raw)
        if price is None:
            price = _extract_price(source)

        # 完整商品描述：detailParams.title 通常是多行全文（标题字段反而是截断展示用）
        description = None
        dp = _find_key(raw, "detailParams")
        if isinstance(dp, dict):
            t = dp.get("title")
            if isinstance(t, str) and t.strip():
                description = t.strip()

        # 主图：递归找 picUrl（闲鱼主图字段，嵌套在 exContent 里），统一升级 https 避免混合内容
        cover_image = None
        pic = _find_key(raw, "picUrl")
        if isinstance(pic, str) and pic.startswith("http"):
            cover_image = _normalize_img_url(pic)
        elif isinstance(pic, list) and pic:
            first = pic[0]
            if isinstance(first, str) and first.startswith("http"):
                cover_image = _normalize_img_url(first)
        if not cover_image:
            v = _extract_first(source, _IMG_KEYS)
            if isinstance(v, str) and v.startswith("http"):
                cover_image = _normalize_img_url(v)

        if not item_id or not title:
            continue  # 跳过无效项

        # 卖家画像（评价数≈交易量、好评率、是否鱼小铺）—— 用于区分个人/商家
        seller_profile = _extract_seller_profile(raw)

        # 链接：用官方可直接打开的 PC 详情页格式（goofish.com/item?id=）
        extracted_url = _extract_first(source, _URL_KEYS)
        if isinstance(extracted_url, str) and extracted_url.startswith("http"):
            item_url = extracted_url
        else:
            item_url = f"https://www.goofish.com/item?id={item_id}"

        product = {
            "item_id": item_id,
            "title": title.strip() if title else "",
            "description": description,
            "price": price,
            "price_original": _parse_price(_extract_first(source, ["priceOriginal", "originPrice", "marketPrice"])),
            "condition": _extract_first(source, ["itemStatusStr", "conditionText", "newOrOld", "itemStatus"]),
            "seller_nickname": _extract_first(source, _SELLER_KEYS),
            "seller_id": _extract_first(source, _SELLER_ID_KEYS),
            "location": _extract_first(source, _LOCATION_KEYS),
            "category": _extract_first(source, _CATEGORY_KEYS),
            "item_url": item_url,
            "cover_image": cover_image,
            "status": "active",
            "views_count": _extract_first(source, _VIEWS_KEYS),
            "favorite_count": _extract_first(source, _FAV_KEYS),
            "review_count": seller_profile["review_count"],
            "good_rate": seller_profile["good_rate"],
            "is_fish_shop": seller_profile["is_fish_shop"],
        }

        # 内容哈希（用于判断除价格外是否有变化）
        content_str = json.dumps({
            "title": product["title"],
            "seller": product.get("seller_nickname"),
            "location": product.get("location"),
            "item_id": product["item_id"],
        }, sort_keys=True, ensure_ascii=False)
        product["_hash"] = hashlib.md5(content_str.encode("utf-8")).hexdigest()

        products.append(product)

    return products


def _deep_find_items(obj, depth=0, max_depth=6):
    """递归搜索 JSON 中包含 itemId 的列表。"""
    if depth > max_depth:
        return None
    if isinstance(obj, list):
        for item in obj:
            if isinstance(item, dict) and any(k in item for k in _ITEM_ID_KEYS + ["itemId"]):
                return obj
    if isinstance(obj, dict):
        for v in obj.values():
            result = _deep_find_items(v, depth + 1, max_depth)
            if result:
                return result
    return None


def _find_product_source(raw: dict, depth=0, max_depth=8) -> Optional[dict]:
    """从一个 resultList 元素递归钻取，找到最深的、同时含 itemId 和 title 的节点。
    闲鱼结构：resultList[N].data.item.main.exContent → 这里才有真正的 itemId/title。"""
    if depth > max_depth or not isinstance(raw, dict):
        return None
    best = None
    has_id = any(k in raw for k in _ITEM_ID_KEYS)
    has_title = any(k in raw for k in _TITLE_KEYS)
    if has_id and has_title:
        best = raw  # 候选，但继续往深里找更完整的
    for v in raw.values():
        deeper = None
        if isinstance(v, dict):
            deeper = _find_product_source(v, depth + 1, max_depth)
        elif isinstance(v, list):
            for item in v:
                if isinstance(item, dict):
                    deeper = _find_product_source(item, depth + 1, max_depth)
                    if deeper:
                        break
        if deeper:
            best = deeper  # 优先用更深层的
            break
    return best


def _find_click_param_price(raw: dict) -> Optional[float]:
    """兜底：从 clickParam.args.price 提取纯数字价格。
    闲鱼 exContent.price 是富文本字符串解析不了，但 clickParam.args.price 是纯数字。"""
    if not isinstance(raw, dict):
        return None
    # 先看当前层
    cp = raw.get("clickParam")
    if isinstance(cp, dict):
        args = cp.get("args")
        if isinstance(args, dict) and "price" in args:
            p = _parse_price(args["price"])
            if p is not None:
                return p
    # 递归
    for v in raw.values():
        if isinstance(v, dict):
            p = _find_click_param_price(v)
            if p is not None:
                return p
        elif isinstance(v, list):
            for item in v:
                if isinstance(item, dict):
                    p = _find_click_param_price(item)
                    if p is not None:
                        return p
    return None


# =====================================================================
# 核心爬虫类
# =====================================================================

class XianyuCrawler:
    """闲鱼爬虫 —— 封装 Playwright 浏览器生命周期和 API 拦截。"""

    def __init__(self, db: Session):
        self.db = db
        self._browser = None
        self._context = None
        self._captured_responses: List[dict] = []
        self._headless = True
        self._login_mode = False

    # ---------- Playwright 生命周期 ----------

    def _ensure_playwright(self):
        try:
            from playwright.sync_api import sync_playwright
            self._pw = sync_playwright().start()
            return True
        except ImportError:
            raise RuntimeError(
                "Playwright not installed. Run: pip install playwright && playwright install chromium"
            )

    def _open_browser(self, headless: bool = True):
        self._ensure_playwright()
        self._headless = headless
        self._browser = self._pw.chromium.launch(
            headless=headless,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ]
        )
        self._context = self._browser.new_context(
            user_agent=USER_AGENT,
            viewport={"width": 1280, "height": 900},
            locale="zh-CN",
        )
        # 加载已有 cookie
        saved = load_cookies_from_db(self.db)
        if saved:
            try:
                self._context.add_cookies(saved)
            except Exception as e:
                print(f"[crawler] Load cookies error (ignored): {e}")

    def _close_browser(self):
        if self._context:
            self._context.close()
        if self._browser:
            self._browser.close()
        if hasattr(self, "_pw"):
            self._pw.stop()
        self._browser = self._context = None

    # ---------- 登录流程 ----------

    def login(self) -> dict:
        """Keep the window open until the user explicitly confirms login in the app."""
        if not LOGIN_LOCK.acquire(blocking=False):
            return {"success": False, "message": "已有登录窗口，请先完成或关闭该窗口"}
        LOGIN_CONFIRM.clear()
        LOGIN_READY.clear()
        try:
            self._open_browser(headless=False)
            page = self._context.new_page()
            from playwright.sync_api import TimeoutError as PWTimeout
            try:
                page.goto("https://www.goofish.com/", wait_until="domcontentloaded", timeout=45000)
            except PWTimeout:
                # A slow page must not immediately destroy the user's login window.
                logger.warning("Homepage navigation timed out; leaving login window open")
            # Do not rely on unstable CSS classes. If no unique login trigger is
            # available, the user can open it manually on the homepage.
            try:
                entry = page.get_by_text("登录", exact=True)
                if entry.count() == 1:
                    entry.click(timeout=3000)
            except Exception:
                pass
            page.bring_to_front()
            LOGIN_READY.set()
            deadline = time.monotonic() + 300
            while time.monotonic() < deadline:
                pages = [p for p in self._context.pages if not p.is_closed()]
                if not pages:
                    return {"success": False, "message": "登录窗口已关闭，尚未保存本次会话"}
                if LOGIN_CONFIRM.is_set():
                    cookies = self._context.cookies()
                    usable = [c for c in cookies if c.get("value") and
                              (c.get("domain", "").lstrip(".") == "goofish.com" or
                               c.get("domain", "").endswith(".goofish.com"))]
                    if not usable:
                        LOGIN_CONFIRM.clear()
                        continue
                    save_cookies(self.db, cookies)
                    return {"success": True, "cookies_saved": True,
                            "message": "已按你的确认保存会话；实际是否可搜索仍需预览验证"}
                # Short polling is intentional for a manual UI handshake, not a
                # timing assumption about completion of a page operation.
                pages[0].wait_for_timeout(300)
            return {"success": False, "message": "等待登录确认超时（5分钟），请重新打开并在登录后点击保存会话"}
        except Exception as exc:
            name = type(exc).__name__
            logger.warning("Login flow failed (%s)", name)
            return {"success": False, "message": f"登录浏览器启动或运行失败（{name}）。请确认 Chromium 已安装、网络可用，且未提前关闭窗口。"}
        finally:
            LOGIN_READY.clear()
            LOGIN_CONFIRM.clear()
            try:
                self._close_browser()
            except Exception:
                pass
            LOGIN_LOCK.release()

    def _ensure_personal_filter(self, page, timeout_ms: int = 20000) -> bool:
        """勾选闲鱼搜索页的『个人闲置』筛选，让服务端只返回个人卖家商品（过滤二手商家/贩子）。
        通过等待发出带 quickFilter:filterPersonal 的搜索请求来验证生效。
        无论初始是否已勾选，调用后保证处于勾选状态（最多切换 2 次）。"""
        def _resp_has_filter(resp):
            try:
                return ("idlemtopsearch.pc.search" in resp.url
                        and resp.request.method == "POST"
                        and "filterPersonal" in (resp.request.post_data or ""))
            except Exception:
                return False

        for _attempt in range(2):
            try:
                with page.expect_response(_resp_has_filter, timeout=timeout_ms):
                    # 先点页面空白处，关掉可能遮挡点击的弹窗
                    try:
                        page.mouse.click(10, 10)
                    except Exception:
                        pass
                    try:
                        page.get_by_text("个人闲置", exact=True).first.click(timeout=4000)
                    except Exception:
                        try:
                            page.click("text=个人闲置", timeout=4000)
                        except Exception:
                            return False
                return True
            except Exception:
                # 没等到带筛选的响应：可能初始已勾选、点击反而取消了 → 再点一次切回
                continue
        return False

    # ---------- 纯抓取（两步式：预览用） ----------

    def fetch_products_raw(self, keyword: str, page_count: int = 1,
                           only_personal: bool = False) -> dict:
        """纯抓取：打开浏览器 → 拦截 mtop API → 返回商品列表 dict。
        不写数据库（不建 SearchTask、不 upsert products、不建快照）。
        供 search-preview 两步式 API 使用。
        only_personal=True 时勾选闲鱼『个人闲置』筛选，只返回个人卖家商品。"""
        start_ms = time.time()
        _dbg_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_crawl_debug.log")
        def _dbg(msg):
            try:
                with open(_dbg_path, "a", encoding="utf-8") as f:
                    f.write(f"[{time.strftime('%H:%M:%S')}] {msg}\n")
            except Exception:
                pass

        try:
            saved = load_cookies_from_db(self.db)
            _dbg(f"fetch_products_raw start: keyword={keyword}, loaded_cookies={len(saved) if saved else 0}")
            self._open_browser(headless=True)
            _dbg("browser opened (headless=True)")
            page = self._context.new_page()
            self._captured_responses.clear()
            _all_meta = []  # 调试：记录所有 mtop 响应的元信息

            def handle_response(response):
                url = response.url
                if "mtop" in url and ("search" in url.lower() or "item" in url.lower()):
                    try:
                        body = response.text()
                        if body.startswith("&&"):
                            body = body[body.index("(") + 1: body.rindex(")")]
                        parsed = json.loads(body)
                        ret = parsed.get("ret", [])
                        _all_meta.append({"api": parsed.get("api"), "ret": ret, "status": response.status})
                        _dbg(f"  mtop resp: api={parsed.get('api')} ret={ret} status={response.status}")
                        if ret and "SUCCESS" in ret[0]:
                            # 只看个人卖家时，搜索响应只收带 filterPersonal 的（跳过无筛选的全量响应）
                            if only_personal and "pc.search" in parsed.get("api", ""):
                                post = response.request.post_data or ""
                                if "filterPersonal" not in post:
                                    return
                            self._captured_responses.append(parsed)
                    except Exception as e:
                        _dbg(f"  mtop resp parse err: {str(e)[:80]} url={url[:60]}")

            page.on("response", handle_response)

            for page_num in range(1, page_count + 1):
                url = f"https://www.goofish.com/search?q={keyword}"
                if page_num > 1:
                    url += f"&page={page_num}"
                _dbg(f"goto {url}")
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                _dbg(f"  after goto: page.url={page.url[:80]} title={page.title()[:40]}")
                page.wait_for_timeout(4000)
                if only_personal:
                    ok = self._ensure_personal_filter(page)
                    _dbg(f"  personal filter applied: {ok}")
                    page.wait_for_timeout(1500)
                for y in [1500, 3000]:
                    page.evaluate(f"window.scrollTo(0, {y})")
                    page.wait_for_timeout(1500)
            _dbg(f"scrolling done. all_meta count={len(_all_meta)}, captured_success={len(self._captured_responses)}")

            self._close_browser()

            # 解析
            all_products = []
            market_min = market_max = None
            num_found = None
            has_next = False
            for resp in self._captured_responses:
                if "pc.search" in resp.get("api", ""):
                    items = extract_products_from_search_response(resp)
                    all_products.extend(items)
                    # 提取闲鱼官方行情价（单位：分 → 元）
                    try:
                        rc = resp.get("data", {}).get("resultInfo", {}).get("searchResControlFields", {})
                        if isinstance(rc, dict):
                            if rc.get("minPrice") is not None:
                                market_min = float(rc["minPrice"]) / 100.0
                            if rc.get("maxPrice") is not None:
                                market_max = float(rc["maxPrice"]) / 100.0
                            if rc.get("numFound") is not None:
                                num_found = int(rc["numFound"])
                            if rc.get("nextPage") is not None:
                                has_next = bool(rc["nextPage"])
                    except Exception:
                        pass
            _dbg(f"parsed products: {len(all_products)}, market={market_min}~{market_max}, numFound={num_found}, hasNext={has_next}")

            if not all_products:
                # 不立即标记 cookie 失效：可能是关键词无结果、反爬延迟或解析边界问题。
                # 只在完全没有任何 SUCCESS 响应时才提示重新登录。
                has_success = any(
                    "SUCCESS" in (r.get("ret", [""])[0] if r.get("ret") else "")
                    for r in self._captured_responses
                )
                err = "未抓到商品" if has_success else "未能获取搜索数据，请检查网络或重新登录"
                return {
                    "status": "failed",
                    "error": err,
                    "items": [],
                    "price_min": None,
                    "price_max": None,
                    "duration_ms": int((time.time() - start_ms) * 1000),
                    "cookies_valid": has_success,
                }

            # 去重
            seen_ids = set()
            unique = []
            for p in all_products:
                if p["item_id"] not in seen_ids:
                    seen_ids.add(p["item_id"])
                    unique.append(p)

            prices = sorted(p["price"] for p in unique if p.get("price") is not None)
            price_avg = round(sum(prices) / len(prices), 2) if prices else None
            price_median = prices[len(prices) // 2] if prices else None
            return {
                "status": "ok",
                "items": unique,
                "price_min": min(prices) if prices else None,
                "price_max": max(prices) if prices else None,
                "price_avg": price_avg,        # 本次抓取真实均价（元）
                "price_median": price_median,  # 本次抓取真实中位数（元）
                "market_price_min": market_min,   # 闲鱼官方全网行情价（元）
                "market_price_max": market_max,
                "num_found": num_found,           # 全网在售总数
                "has_next_page": has_next,
                "duration_ms": int((time.time() - start_ms) * 1000),
                "cookies_valid": True,
            }

        except Exception as e:
            _dbg(f"EXCEPTION: {type(e).__name__}: {str(e)[:300]}")
            import traceback
            _dbg(f"traceback: {traceback.format_exc()[:800]}")
            try:
                self._close_browser()
            except Exception:
                pass
            return {
                "status": "failed",
                "error": str(e),
                "items": [],
                "price_min": None,
                "price_max": None,
                "duration_ms": int((time.time() - start_ms) * 1000),
                "cookies_valid": False,
            }

    # ---------- 搜索爬取 ----------

    def search(self, keyword: str, page_count: int = 1,
               on_progress: Optional[Callable] = None,
               only_personal: bool = False) -> dict:
        """执行一次关键词搜索，从 mtop API 拦截商品数据。

        on_progress(task) — 可选回调，用于实时更新任务状态。
        only_personal=True 时勾选『个人闲置』，只抓个人卖家商品。
        """
        start_ms = time.time()

        # 1. 创建搜索任务记录
        task = models.SearchTask(
            keyword=keyword,
            source="xianyu",
            page_count=page_count,
            status="running",
        )
        self.db.add(task)
        self.db.commit()
        self.db.refresh(task)

        def report(status, **kwargs):
            for k, v in kwargs.items():
                setattr(task, k, v)
            task.status = status
            if status in ("completed", "failed"):
                task.finished_at = datetime.utcnow()
                task.duration_ms = int((time.time() - start_ms) * 1000)
            self.db.commit()
            if on_progress:
                try:
                    on_progress(task)
                except Exception:
                    pass

        try:
            # 2. 启动浏览器
            self._open_browser(headless=True)
            page = self._context.new_page()
            self._captured_responses.clear()

            # 3. 拦截 mtop 搜索 API
            def handle_response(response):
                url = response.url
                if "mtop" in url and ("search" in url.lower() or "item" in url.lower()):
                    if response.status == 200:
                        try:
                            body = response.text()
                            if body.startswith("&&"):  # mtop 有 JSONP 包装
                                body = body[body.index("(") + 1: body.rindex(")")]
                            parsed = json.loads(body)
                            ret = parsed.get("ret", [])
                            if ret and "SUCCESS" in ret[0]:
                                if only_personal and "pc.search" in parsed.get("api", ""):
                                    post = response.request.post_data or ""
                                    if "filterPersonal" not in post:
                                        return
                                self._captured_responses.append(parsed)
                        except Exception:
                            pass

            page.on("response", handle_response)

            # 4. 逐页爬取
            total_fetched = 0
            for page_num in range(1, page_count + 1):
                url = f"https://www.goofish.com/search?q={keyword}"
                if page_num > 1:
                    url += f"&page={page_num}"

                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(4000)  # 等 JS 渲染 + API 返回
                if only_personal:
                    self._ensure_personal_filter(page)
                    page.wait_for_timeout(1500)

                # 滚动触发懒加载
                for y in [1500, 3000]:
                    page.evaluate(f"window.scrollTo(0, {y})")
                    page.wait_for_timeout(1500)

            self._close_browser()

            # 5. 解析商品（从拦截到的 API 响应）
            all_products = []
            for resp in self._captured_responses:
                if "pc.search" in resp.get("api", ""):
                    items = extract_products_from_search_response(resp)
                    all_products.extend(items)

            # 如果 API 拦截完全没抓到（cookie 失效），尝试 DOM 降级
            if not all_products:
                print("[crawler] API intercept failed, cookie may be expired")
                mark_cookies_invalid(self.db)
                report("failed", error_message="Cookie 已失效，请重新登录")
                return {
                    "task_id": task.id, "keyword": keyword, "status": "failed",
                    "items_fetched": 0, "items_new": 0, "items_updated": 0,
                    "error": "Cookie expired, need login", "preview": [],
                }

            # 去重（同一批响应里可能重复）
            seen_ids = set()
            unique_products = []
            for p in all_products:
                if p["item_id"] not in seen_ids:
                    seen_ids.add(p["item_id"])
                    unique_products.append(p)

            # 6. 写入数据库
            items_new, items_updated = self._upsert_products(task, unique_products)
            total_fetched = len(unique_products)

            # 更新关键词统计
            self._touch_keyword(keyword)

            report("completed",
                   items_fetched=total_fetched,
                   items_new=items_new,
                   items_updated=items_updated)

            # 自动触发所有活跃的价格区间监控
            try:
                crud.check_all_active_monitors(self.db)
            except Exception as _e:
                logger.warning(f"Monitor check hook failed: {_e}")

            return {
                "task_id": task.id,
                "keyword": keyword,
                "status": "completed",
                "items_fetched": total_fetched,
                "items_new": items_new,
                "items_updated": items_updated,
                "duration_ms": int((time.time() - start_ms) * 1000),
                "preview": unique_products[:5],
            }

        except Exception as e:
            import traceback
            traceback.print_exc()
            report("failed", error_message=str(e)[:500])
            try:
                self._close_browser()
            except Exception:
                pass
            return {
                "task_id": task.id, "keyword": keyword, "status": "failed",
                "items_fetched": 0, "items_new": 0, "items_updated": 0,
                "error": str(e)[:200], "preview": [],
            }

    # ---------- DB 更新 ----------

    def _upsert_products(self, task: models.SearchTask, products: List[dict]) -> tuple:
        """批量 upsert 商品：新的插入、已有的更新价格并记录快照。

        Returns: (new_count, updated_count)
        """
        new_count = 0
        updated_count = 0
        now = datetime.utcnow()

        for p_data in products:
            item_id = p_data["item_id"]
            existing = self.db.query(models.Product).filter_by(item_id=item_id).first()

            if existing:
                # 已有商品 —— 检查是否需要更新
                price_changed = (existing.price != p_data["price"])
                content_changed = (existing._hash != p_data.get("_hash", ""))

                # 描述/封面总是回填（无论价格/内容是否变化，重新抓取时补全旧数据缺失的字段）
                if p_data.get("description") and existing.description != p_data["description"]:
                    existing.description = p_data["description"]
                if p_data.get("cover_image") and existing.cover_image != p_data["cover_image"]:
                    existing.cover_image = p_data["cover_image"]
                # 卖家画像总是回填（旧数据没有这些字段，重抓时补全）
                if p_data.get("review_count") is not None:
                    existing.review_count = p_data["review_count"]
                if p_data.get("good_rate") is not None:
                    existing.good_rate = p_data["good_rate"]
                if p_data.get("is_fish_shop") is not None:
                    existing.is_fish_shop = bool(p_data["is_fish_shop"])

                if price_changed or content_changed:
                    existing.price = p_data["price"]
                    existing.last_seen_at = now
                    existing.task_id = task.id

                    if content_changed:
                        existing.title = p_data["title"]
                        existing.condition = p_data.get("condition") or existing.condition
                        existing.seller_nickname = p_data.get("seller_nickname") or existing.seller_nickname
                        existing.seller_id = p_data.get("seller_id") or existing.seller_id
                        existing.location = p_data.get("location") or existing.location
                        existing.category = p_data.get("category") or existing.category
                        existing.item_url = p_data.get("item_url") or existing.item_url
                        existing._hash = p_data.get("_hash", "")

                    if price_changed:
                        existing.price_original = p_data.get("price_original") or existing.price_original
                        existing.status = p_data.get("status") or existing.status
                        existing.views_count = p_data.get("views_count")
                        existing.favorite_count = p_data.get("favorite_count")
                        existing.last_price_change_at = now

                    # 写快照
                    snapshot = models.ProductSnapshot(
                        product_id=existing.id,
                        snapshot_at=now,
                        price=p_data["price"],
                        status=p_data.get("status", "active"),
                        seller_nickname=p_data.get("seller_nickname"),
                    )
                    self.db.add(snapshot)

                    updated_count += 1
                else:
                    # 完全没变 —— 还是更新 last_seen_at 和 task_id
                    existing.last_seen_at = now
                    existing.task_id = task.id
            else:
                # 新商品 —— 插入
                product = models.Product(
                    task_id=task.id,
                    item_id=item_id,
                    title=p_data["title"],
                    description=p_data.get("description"),
                    price=p_data["price"],
                    price_original=p_data.get("price_original"),
                    condition=p_data.get("condition"),
                    seller_nickname=p_data.get("seller_nickname"),
                    seller_id=p_data.get("seller_id"),
                    location=p_data.get("location"),
                    category=p_data.get("category"),
                    item_url=p_data.get("item_url"),
                    cover_image=p_data.get("cover_image"),
                    status=p_data.get("status", "active"),
                    views_count=p_data.get("views_count"),
                    favorite_count=p_data.get("favorite_count"),
                    review_count=p_data.get("review_count"),
                    good_rate=p_data.get("good_rate"),
                    is_fish_shop=bool(p_data.get("is_fish_shop", False)),
                    _hash=p_data.get("_hash", ""),
                    first_seen_at=now,
                    last_seen_at=now,
                )
                self.db.add(product)
                self.db.flush()  # 获取 id

                # 初始快照
                snapshot = models.ProductSnapshot(
                    product_id=product.id,
                    snapshot_at=now,
                    price=product.price,
                    status=product.status,
                    seller_nickname=product.seller_nickname,
                )
                self.db.add(snapshot)
                new_count += 1

        self.db.commit()
        return new_count, updated_count

    def _touch_keyword(self, keyword: str):
        """更新搜索关键词统计。"""
        kw = self.db.query(models.SearchKeyword).filter_by(keyword=keyword).first()
        if kw:
            kw.search_count += 1
            kw.last_searched_at = datetime.utcnow()
        else:
            kw = models.SearchKeyword(keyword=keyword, search_count=1)
            self.db.add(kw)
        self.db.commit()
