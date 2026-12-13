import httpx, time
BASE = "http://127.0.0.1:8001"
c = httpx.Client(timeout=30)

# Wait for reload
time.sleep(3)

print("=== Health ===")
print(c.get(f"{BASE}/api/health").json())

print("\n=== Search (expect 'cookie expired' but 200 OK, not 500) ===")
r = c.post(f"{BASE}/api/search", json={"keyword": "iphone", "page_count": 1})
print(f"Status: {r.status_code}")
print(r.json())
