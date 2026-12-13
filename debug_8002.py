import httpx, json
BASE = "http://127.0.0.1:8002"
c = httpx.Client(timeout=20)

print("=== /api/health ===")
print(c.get(f"{BASE}/api/health").json())

print("\n=== /api/crawler/status ===")
print(c.get(f"{BASE}/api/crawler/status").json())

print("\n=== /api/products ===")
r = c.get(f"{BASE}/api/products")
print(f"Status: {r.status_code}")
print(r.text[:300])

print("\n=== /api/statistics/dashboard ===")
r = c.get(f"{BASE}/api/statistics/dashboard")
print(f"Status: {r.status_code}")
print(r.text[:500])

print("\n=== /api/search ===")
r = c.post(f"{BASE}/api/search", json={"keyword": "iphone", "page_count": 1})
print(f"Status: {r.status_code}")
print(r.text[:500])
