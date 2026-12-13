import requests
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}
r = requests.get("https://www.goofish.com/search?q=iphone", headers=headers, timeout=15)
print(r.text[:3000])
print("\n---END---")
