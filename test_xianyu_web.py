"""Quick test: can we scrape xianyu search without login?"""
import requests
import re

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Referer": "https://www.goofish.com/",
}

try:
    r = requests.get("https://www.goofish.com/search?q=iphone", headers=headers, timeout=15)
    print(f"Status: {r.status_code}")
    print(f"Content-Type: {r.headers.get('content-type', '?')}")
    print(f"Content length: {len(r.text)}")
    
    # Try to find embedded JSON
    for pattern_name, pattern in [
        ("__INITIAL_STATE__", r'window\.__INITIAL_STATE__\s*=\s*({.*?});'),
        ("__DATA__", r'window\.__DATA__\s*=\s*({.*?});'),
        ("__NEXT_DATA__", r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>'),
    ]:
        match = re.search(pattern, r.text, re.DOTALL)
        if match:
            print(f"Found {pattern_name}! JSON length: {len(match.group(1))}")
            import json
            try:
                data = json.loads(match.group(1))
                print(f"Top keys: {list(data.keys())[:10]}")
            except:
                print(f"JSON parse failed, raw start: {match.group(1)[:200]}")
    
    # Check if it's a JS-heavy page (React/Vue) vs actual content
    if "root" in r.text and "createRoot" in r.text:
        print("Detected React SPA - content is JS-rendered")
        print("Need Playwright/Selenium to get actual data")
    elif len(r.text) > 50000:
        print("Got substantial HTML content")
        # Look for product cards
        card_pattern = r'(?:title|class="[^"]*item[^"]*")'
        matches = re.findall(card_pattern, r.text)
        print(f"Found {len(matches)} item references")
        
except Exception as e:
    print(f"Error: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()
