"""Test pyxianyu - does it actually work for search?"""
import sys

# 检查 pyxianyu 有哪些可用 API
import pyxianyu
print("=== pyxianyu module ===")
print([x for x in dir(pyxianyu) if not x.startswith('_')])

# 尝试导入子模块
try:
    from pyxianyu.core import XianyuClient
    print("\n=== XianyuClient ===")
    print([x for x in dir(XianyuClient) if not x.startswith('_')])
except Exception as e:
    print(f"\nXianyuClient import error: {e}")

try:
    from pyxianyu import apis
    print("\n=== pyxianyu.apis ===")
    print([x for x in dir(apis) if not x.startswith('_')])
except Exception as e:
    print(f"\napis import error: {e}")

# 先看看有没有简单的搜索方法能直接用（不需要登录）
try:
    from pyxianyu.core import XianyuClient
    client = XianyuClient()
    # 看看能不能搜索
    if hasattr(client, 'search'):
        print("\nCalling client.search('iphone')...")
        result = client.search('iphone')
        print(f"Result type: {type(result)}")
        print(f"Result: {str(result)[:500]}")
    elif hasattr(client, 'search_list'):
        print("\nCalling client.search_list('iphone')...")
        result = client.search_list('iphone')
        print(f"Result type: {type(result)}")
        print(f"Result: {str(result)[:500]}")
    else:
        print(f"\nClient methods: {[m for m in dir(client) if not m.startswith('_')]}")
except Exception as e:
    print(f"\nClient usage error: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()
