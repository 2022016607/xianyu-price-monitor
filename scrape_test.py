"""Real Xianyu scraper using Playwright - end-to-end test."""
import sys
import json
from playwright.sync_api import sync_playwright

def scrape_xianyu(keyword: str, max_items: int = 10):
    """Search xianyu.com with Playwright and extract product data."""
    results = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,  # Visible browser first to see what happens
            args=["--disable-blink-features=AutomationControlled"]
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 900},
            locale="zh-CN",
        )
        page = context.new_page()
        
        print(f"Opening xianyu search for '{keyword}'...")
        page.goto(f"https://www.goofish.com/search?q={keyword}", wait_until="networkidle", timeout=30000)
        
        print(f"URL after load: {page.url}")
        print(f"Title: {page.title()}")
        
        # Check if we hit login wall
        if "login" in page.url.lower() or "登录" in page.title():
            print("⚠️  Hit login wall - need cookies")
            # Save screenshot for debugging
            page.screenshot(path="xianyu_login_wall.png")
            browser.close()
            return results
        
        # Wait for product cards to render
        page.wait_for_timeout(3000)
        
        # Try different selector strategies for product cards
        selectors = [
            "a.item",                     # common pattern
            ".goods-item",                # another common pattern  
            "[data-spm]",                 # Alibaba mtop tracking
            ".search-result .card",
            ".items .item",
            "a[href*='item.taobao']",
            ".card",
        ]
        
        found = None
        for sel in selectors:
            count = page.locator(sel).count()
            if count > 0:
                print(f"Found {count} elements with selector: {sel}")
                found = sel
                break
        
        if not found:
            # Try to get any card-like elements
            print("No standard selectors found. Trying broad match...")
            page.screenshot(path="xianyu_page.png")
            
            # Try to get all links that look like product links
            links = page.locator("a[href*='goofish.com/item'], a[href*='item.taobao']").all()
            print(f"Found {len(links)} product links")
            
            # Dump page structure for analysis
            page_content = page.content()
            print(f"Page HTML length: {len(page_content)}")
            
            # Try to find any JSON data embedded
            import re
            scripts = page.locator("script").all()
            for i, s in enumerate(scripts[:10]):
                txt = s.inner_text()
                if txt and len(txt) > 50:
                    print(f"Script {i} ({len(txt)} chars): {txt[:150]}")
        else:
            # Extract data from found cards
            cards = page.locator(found).all()[:max_items]
            for card in cards:
                item = {}
                try:
                    # Try to get title
                    title_el = card.locator(".title, .goods-title, [class*='title'], h1, h2, h3").first
                    if title_el.count() > 0:
                        item["title"] = title_el.inner_text().strip()
                    
                    # Try to get price
                    price_el = card.locator(".price, [class*='price'], [class*='Price']").first
                    if price_el.count() > 0:
                        item["price"] = price_el.inner_text().strip()
                    
                    # Try to get link
                    href = card.get_attribute("href")
                    if href:
                        item["url"] = href
                    
                    # Try to get image
                    img = card.locator("img").first
                    if img.count() > 0:
                        item["image"] = img.get_attribute("src") or img.get_attribute("data-src")
                    
                    # Get text content as fallback
                    if not item.get("title"):
                        item["title"] = card.inner_text().strip()[:80]
                    
                    if item.get("title"):
                        results.append(item)
                        print(f"  [{len(results)}] {item.get('title', '?')} | {item.get('price', '?')}")
                except Exception as e:
                    print(f"  Card parse error: {e}")
        
        browser.close()
    
    return results

if __name__ == "__main__":
    keyword = sys.argv[1] if len(sys.argv) > 1 else "iphone"
    print(f"\n=== Scraping Xianyu: {keyword} ===\n")
    items = scrape_xianyu(keyword, max_items=10)
    print(f"\n=== Got {len(items)} items ===")
    if items:
        print(json.dumps(items, ensure_ascii=False, indent=2))
