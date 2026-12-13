"""校园二手交易平台 API 测试脚本 - QA 14 项核心用例"""
import sys
import time
import random
import string
import httpx

BASE = "http://127.0.0.1:8001"
results = []

def record(name, ok, detail=""):
    tag = "PASS" if ok else "FAIL"
    print(f"[{tag}] {name}")
    if detail:
        print(f"        {detail}")
    results.append((name, ok, detail))

client = httpx.Client(timeout=15)

# ===== 1. 健康检查 =====
print("\n=== 1. 健康检查 ===")
try:
    r = client.get(f"{BASE}/api/health")
    record("GET /api/health", r.status_code == 200 and r.json().get("status") == "ok",
           f"status={r.status_code} body={r.text[:120]}")
except Exception as e:
    record("GET /api/health", False, str(e))

# ===== 2. 分类 =====
print("\n=== 2. 分类 ===")
try:
    r = client.get(f"{BASE}/api/categories")
    ok = r.status_code == 200 and isinstance(r.json(), list) and len(r.json()) == 8
    record("GET /api/categories (8个)", ok,
           f"status={r.status_code} count={len(r.json()) if r.status_code==200 else 'N/A'}")
except Exception as e:
    record("GET /api/categories", False, str(e))

# ===== 3. 校区 =====
print("\n=== 3. 校区 ===")
try:
    r = client.get(f"{BASE}/api/campuses")
    ok = r.status_code == 200 and isinstance(r.json(), list) and len(r.json()) == 4
    record("GET /api/campuses (4个)", ok,
           f"status={r.status_code} count={len(r.json()) if r.status_code==200 else 'N/A'}")
except Exception as e:
    record("GET /api/campuses", False, str(e))

# ===== 4. 注册 =====
print("\n=== 4. 注册 ===")
suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=6))
email = f"test_{suffix}@campus.edu"
username = f"qa_{suffix}"
password = "Passw0rd!"
try:
    r = client.post(f"{BASE}/api/users/register", json={
        "email": email, "username": username, "password": password
    })
    ok = r.status_code in (200, 201)
    record("POST /api/users/register", ok, f"status={r.status_code} body={r.text[:180]}")
except Exception as e:
    record("POST /api/users/register", False, str(e))

# ===== 5. 登录拿 JWT =====
print("\n=== 5. 登录 ===")
token = None
try:
    r = client.post(f"{BASE}/api/token", data={"username": email, "password": password})
    ok = r.status_code == 200 and "access_token" in r.json()
    if ok:
        token = r.json()["access_token"]
    record("POST /api/token", ok, f"status={r.status_code} got_token={token is not None}")
except Exception as e:
    record("POST /api/token", False, str(e))

headers = {"Authorization": f"Bearer {token}"} if token else {}

# ===== 6. 当前用户 =====
print("\n=== 6. 当前用户 ===")
user_id = None
if token:
    try:
        r = client.get(f"{BASE}/api/users/me", headers=headers)
        ok = r.status_code == 200 and r.json().get("username") == username
        if ok:
            user_id = r.json().get("id")
        record("GET /api/users/me", ok, f"status={r.status_code} body={r.text[:180]}")
    except Exception as e:
        record("GET /api/users/me", False, str(e))
else:
    record("GET /api/users/me", False, "无 token")

# ===== 7. 发布帖子 =====
print("\n=== 7. 发布帖子 ===")
post_id = None
if token:
    try:
        r = client.post(f"{BASE}/api/posts", headers=headers, json={
            "title": f"QA测试商品_{suffix}",
            "description": "自动化测试发布商品，可忽略。成色全新未拆封。",
            "campus_id": 1,
            "price": 9.9,
            "category_id": 1,
            "post_type": "sell",
            "condition": "new"
        })
        ok = r.status_code in (200, 201)
        if ok:
            post_id = r.json().get("id")
        record("POST /api/posts", ok, f"status={r.status_code} post_id={post_id} body={r.text[:200]}")
    except Exception as e:
        record("POST /api/posts", False, str(e))
else:
    record("POST /api/posts", False, "无 token")

# ===== 8. 帖子列表 =====
print("\n=== 8. 帖子列表 ===")
try:
    r = client.get(f"{BASE}/api/posts", params={"skip": 0, "limit": 10})
    ok = r.status_code == 200 and "posts" in r.json()
    record("GET /api/posts (分页)", ok, f"status={r.status_code} body={r.text[:160]}")
except Exception as e:
    record("GET /api/posts", False, str(e))

# ===== 9. 帖子详情 =====
print("\n=== 9. 帖子详情 ===")
if post_id:
    try:
        r = client.get(f"{BASE}/api/posts/{post_id}")
        ok = r.status_code == 200 and r.json().get("id") == post_id
        record(f"GET /api/posts/{post_id}", ok, f"status={r.status_code} body={r.text[:160]}")
    except Exception as e:
        record("GET /api/posts/{id}", False, str(e))
else:
    record("GET /api/posts/{id}", False, "无 post_id")

# ===== 10. 收藏 =====
print("\n=== 10. 收藏 ===")
if token and post_id:
    try:
        r = client.post(f"{BASE}/api/posts/{post_id}/favorite", headers=headers)
        ok = r.status_code in (200, 201)
        record(f"POST /api/posts/{post_id}/favorite", ok,
               f"status={r.status_code} body={r.text[:160]}")
    except Exception as e:
        record("POST /api/posts/{id}/favorite", False, str(e))
else:
    record("POST /api/posts/{id}/favorite", False, "缺少 token 或 post_id")

# ===== 11. 收藏列表 =====
print("\n=== 11. 收藏列表 ===")
if token:
    try:
        r = client.get(f"{BASE}/api/users/me/favorites", headers=headers)
        ok = r.status_code == 200 and isinstance(r.json(), list)
        record("GET /api/users/me/favorites", ok,
               f"status={r.status_code} count={len(r.json()) if r.status_code==200 else 'N/A'}")
    except Exception as e:
        record("GET /api/users/me/favorites", False, str(e))
else:
    record("GET /api/users/me/favorites", False, "无 token")

# ===== 12. 对自己商品下单 (预期失败) =====
print("\n=== 12. 对自己商品下单 ===")
if token and post_id:
    try:
        r = client.post(f"{BASE}/api/transactions", headers=headers, json={"post_id": post_id})
        ok = r.status_code == 400 and "不能购买自己" in r.text
        record("POST /api/transactions (买自己应失败)", ok,
               f"status={r.status_code} body={r.text[:160]}")
    except Exception as e:
        record("POST /api/transactions", False, str(e))
else:
    record("POST /api/transactions", False, "缺少 token 或 post_id")

# ===== 13. 下架帖子 =====
print("\n=== 13. 更新帖子状态 ===")
if token and post_id:
    try:
        r = client.patch(f"{BASE}/api/posts/{post_id}", headers=headers, json={"status": "hidden"})
        ok = r.status_code == 200 and r.json().get("status") == "hidden"
        record(f"PATCH /api/posts/{post_id} (hidden)", ok,
               f"status={r.status_code} body={r.text[:160]}")
    except Exception as e:
        record("PATCH /api/posts/{id}", False, str(e))
else:
    record("PATCH /api/posts/{id}", False, "缺少 token 或 post_id")

# ===== 14. 取消收藏 =====
print("\n=== 14. 取消收藏 ===")
if token and post_id:
    try:
        # 注意：帖子已 hidden，但 favorite 表的记录还在
        r = client.delete(f"{BASE}/api/posts/{post_id}/favorite", headers=headers)
        ok = r.status_code in (200, 204)
        record(f"DELETE /api/posts/{post_id}/favorite", ok,
               f"status={r.status_code} body={r.text[:160]}")
    except Exception as e:
        record("DELETE /api/posts/{id}/favorite", False, str(e))
else:
    record("DELETE /api/posts/{id}/favorite", False, "缺少 token 或 post_id")

# ===== 总结 =====
passed = sum(1 for _, ok, _ in results if ok)
total = len(results)
print(f"\n{'='*60}")
print(f"总结：通过 {passed}/{total} 项")
fails = [(n, d) for n, ok, d in results if not ok]
if fails:
    print("失败项：")
    for n, d in fails:
        print(f"  - {n}: {d}")
else:
    print("全部通过！")
print(f"{'='*60}")

client.close()
sys.exit(0 if passed == total else 1)
