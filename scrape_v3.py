"""v3 - Wait for search results to actually load, with proper selectors."""
import sys, json, re, time
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

def scrape_xianyu(keyword: str, max_items: int = 15):
    results = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled"])
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 900},
            locale="zh-CN",
        )
        page = context.new_page()
        
        # Intercept API responses to catch the actual search data
        api_responses = []
        
        def handle_response(response):
            url = response.url
            if "mtop" in url or "search" in url.lower() or "item" in url.lower():
                if response.status == 200:
                    try:
                        body = response.text()
                        if len(body) > 100 and len(body) < 500000:
                            api_responses.append({"url": url, "length": len(body), "preview": body[:200]})
                    except:
                        pass
        
        page.on("response", handle_response)
        
        print(f"Navigating to xianyu search: {keyword}...")
        page.goto(f"https://www.goofish.com/search?q={keyword}", wait_until="domcontentloaded", timeout=20000)
        
        # Wait for actual content - scroll down to trigger lazy loading
        print("Waiting for search results...")
        
        # Method 1: Wait for specific card class to appear
        try:
            page.wait_for_selector("[class*='search-item']", timeout=15000)
            print("  Found search-item elements!")
        except PlaywrightTimeout:
            print("  search-item not found, trying scroll...")
        
        # Method 2: Scroll to trigger lazy loading
        page.evaluate("window.scrollTo(0, 2000)")
        page.wait_for_timeout(2000)
        page.evaluate("window.scrollTo(0, 4000)")
        page.wait_for_timeout(2000)
        
        # Method 3: Check if loading text gone
        page_text = page.inner_text("body")
        if "加载中" in page_text:
            print("  Still loading, waiting more...")
            page.wait_for_timeout(5000)
        
        page.screenshot(path="xianyu_v3.png", full_page=False)
        
        print(f"\nAPI responses captured: {len(api_responses)}")
        for ar in api_responses[:5]:
            print(f"  [{ar['length']} chars] {ar['url'][:100]}")
        
        # Now try to extract product cards
        print("\nExtracting product cards...")
        
        # Get all elements that look like product cards
        cards = page.query_selector_all("[class*='search-item'], [class*='SearchItem']")
        print(f"Found {len(cards)} search-item cards")
        
        # Also try broader selectors
        if not cards:
            cards = page.query_selector_all("a[href*='/item']")
            print(f"Found {len(cards)} item links")
        
        if not cards:
            # Try to find any clickable card element
            cards = page.query_selector_all("[class*='item'][class*='--']")
            print(f"Found {len(cards)} generic item elements")
        
        for i, card in enumerate(cards[:max_items]):
            item = {}
            try:
                # Get the outer HTML to analyze structure
                html = card.evaluate("el => el.outerHTML")
                text = card.inner_text()
                
                # Try to extract title (first line usually)
                lines = [l.strip() for l in text.split('\n') if l.strip()]
                item["title"] = lines[0] if lines else text[:80]
                
                # Try to extract price
                for line in lines:
                    price_match = re.search(r'[¥￥]\s?(\d+(?:\.\d{1,2})?)', line)
                    if price_match:
                        item["price"] = price_match.group(1)
                        break
                if "price" not in item:
                    price_match = re.search(r'(\d+(?:\.\d{1,2})?)\s*元', text)
                    if price_match:
                        item["price"] = price_match.group(1)
                
                # Get URL
                href = card.get_attribute("href")
                if href:
                    item["url"] = href
                
                # Get image
                img = card.query_selector("img")
                if img:
                    item["image"] = img.get_attribute("src") or img.get_attribute("data-src")
                
                if item.get("title") and len(item["title"]) > 2:
                    results.append(item)
                    print(f"  [{len(results):2d}] {item.get('title', '?')[:50]:50s} | {item.get('price', '?'):>10s}")
            except Exception as e:
                print(f"  Card {i} error: {e}")
        
        browser.close()
    
    return results

if __name__ == "__main__":
    keyword = sys.argv[1] if len(sys.argv) > 1 else "iphone"
    print(f"\n{'='*50}")
    print(f"Xianyu Scraper v3 - keyword: {keyword}")
    print(f"{'='*50}\n")
    items = scrape_xianyu(keyword, max_items=15)
    print(f"\n{'='*50}")
    print(f"RESULTS: {len(items)} products scraped")
    print(f"{'='*50}")
    if items:
        with open("xianyu_results.json", "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)
        print("Saved to xianyu_results.json")
        print("\nFirst 3 items:")
        for item in items[:3]:
            print(f"  {json.dumps(item, ensure_ascii=False)[:200]}")
