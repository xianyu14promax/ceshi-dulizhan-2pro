"""深度检查补的回归测试（前后端/业务逻辑一致性）。

覆盖本轮发现并修复的问题：
1) 禁用账号旧会话在购物车 / 支付接口上仍可用（before_request 统一失效）
2) 后台改商品名称/描述、轮播标题后英文前台未同步
3) 后台用户列表“累计实付/累计订单”把未支付、已取消订单也计入
4) 演示数据的优惠折扣写死 10%/$20，不跟随优惠码配置且不累计 used_count
5) 后台新增品类+商品后「重置演示数据」500；重置后遗留新增商品
6) 下架商品仍留在首页热销并占用 8 个名额
7) 未购买买家评价被标为“已购用户”
8) 购物车“可用优惠码”包含已过期 / 已用完的优惠码
9) 优惠码门槛不足时前端把残留 coupon_code 误当“已应用”
"""
from __future__ import annotations

import re
import unittest

from purrfeeder import create_app
from purrfeeder.db import get_db
from purrfeeder.i18n import tr_variant_label
from tests.pg_support import reset_database, test_database_url

ADDR = {
    "fName": "Deep Audit", "fPhone": "+1 408 555 0100", "fEmail": "deep.audit@example.com",
    "fCountry": "美国", "fState": "CA", "fCity": "San Jose", "fZip": "95112", "fAddr": "1 Audit St",
}


class DeepAuditTestCase(unittest.TestCase):
    def setUp(self) -> None:
        db_url = test_database_url()
        reset_database(db_url)
        self.app = create_app({"TESTING": True, "DATABASE_URL": db_url, "SECRET_KEY": "deep-audit"})
        self.admin = self.app.test_client()
        self.guest = self.app.test_client()

    # ------------------------------------------------------------------ helpers
    def _admin_login(self):
        r = self.admin.post("/api/admin/login", json={"account": "admin", "password": "123456"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))

    def _register(self, client, email="deep.audit@example.com", name="DeepAudit"):
        r = client.post("/api/auth/send-code", json={"email": email, "purpose": "register"})
        code = r.get_json()["devCode"]
        r = client.post("/api/auth/register", json={"name": name, "email": email, "password": "buyer123", "code": code})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))

    def _place_order(self, client, product_id=24, qty=1, pay=False, email="deep.audit@example.com"):
        r = client.post("/api/cart/items", json={"product_id": product_id, "qty": qty})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        r = client.post("/api/orders", json={**ADDR, "fEmail": email, "payment_method": "wechat"})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        body = r.get_json()
        order_no = body["orderNo"]
        if pay:
            pre = client.post("/api/pay/prepay", json={"orderNo": order_no, "channel": "wechat"}).get_json()
            r = client.post("/api/pay/notify", json={
                "prepay_id": pre["prepayId"], "order_no": pre["orderNo"], "amount": pre["amount"],
                "channel": pre["channel"], "timestamp": pre["timestamp"], "sign": pre["sign"],
                "trade_no": pre["tradeNo"],
            })
            self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        return body

    # ------------------------------------------------------------------ 1
    def test_disabled_session_cart_and_pay_are_invalidated(self):
        buyer = self.app.test_client()
        self._register(buyer)
        body = self._place_order(buyer, pay=False)
        order_no = body["orderNo"]
        self.assertEqual(buyer.post("/api/cart/items", json={"product_id": 24, "qty": 1}).status_code, 200)

        self._admin_login()
        r = self.admin.post("/api/admin/users/status", json={"email": "deep.audit@example.com", "status": "disabled"})
        self.assertEqual(r.status_code, 200)

        # 旧会话：支付接口立即 403，购物车不再关联被禁用用户（回落为新的访客空车）
        r = buyer.post("/api/pay/prepay", json={"orderNo": order_no, "channel": "wechat"})
        self.assertEqual(r.status_code, 403, r.get_data(as_text=True))
        r = buyer.get("/api/pay/status?order_no=" + order_no)
        self.assertEqual(r.status_code, 403, r.get_data(as_text=True))
        cart = buyer.get("/api/cart").get_json()["cart"]
        self.assertEqual(cart["items"], [])
        me = buyer.get("/api/auth/me").get_json()
        self.assertIsNone(me.get("user"))

    # ------------------------------------------------------------------ 2
    def test_admin_edits_sync_to_english_storefront(self):
        self._admin_login()
        p2 = next(x for x in self.admin.get("/api/admin/products").get_json()["list"] if x["id"] == 2)
        r = self.admin.put("/api/admin/products/2", json={
            "name": "静音款（英文同步验证）", "price": p2["price"], "originPrice": p2["originPrice"],
            "stock": p2["stock"], "onShelf": p2["onShelf"], "isFeatured": p2["isFeatured"],
            "category": p2["cat"], "description": "后台新描述 EN-SYNC", "tag": "新标签", "badge": "新角标",
        })
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        en = self.guest.get("/products/2?lang=en").get_data(as_text=True)
        self.assertIn("静音款（英文同步验证）", en)
        self.assertNotIn("PurrFeeder Smart Feeder Silent", en)
        self.assertIn("后台新描述 EN-SYNC", en)
        self.assertNotIn("Low-noise motor", en)
        en_list = self.guest.get("/products?cat=main&lang=en").get_data(as_text=True)
        self.assertIn("静音款（英文同步验证）", en_list)
        self.assertNotIn("PurrFeeder Smart Feeder Silent", en_list)

        # 只改库存/价格（名称、描述等中文文案未变）时，不破坏已同步的英文列
        with self.app.app_context():
            conn = get_db()
            before = conn.execute("SELECT name_en, description_en FROM products WHERE id = 2").fetchone()
        r = self.admin.put("/api/admin/products/2", json={
            "name": "静音款（英文同步验证）", "price": 129, "originPrice": p2["originPrice"], "stock": 60,
            "onShelf": True, "isFeatured": p2["isFeatured"], "category": p2["cat"],
            "description": "后台新描述 EN-SYNC",
        })
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        with self.app.app_context():
            conn = get_db()
            after = conn.execute("SELECT name_en, description_en, price FROM products WHERE id = 2").fetchone()
            self.assertEqual(after["name_en"], before["name_en"])
            self.assertEqual(after["description_en"], before["description_en"])
            self.assertEqual(float(after["price"]), 129.0)

        # 轮播：改中文标题后英文首页同步
        banners = self.admin.get("/api/admin/banners").get_json()["list"]
        bid = banners[0]["id"]
        r = self.admin.put(f"/api/admin/banners/{bid}", json={"title": "全新横幅标题 XYZ", "subtitle": "全新副标题"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        home_en = self.guest.get("/?lang=en").get_data(as_text=True)
        self.assertIn("全新横幅标题 XYZ", home_en)
        self.assertNotIn("Multi-pet home", home_en)
        home_zh = self.guest.get("/?lang=zh").get_data(as_text=True)
        self.assertIn("全新横幅标题 XYZ", home_zh)

    # ------------------------------------------------------------------ 3
    def test_admin_users_total_spent_only_counts_paid_orders(self):
        buyer = self.app.test_client()
        self._register(buyer)
        self._admin_login()

        def user_row():
            return next(x for x in self.admin.get("/api/admin/users").get_json()["list"]
                        if x["email"] == "deep.audit@example.com")

        # 未支付订单
        body = self._place_order(buyer, product_id=24, pay=False)
        order_no = body["orderNo"]
        self.assertEqual(user_row()["orderCount"], 0)
        self.assertEqual(user_row()["totalSpent"], 0.0)
        # 取消后仍不计
        self.assertEqual(buyer.post(f"/api/orders/{order_no}/cancel", json={}).status_code, 200)
        self.assertEqual(user_row()["orderCount"], 0)
        self.assertEqual(user_row()["totalSpent"], 0.0)
        # 真正支付一笔 → 计入
        paid = self._place_order(buyer, product_id=24, pay=True)
        u = user_row()
        self.assertEqual(u["orderCount"], 1)
        self.assertAlmostEqual(float(u["totalSpent"]), float(paid["total"]), places=2)

    # ------------------------------------------------------------------ 4 & 5
    def test_demo_seed_follows_coupon_config_and_reset_removes_admin_extras(self):
        self._admin_login()
        # 后台把 PURR10 改成 20% 折扣、停用 WELCOME
        r = self.admin.put("/api/admin/coupons/PURR10", json={
            "code": "PURR10", "type": "percent", "value": 20, "minSubtotal": 0, "maxUses": 0, "expiresAt": "", "enabled": True,
        })
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        r = self.admin.put("/api/admin/coupons/WELCOME", json={
            "code": "WELCOME", "type": "fixed", "value": 20, "minSubtotal": 0, "maxUses": 0, "expiresAt": "", "enabled": False,
        })
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        r = self.admin.post("/api/admin/demo/seed")
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(r.get_json()["orders"], 24)
        with self.app.app_context():
            conn = get_db()
            rows = conn.execute("SELECT subtotal, discount, coupon_code FROM orders").fetchall()
            p10 = [x for x in rows if x["coupon_code"] == "PURR10"]
            self.assertTrue(p10)
            self.assertTrue(all(abs(x["discount"] - round(x["subtotal"] * 0.20, 2)) < 0.01 for x in p10), p10)
            self.assertFalse(any(x["coupon_code"] == "WELCOME" for x in rows))  # 已停用 → 不再写进演示订单
            self.assertEqual(conn.execute("SELECT used_count FROM coupons WHERE code='PURR10'").fetchone()["used_count"], len(p10))
            self.assertEqual(conn.execute("SELECT used_count FROM coupons WHERE code='WELCOME'").fetchone()["used_count"], 0)

        # 新增品类 + 品类下新增商品
        r = self.admin.post("/api/admin/categories", json={"name": "审计品类", "nameEn": "Audit Cat", "slug": "audit-cat"})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        r = self.admin.post("/api/admin/products", json={
            "name": "审计新商品", "price": 9.9, "stock": 5, "category": "audit-cat",
            "images": ["images/product_1.png"], "onShelf": True,
        })
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        new_pid = r.get_json()["product"]["id"]
        # 新建商品在英文页可见（不再空名称）
        r = self.admin.put(f"/api/admin/products/{new_pid}", json={
            "name": "审计新商品改名", "price": 9.9, "stock": 5, "onShelf": True, "category": "audit-cat",
        })
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertIn("审计新商品改名", self.guest.get(f"/products/{new_pid}?lang=en").get_data(as_text=True))

        # 重置：不再 500，新增商品/品类被清除，订单清空
        r = self.admin.post("/api/admin/demo/reset")
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(self.admin.get("/api/admin/products").get_json()["list"].__len__(), 29)
        self.assertFalse(any(x["slug"] == "audit-cat" for x in self.admin.get("/api/admin/categories").get_json()["list"]))
        self.assertEqual(self.admin.get("/api/admin/orders").get_json()["counts"]["all"], 0)

    # ------------------------------------------------------------------ 6
    def test_off_shelf_product_is_removed_from_hot_list_and_feature_limits(self):
        self._admin_login()
        # 24 默认在热销里
        self.assertIn(24, [p["id"] for p in self.admin.get("/api/admin/hot-products").get_json()["list"]])
        # 批量下架 → 自动移出热销；后台热销列表不再含 24，前台首页也不含
        r = self.admin.post("/api/admin/products/batch-shelf", json={"ids": [24], "onShelf": False})
        self.assertEqual(r.status_code, 200)
        res = self.admin.get("/api/admin/hot-products").get_json()
        self.assertNotIn(24, [p["id"] for p in res["list"]])
        self.assertNotIn(24, [p["id"] for p in res["available"]])  # 下架商品也从“可添加”列表消失
        # 下架商品不能被设为热销
        r = self.admin.post("/api/admin/products/24/feature", json={"featured": True})
        self.assertEqual(r.status_code, 400)
        self.assertIn("已下架", r.get_json()["error"])
        # 重新上架后不会自动回到热销（需要后台重新添加）
        self.admin.post("/api/admin/products/batch-shelf", json={"ids": [24], "onShelf": True})
        self.assertNotIn(24, [p["id"] for p in self.admin.get("/api/admin/hot-products").get_json()["list"]])

        # 单个 toggle 下架同样移出热销
        self.admin.post("/api/admin/products/16/feature", json={"featured": True})
        self.assertEqual(self.admin.post("/api/admin/products/16/toggle").status_code, 200)
        self.assertNotIn(16, [p["id"] for p in self.admin.get("/api/admin/hot-products").get_json()["list"]])
        self.admin.post("/api/admin/products/16/toggle")  # 上架回来，不自动恢复热销

        # 8 个名额只统计上架热销商品：现有 {1,17} 在架热销 + 加满 6 个上架商品
        cur = [p["id"] for p in self.admin.get("/api/admin/hot-products").get_json()["list"]]
        self.assertEqual(set(cur), {1, 17})
        candidates = [p["id"] for p in self.admin.get("/api/admin/products").get_json()["list"]
                      if p["onShelf"] and not p["isFeatured"]][:6]
        for pid in candidates:
            self.assertEqual(self.admin.post(f"/api/admin/products/{pid}/feature", json={"featured": True}).status_code, 200)
        hot = self.admin.get("/api/admin/hot-products").get_json()["list"]
        self.assertEqual(len(hot), 8)
        self.assertTrue(all(p["onShelf"] for p in hot))
        # 第 9 个被拒
        extra = next(p["id"] for p in self.admin.get("/api/admin/products").get_json()["list"]
                     if p["onShelf"] and not p["isFeatured"])
        r = self.admin.post(f"/api/admin/products/{extra}/feature", json={"featured": True})
        self.assertEqual(r.status_code, 400)
        # 保存商品时下架 + 勾选热销 → 保存后不热销
        target = candidates[0]
        row = next(p for p in self.admin.get("/api/admin/products").get_json()["list"] if p["id"] == target)
        r = self.admin.put(f"/api/admin/products/{target}", json={
            "name": row["name"], "price": row["price"], "originPrice": row["originPrice"], "stock": row["stock"],
            "onShelf": False, "isFeatured": True, "category": row["cat"],
        })
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertFalse(r.get_json()["product"]["isFeatured"])
        self.assertNotIn(target, [p["id"] for p in self.admin.get("/api/admin/hot-products").get_json()["list"]])

    # ------------------------------------------------------------------ 7
    def test_review_label_reflects_real_purchase(self):
        buyer = self.app.test_client()
        self._register(buyer, email="reviewer@example.com", name="Reviewer")
        # 未买过 → 注册买家
        r = buyer.post("/api/products/2/reviews", json={"rating": 5, "text": "还没买过，先评一句"})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        self.assertEqual(r.get_json()["review"]["variant_label"], "注册买家")
        self.assertEqual(tr_variant_label("注册买家", "en"), "Registered buyer")
        self.assertEqual(tr_variant_label("已购用户", "en"), "Verified Buyer")
        self.assertEqual(tr_variant_label("已购 3L", "en"), "Purchased 3L")
        # 未支付订单也不算已购
        self._place_order(buyer, product_id=2, pay=False, email="reviewer@example.com")
        r = buyer.post("/api/products/2/reviews", json={"rating": 4, "text": "下单没付钱"})
        self.assertEqual(r.get_json()["review"]["variant_label"], "注册买家")
        # 支付后 → 已购用户
        self._place_order(buyer, product_id=2, pay=True, email="reviewer@example.com")
        r = buyer.post("/api/products/2/reviews", json={"rating": 5, "text": "真实购买后的评价"})
        self.assertEqual(r.get_json()["review"]["variant_label"], "已购用户")
        # 英文页面下评价标签正确翻译
        en = self.guest.get("/products/2?lang=en").get_data(as_text=True)
        self.assertIn("Verified Buyer", en)
        self.assertIn("Registered buyer", en)

    # ------------------------------------------------------------------ 8
    def test_cart_promo_hint_skips_expired_and_exhausted_coupons(self):
        with self.app.app_context():
            conn = get_db()
            conn.execute("UPDATE coupons SET expires_at = '2020-01-01' WHERE code = 'WELCOME'")
            conn.execute("UPDATE coupons SET max_uses = 1, used_count = 1 WHERE code = 'PURR10'")
            conn.commit()
        html = self.guest.get("/cart").get_data(as_text=True)
        hint = re.sub(r"<[^>]+>", "", re.search(r'id="couponHint"[^>]*>(.*?)</div>', html, re.S).group(1)).strip()
        self.assertNotIn("PURR10", hint)
        self.assertNotIn("WELCOME", hint)
        self.assertIn('"promo_codes":[]', html.replace(" ", ""))

    # ------------------------------------------------------------------ 10
    def test_app_demo_step_text_has_no_html_tags(self):
        """详情页 App 演示用 textContent 写入状态行，i18n 里带 <b> 会原样显示成标签文本。"""
        from purrfeeder.i18n import T
        for lang in ("zh", "en"):
            for k in ("detail_app_step1", "detail_app_step2", "detail_app_step3"):
                val = T[lang][k]
                self.assertTrue(val.strip(), f"{lang}/{k} empty")
                self.assertNotIn("<", val, f"{lang}/{k} contains markup: {val!r}")
                self.assertNotIn(">", val, f"{lang}/{k} contains markup: {val!r}")

    # ------------------------------------------------------------------ 9
    def test_coupon_below_min_subtotal_is_not_reported_applied(self):
        self._admin_login()
        r = self.admin.post("/api/admin/coupons", json={
            "code": "MIN100", "type": "percent", "value": 10, "minSubtotal": 100, "maxUses": 0, "enabled": True,
        })
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        buyer = self.app.test_client()
        buyer.post("/api/cart/items", json={"product_id": 6, "qty": 2})
        cart = buyer.post("/api/cart/coupon", json={"code": "MIN100"}).get_json()["cart"]
        self.assertTrue(cart["coupon"])
        self.assertGreater(cart["discount"], 0)
        cart = buyer.patch(f"/api/cart/items/{cart['items'][0]['id']}", json={"qty": 1}).get_json()["cart"]
        # 门槛不足：coupon 为 None（未生效）；再次提交同一优惠码应被服务端明确拒绝而不是“已应用”
        self.assertLess(cart["subtotal"], 100)
        self.assertIsNone(cart["coupon"])
        self.assertEqual(cart["discount"], 0.0)
        r = buyer.post("/api/cart/coupon", json={"code": "MIN100"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("还差", r.get_json()["error"])
        # 清除优惠码后 coupon_code 清空
        r = buyer.delete("/api/cart/coupon")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["cart"]["coupon_code"], "")


if __name__ == "__main__":
    unittest.main(verbosity=2)