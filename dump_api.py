"""Dump the actual JSON structure from xianyu search API."""
import json, sys
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False, args=["--disable-blink-features=AutomationControlled"])
    context = browser.new_context(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
        viewport={"width": 1280, "height": 900},
        locale="zh-CN",
    )
    page = context.new_page()
    
    def handle_response(response):
        if "pc.search" in response.url or "pc.item" in response.url:
            body = response.text()
            parsed = json.loads(body)
            print(f"\n{'='*60}")
            print(f"URL: {response.url}")
            print(f"Status: {response.status}")
            print(f"Response JSON (formatted preview):")
            
            # Pretty print but not too long
            formatted = json.dumps(parsed, ensure_ascii=False, indent=2)
            print(formatted[:5000])
            if len(formatted) > 5000:
                print(f"\n... (truncated, total {len(formatted)} chars)")
            
            # Also save full response
            filename = f"api_search_{response.status}.json"
            with open(filename, "w", encoding="utf-8") as f:
                json.dump(parsed, f, ensure_ascii=False, indent=2)
            print(f"\nSaved full response to: {filename}")
    
    page.on("response", handle_response)
    
    print("Opening xianyu search... (headless=False so you can log in)")
    print("If login wall appears, log in manually then press Enter here.\n")
    
    page.goto("https://www.goofish.com/search?q=iphone", wait_until="domcontentloaded", timeout=20000)
    page.wait_for_timeout(8000)
    
    # Check for login
    body_text = page.inner_text("body")[:3000]
    if "登录" in body_text and "加载中" in body_text:
        print("Login wall detected!")
        input("Please log in in the browser, then press Enter to continue scraping...")
        page.goto("https://www.goofish.com/search?q=iphone", wait_until="domcontentloaded", timeout=20000)
        page.wait_for_timeout(10000)
    
    print("\nDone. Browser will close in 3 seconds...")
    import time
    time.sleep(3)
    browser.close()
