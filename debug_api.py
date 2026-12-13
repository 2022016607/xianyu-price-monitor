import httpx, json
BASE = "http://127.0.0.1:8001"
c = httpx.Client(timeout=20)

print("=== /api/products raw ===")
r = c.get(f"{BASE}/api/products")
print(r.status_code, r.text[:500])

print("\n=== /api/statistics/dashboard raw ===")
r = c.get(f"{BASE}/api/statistics/dashboard")
print(r.status_code)
print(r.text[:1000])

print("\n=== /api/search raw (no login) ===")
r = c.post(f"{BASE}/api/search", json={"keyword": "test", "page_count": 1})
print(r.status_code)
print(r.text[:500])
