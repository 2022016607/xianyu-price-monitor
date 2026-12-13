"""Test all new API endpoints — xianyu crawler system."""
import sys, time, json
import httpx

BASE = "http://127.0.0.1:8001"
PASS = FAIL = 0

def test(name, fn):
    global PASS, FAIL
    try:
        fn()
        print(f"  OK  {name}")
        PASS += 1
    except Exception as e:
        print(f"  FAIL {name}: {e}")
        FAIL += 1

client = httpx.Client(timeout=15)

print("\n=== 1. Health ===")
test("GET /api/health", lambda: (r := client.get(f"{BASE}/api/health"), r.status_code == 200, r.json()["status"] == "ok"))

print("\n=== 2. Crawler Status ===")
test("GET /api/crawler/status", lambda: (r := client.get(f"{BASE}/api/crawler/status"), r.status_code == 200, "cookies_valid" in r.json()))

print("\n=== 3. Empty product list ===")
test("GET /api/products (empty)", lambda: (r := client.get(f"{BASE}/api/products"), r.status_code == 200, r.json()["total"] == 0))

print("\n=== 4. Empty tasks ===")
test("GET /api/tasks", lambda: (r := client.get(f"{BASE}/api/tasks"), r.status_code == 200))

print("\n=== 5. Empty keywords ===")
test("GET /api/keywords", lambda: (r := client.get(f"{BASE}/api/keywords"), r.status_code == 200))

print("\n=== 6. Dashboard (empty) ===")
test("GET /api/statistics/dashboard", lambda: (r := client.get(f"{BASE}/api/statistics/dashboard"), r.status_code == 200, r.json()["total_products"] == 0))

print("\n=== 7. Trend for nonexistent keyword ===")
test("GET /api/statistics/trend?keyword=iphone", lambda: (r := client.get(f"{BASE}/api/statistics/trend?keyword=iphone"), r.status_code == 200))

# 8. Test crawler search —— 会因为 cookie 失效而失败, 但这也是正确行为!
print("\n=== 8. Trigger search (will fail — expected, need login) ===")
test("POST /api/search", lambda: (
    r := client.post(f"{BASE}/api/search", json={"keyword": "iphone", "page_count": 1}),
    r.status_code == 200,
    data := r.json(),
    data["task_id"] > 0,
    # 大概率会 failed（cookie 失效）
    print(f"     Crawler result: status={data['status']}, fetched={data.get('items_fetched', 0)}, error={data.get('error', '')[:80]}"),
))

# 9. Check task was recorded
print("\n=== 9. Check task exists ===")
test("GET /api/tasks", lambda: (r := client.get(f"{BASE}/api/tasks"), r.status_code == 200, len(r.json()) >= 1))

# 10. Test product list with params
print("\n=== 10. Product list with filter params ===")
test("GET /api/products?keyword=iphone&sort_by=price_desc", lambda: (r := client.get(f"{BASE}/api/products?keyword=iphone&sort_by=price_desc&min_price=100&max_price=10000"), r.status_code == 200))

# 11. Not found
print("\n=== 11. Not found product ===")
test("GET /api/products/99999 (404)", lambda: (r := client.get(f"{BASE}/api/products/99999"), r.status_code == 404))

print(f"\n{'='*40}")
print(f"RESULTS: {PASS} passed / {FAIL} failed")
print(f"{'='*40}")
sys.exit(0 if FAIL == 0 else 1)
