"""v4 - Intercept mtop API responses to get REAL product data + cookie persistence."""
import sys, json, re, os
from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

COOKIE_FILE = Path(__file__).parent / ".xianyu_cookies.json"

def save_cookies(context):
    cookies = context.cookies()
    COOKIE_FILE.write_text(json.dumps(cookies, ensure_ascii=False), encoding="utf-8")
    print(f"  Saved {len(cookies)} cookies to {COOKIE_FILE}")

def load_cookies(context):
    if COOKIE_FILE.exists():
        cookies = json.loads(COOKIE_FILE.read_text(encoding="utf-8"))
        context.add_cookies(cookies)
        print(f"  Loaded {len(cookies)} saved cookies")
        return True
    return False

def scrape_xianyu(keyword: str, max_items: int = 20, need_login: bool = False):
    """Main scraper - intercepts mtop API for real product data."""
    api_products = []  # Will hold products from API responses
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not need_login, args=["--disable-blink-features=AutomationControlled"])
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 900},
            locale="zh-CN",
        )
        
        # Load saved cookies
        has_cookies = load_cookies(context)
        
        page = context.new_page()
        
        # === STRATEGY: Intercept API responses ===
        # Catch ANY response that looks like search results
        def handle_response(response):
            url = response.url
            # Focus on mtop API calls - these carry actual search data
            if "mtop" in url and "search" in url.lower():
                try:
                    ct = response.headers.get("content-type", "")
                    if "json" in ct or response.status == 200:
                        body = response.text()
                        if len(body) > 200:
                            parsed = json.loads(body)
                            print(f"\n  [API INTERCEPT] {url.split('?')[0]}")
                            print(f"  Response keys: {list(parsed.keys())[:10]}")
                            # Try to find product data
                            search_products_in_json(parsed, api_products)
                except Exception as e:
                    pass
        
        page.on("response", handle_response)
        
        print(f"\nNavigating to: https://www.goofish.com/search?q={keyword}")
        page.goto(f"https://www.goofish.com/search?q={keyword}", wait_until="domcontentloaded", timeout=20000)
        page.wait_for_timeout(5000)  # Wait for JS to fire API calls
        
        # Check if we need login
        current_url = page.url
        page_title = page.title()
        print(f"URL: {current_url}")
        print(f"Title: {page_title}")
        
        if "login" in current_url.lower() or (page.inner_text("body") and "登录" in page.inner_text("body")[:2000] and "搜索" not in page.inner_text("body")[:500]):
            if has_cookies:
                print("⚠️  Saved cookies don't work anymore - need fresh login")
            if need_login or not has_cookies:
                print("\n=== LOGIN REQUIRED ===")
                print("Please log in manually in the browser window...")
                print("After logging in and seeing search results, press Enter to continue.")
                if need_login:
                    page.wait_for_event("domcontentloaded", timeout=300000)  # Wait up to 5 min
                else:
                    input("Press Enter after login...")
                
                # Save cookies after login
                save_cookies(context)
                
                # Re-navigate to search page
                print("\nRe-navigating after login...")
                api_products.clear()
                page.goto(f"https://www.goofish.com/search?q={keyword}", wait_until="domcontentloaded", timeout=20000)
                page.wait_for_timeout(8000)
        
        page.screenshot(path="xianyu_v4.png")
        
        # === FALLBACK: Extract from DOM if API interception didn't work ===
        if not api_products:
            print("\nNo API data captured, trying DOM extraction...")
            # Scroll to trigger lazy loading
            for y in [1500, 3000, 4500]:
                page.evaluate(f"window.scrollTo(0, {y})")
                page.wait_for_timeout(1500)
            
            cards = page.query_selector_all("[class*='search-item']")
            print(f"Found {len(cards)} search-item elements in DOM")
            
            for card in cards[:max_items]:
                try:
                    text = card.inner_text()
                    lines = [l.strip() for l in text.split('\n') if l.strip()]
                    title = lines[0] if lines else text[:60]
                    
                    price = None
                    for line in lines:
                        m = re.search(r'[¥￥]\s?(\d[\d,]*(?:\.\d{1,2})?)', line)
                        if m:
                            price = m.group(1).replace(',', '')
                    
                    href = card.get_attribute("href")
                    
                    if title and price and len(title) > 2:
                        api_products.append({
                            "title": title,
                            "price": float(price) if price else None,
                            "url": href if href else f"https://www.goofish.com/search?q={keyword}",
                            "source": "dom"
                        })
                except:
                    pass
        
        browser.close()
    
    return api_products[:max_items]

def search_products_in_json(data, collector, depth=0, max_depth=6):
    """Recursively search a JSON structure for product data."""
    if depth > max_depth:
        return
    
    if isinstance(data, dict):
        # Check if this dict looks like a product item
        title_hints = ["title", "name", "desc", "itemTitle", "itemName", "titleText"]
        price_hints = ["price", "priceWan", "priceFen", "view_price", "priceText", "realPrice"]
        
        has_title = any(h in data for h in title_hints)
        has_price = any(h in data for h in price_hints)
        
        if has_title and has_price:
            # Found a product!
            product = {}
            for key in title_hints:
                if key in data:
                    val = data[key]
                    if isinstance(val, str) and len(val) > 2:
                        product["title"] = val.strip()
                        break
            for key in price_hints:
                if key in data:
                    val = data[key]
                    try:
                        num = float(val)
                        # Handle various price units (分/元/万)
                        if num > 10000:
                            product["price"] = num / 100  # 分→元
                        elif num > 1000:
                            product["price"] = num / 10  # 角→元
                        else:
                            product["price"] = num
                        break
                    except:
                        if isinstance(val, str):
                            m = re.search(r'[\d.]+', val.replace(',', ''))
                            if m:
                                product["price"] = float(m.group())
            
            if product.get("title") and product.get("price"):
                collector.append(product)
                if len(collector) <= 3:
                    print(f"  FOUND PRODUCT: {product['title'][:40]} | {product.get('price')}元")
        
        # Recurse into all values
        for k, v in data.items():
            search_products_in_json(v, collector, depth + 1, max_depth)
    
    elif isinstance(data, list):
        for item in data[:200]:  # Don't scan infinite lists
            search_products_in_json(item, collector, depth + 1, max_depth)

if __name__ == "__main__":
    keyword = sys.argv[1] if len(sys.argv) > 1 else "iphone"
    need_login = "--login" in sys.argv
    
    print(f"\n{'='*55}")
    print(f"  Xianyu Scraper v4")
    print(f"  Keyword: {keyword}")
    print(f"  Need login: {need_login}")
    print(f"{'='*55}")
    
    items = scrape_xianyu(keyword, max_items=20, need_login=need_login)
    
    print(f"\n{'='*55}")
    print(f"  RESULT: {len(items)} products scraped")
    print(f"{'='*55}")
    
    if items:
        output_file = Path(__file__).parent / f"xianyu_{keyword}_results.json"
        output_file.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Saved to: {output_file}")
        print("\nProduct list:")
        for i, p in enumerate(items[:10]):
            print(f"  {i+1:2d}. ¥{p.get('price', '?'):>8} | {p.get('title', '?')[:50]}")
    else:
        print("No products scraped. Try running with --login flag:")
        print("  python scrape_v4.py iphone --login")
