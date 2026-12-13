"""Real Xianyu scraper using Playwright - v2 more robust."""
import sys
import json
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

def scrape_xianyu(keyword: str, max_items: int = 15):
    results = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"]
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 900},
            locale="zh-CN",
        )
        page = context.new_page()
        
        print(f"Opening xianyu search for '{keyword}'...")
        try:
            page.goto(f"https://www.goofish.com/search?q={keyword}", 
                     wait_until="domcontentloaded", timeout=20000)
        except PlaywrightTimeout:
            print("Page load timeout, continuing...")
        
        page.wait_for_timeout(5000)  # Give JS time to render
        print(f"Final URL: {page.url}")
        print(f"Title: {page.title()}")
        
        # Save screenshot for debugging
        page.screenshot(path="xianyu_debug.png", full_page=False)
        print("Saved screenshot: xianyu_debug.png")
        
        # Try to extract data - first let's see what's actually rendered
        html = page.content()
        print(f"Page HTML length: {len(html)}")
        
        # Check for product card patterns in rendered DOM
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, 'html.parser')
        
        # Strategy 1: find all links pointing to item pages
        item_links = soup.find_all('a', href=lambda h: h and ('/item' in h or 'idle.taobao' in h))
        print(f"\nStrategy 1 - Item links: {len(item_links)}")
        
        # Strategy 2: look for any card-like containers
        for cls in ['item', 'goods', 'card', 'product', 'search-item']:
            found = soup.find_all(class_=lambda c: c and cls in c.lower())
            if found:
                print(f"Strategy 2 - class containing '{cls}': {len(found)}")
        
        # Strategy 3: all list items
        lis = soup.find_all(['li', 'div'], class_=lambda c: c and ('item' in c.lower() or 'card' in c.lower()))
        print(f"Strategy 3 - divs/li with item/card class: {len(lis)}")
        
        # Strategy 4: look for JSON data in window globals
        # Playwright can execute JS
        try:
            data = page.evaluate("""() => {
                // Try common patterns
                const candidates = [];
                const allVars = Object.keys(window);
                for (const v of allVars) {
                    try {
                        const val = window[v];
                        if (val && typeof val === 'object' && !Array.isArray(val)) {
                            const keys = Object.keys(val);
                            if (keys.some(k => /item|search|list|result/i.test(k))) {
                                candidates.push(v);
                            }
                        }
                    } catch(e) {}
                }
                return candidates;
            }""")
            print(f"\nStrategy 4 - Window globals with search/list keys: {data}")
        except Exception as e:
            print(f"JS eval error: {e}")
        
        # Strategy 5: Get all text content and look for price patterns
        all_text = soup.get_text(separator='\n', strip=True)
        price_matches = []
        import re
        # Chinese prices: ¥XXX or XXXX元
        for m in re.finditer(r'[¥￥]\s?(\d+(?:\.\d{1,2})?)', all_text):
            price_matches.append(m.group(1))
        for m in re.finditer(r'(\d+(?:\.\d{1,2})?)\s*元', all_text):
            price_matches.append(m.group(1))
        print(f"\nStrategy 5 - Price patterns found: {len(price_matches)} unique values")
        if price_matches:
            print(f"  Sample: {list(set(price_matches))[:10]}")
        
        # Strategy 6: Actually look at what the page shows on screen
        try:
            # Get visible text of the search results area
            visible = page.evaluate("""() => {
                // Find the main content area
                const main = document.querySelector('main') || 
                            document.querySelector('[class*="search"]') ||
                            document.querySelector('[class*="result"]') ||
                            document.body;
                return {
                    text: main.innerText.substring(0, 3000),
                    childCount: main.children.length,
                    classes: Array.from(new Set(
                        Array.from(document.querySelectorAll('[class*="item"], [class*="card"]'))
                            .map(el => el.className)
                    )).slice(0, 20)
                };
            }""")
            print(f"\nStrategy 6 - Visible content analysis:")
            print(f"  Main text preview: {visible['text'][:300]}")
            print(f"  Item/card classes: {visible['classes']}")
        except Exception as e:
            print(f"Strategy 6 error: {e}")
        
        # Strategy 7: Intercept network requests for the search API
        print("\nStrategy 7 - Checking network for search API responses...")
        
        browser.close()
    
    return results

if __name__ == "__main__":
    keyword = sys.argv[1] if len(sys.argv) > 1 else "iphone"
    print(f"\n=== Scraping Xianyu: {keyword} (deep analysis) ===\n")
    items = scrape_xianyu(keyword, max_items=15)
