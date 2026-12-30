from __future__ import annotations

import unittest

from purrfeeder import create_app
from purrfeeder.db import get_db
from tests.pg_support import reset_database, test_database_url


class AdminApiTestCase(unittest.TestCase):
    def setUp(self) -> None:
        db_url = test_database_url()
        reset_database(db_url)
        self.app = create_app({
            "TESTING": True,
            "DATABASE_URL": db_url,
            "SECRET_KEY": "test-secret",
        })
        self.admin = self.app.test_client()
        self.buyer = self.app.test_client()

    # ------------------------------------------------------------------ helpers
    def admin_login(self):
        resp = self.admin.post("/api/admin/login", json={"account": "admin", "password": "123456"})
        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True))
        return resp.get_json()

    def register_buyer(self, email="buyer@example.com", password="buyer123"):
        # 第二步：注册接入邮箱验证码，演示模式（未配置 SMTP）下 send-code 直接返回 devCode
        code_resp = self.buyer.post("/api/auth/send-code", json={"email": email, "purpose": "register"})
        self.assertEqual(code_resp.status_code, 200, code_resp.get_data(as_text=True))
        code = code_resp.get_json().get("devCode")
        self.assertTrue(code)
        resp = self.buyer.post("/api/auth/register", json={
            "name": "测试买家", "email": email, "password": password, "code": code,
        })
        self.assertEqual(resp.status_code, 201, resp.get_data(as_text=True))
        return resp.get_json()

    def place_order(self, client, items, coupon="", email="buyer@example.com", pay=True):
        for pid, variant, qty in items:
            r = client.post("/api/cart/items", json={"product_id": pid, "variant": variant, "qty": qty})
            self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        if coupon:
            r = client.post("/api/cart/coupon", json={"code": coupon})
            self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        r = client.post("/api/orders", json={
            "fName": "测试买家", "fPhone": "+1 555 010 2233", "fEmail": email,
            "fCountry": "美国", "fState": "CA", "fCity": "San Jose", "fZip": "95112",
            "fAddr": "123 Cat Street", "payment_method": "paypal",
        })
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        body = r.get_json()
        order_no = body["order"]["order_no"]
        if pay:
            pre = client.post("/api/pay/prepay", json={"orderNo": order_no, "channel": "paypal"})
            self.assertEqual(pre.status_code, 200, pre.get_data(as_text=True))
            p = pre.get_json()
            rpay = client.post("/api/pay/notify", json={
                "prepay_id": p["prepayId"], "order_no": p["orderNo"], "amount": p["amount"],
                "channel": p["channel"], "timestamp": p["timestamp"], "sign": p["sign"],
                "trade_no": p["tradeNo"],
            })
            self.assertEqual(rpay.status_code, 200, rpay.get_data(as_text=True))
            self.assertTrue(rpay.get_json()["firstPaid"])
            orders = client.get("/api/orders").get_json()["orders"]
            body["order"] = next(o for o in orders if o["order_no"] == order_no)
        return body

    # ------------------------------------------------------------------ tests
    def test_migrations_add_columns(self) -> None:
        with self.app.app_context():
            conn = get_db()
            def cols(table):
                return [r["column_name"] for r in conn.execute(
                    "SELECT column_name FROM information_schema.columns WHERE table_name = %s", (table,)
                ).fetchall()]
            for c in ("on_shelf", "hot_sort", "stock", "price"):
                self.assertIn(c, cols("products"))
            for c in ("shipping_carrier", "status_logs_json", "tracking_no"):
                self.assertIn(c, cols("orders"))
            for c in ("review_note", "reviewed_at", "refunded_at"):
                self.assertIn(c, cols("returns"))
            self.assertIn("status", cols("users"))
            self.assertIn("expires_at", cols("coupons"))

    def test_auth_gate_and_buyer_forbidden(self) -> None:
        self.assertEqual(self.admin.get("/api/admin/me").status_code, 401)
        self.assertEqual(self.admin.post("/api/admin/login", json={"account": "admin", "password": "bad"}).status_code, 401)

        # 买家账号
        self.register_buyer()
        r = self.buyer.post("/api/admin/login", json={"account": "buyer@example.com", "password": "buyer123"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.get_json()["code"], "buyer")
        self.assertIn("普通买家账号", r.get_json()["error"])
        # 已以买家身份登录时直接访问 /api/admin/me 也是 403
        r = self.buyer.get("/api/admin/me")
        self.assertEqual(r.status_code, 403)
        self.assertIn("普通买家账号", r.get_json()["error"])
        # 未登录直接请求后台数据接口 → 401；买家登录态直接请求 → 403
        self.assertEqual(self.admin.get("/api/admin/products").status_code, 401)
        self.assertEqual(self.buyer.get("/api/admin/products").status_code, 403)
        self.assertEqual(self.buyer.post("/api/admin/products/1/toggle").status_code, 403)
        # 后台页面可访问（由前端门禁）
        page = self.admin.get("/admin")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("PurrFeeder 商家后台", html)
        self.assertNotIn("本机浏览器", html)
        self.assertNotIn("pf_users", html)
        self.assertNotIn("pf_subscribers", html)

        # 管理员登录
        body = self.admin_login()
        self.assertTrue(body["ok"])
        self.assertTrue(body["user"]["isAdmin"])
        self.assertEqual(self.admin.get("/api/admin/me").status_code, 200)
        self.assertTrue(self.admin.get("/api/admin/overview").get_json()["ok"])
        self.assertTrue(self.admin.get("/api/admin/products").get_json()["ok"])
        # 退出
        self.assertTrue(self.admin.post("/api/admin/logout").get_json()["ok"])
        self.assertEqual(self.admin.get("/api/admin/me").status_code, 401)

    def test_locked_user_cannot_login(self) -> None:
        self.register_buyer("locked@example.com")
        with self.app.app_context():
            conn = get_db()
            conn.execute("UPDATE users SET status = 'locked' WHERE lower(email) = 'locked@example.com'")
            conn.commit()
        r = self.buyer.post("/api/auth/login", json={"account": "locked@example.com", "password": "buyer123"})
        self.assertEqual(r.status_code, 403)
        self.assertIn("禁用", r.get_json()["error"])

    def test_product_admin_and_storefront_sync(self) -> None:
        self.admin_login()

        # 改价 / 改库存 / 下架校验
        bad = self.admin.put("/api/admin/products/1", json={"name": "x", "price": -1, "stock": 10})
        self.assertEqual(bad.status_code, 400)
        bad = self.admin.put("/api/admin/products/1", json={"name": "x", "price": 99, "originPrice": 50, "stock": 10})
        self.assertEqual(bad.status_code, 400)
        self.assertIn("划线原价", bad.get_json()["error"])

        r = self.admin.put("/api/admin/products/1", json={"name": "PurrFeeder 智能喂食器 Pro", "price": 99, "originPrice": 129, "stock": 50, "onShelf": True})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        p = r.get_json()["product"]
        self.assertEqual(p["price"], 99.0)
        self.assertEqual(p["stock"], 50)

        detail = self.buyer.get("/api/products/1").get_json()
        prod = detail.get("product") or detail
        self.assertEqual(float(prod["price"]), 99.0)
        self.assertEqual(int(prod["stock"]), 50)
        html = self.buyer.get("/products/1").get_data(as_text=True)
        self.assertIn("PurrFeeder 智能喂食器 Pro", html)
        with self.app.app_context():
            conn = get_db()
            vstocks = [r["stock"] for r in conn.execute("SELECT stock FROM product_variants WHERE product_id = 1").fetchall()]
            self.assertEqual(vstocks, [50, 50, 50, 50])

        # 下架 id18（配件）
        r = self.admin.post("/api/admin/products/18/toggle")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["product"]["onShelf"])
        # 前台详情页加购区不再出现 18
        html = self.buyer.get("/products/1").get_data(as_text=True)
        self.assertNotIn('data-product-id="18"', html)
        # 加购下架商品失败
        r = self.buyer.post("/api/cart/items", json={"product_id": 18, "variant": "", "qty": 1})
        self.assertEqual(r.status_code, 400)
        self.assertIn("已下架", r.get_json()["error"])
        # 列表不含 18
        listing = self.buyer.get("/api/products?cat=parts&per_page=50").get_json()
        self.assertFalse(any(int(p["id"]) == 18 for p in listing["items"]))
        # 重新上架
        r = self.admin.post("/api/admin/products/18/toggle")
        self.assertTrue(r.get_json()["product"]["onShelf"])

        # 库存改 0 → 售罄
        r = self.admin.put("/api/admin/products/17", json={"name": "测试耗材", "price": 19, "originPrice": None, "stock": 0, "onShelf": True})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        html = self.buyer.get("/products/17").get_data(as_text=True)
        self.assertIn("已售罄", html)
        r = self.buyer.post("/api/cart/items", json={"product_id": 17, "variant": "", "qty": 1})
        self.assertEqual(r.status_code, 400)
        self.assertIn("已售罄", r.get_json()["error"])

        # 补货 +50
        p16_before = next(x for x in self.admin.get("/api/admin/products").get_json()["list"] if x["id"] == 16)
        r = self.admin.post("/api/admin/products/restock", json={"ids": [16], "amount": 50})
        self.assertTrue(r.get_json()["ok"])
        p16_after = next(x for x in self.admin.get("/api/admin/products").get_json()["list"] if x["id"] == 16)
        self.assertEqual(p16_after["stock"], p16_before["stock"] + 50)

        # 全部补货至默认库存（主机 120，其余 100）
        r = self.admin.post("/api/admin/products/restock", json={"ids": [1, 16, 17], "mode": "default"})
        self.assertTrue(r.get_json()["ok"])
        plist = {x["id"]: x for x in self.admin.get("/api/admin/products").get_json()["list"]}
        self.assertEqual(plist[1]["stock"], 120)
        self.assertEqual(plist[16]["stock"], 100)
        self.assertEqual(plist[17]["stock"], 100)
        with self.app.app_context():
            conn = get_db()
            vstocks = sorted(r["stock"] for r in conn.execute("SELECT stock FROM product_variants WHERE product_id = 1").fetchall())
            self.assertEqual(vstocks, [45, 60, 80, 120])

    def test_order_ship_advance_and_account_sync(self) -> None:
        self.register_buyer()
        order = self.place_order(self.buyer, [(1, "深青绿 · 3L", 1), (16, "加价购", 1)], coupon="PURR10")["order"]
        order_no = order["order_no"]
        self.assertAlmostEqual(float(order["total"]), 106.20, places=2)
        self.assertEqual([l["status"] for l in order["status_logs"]], ["待付款", "已下单"])

        self.admin_login()
        listing = self.admin.get("/api/admin/orders?status=0").get_json()
        self.assertEqual(listing["counts"]["0"], 1)
        row = next(o for o in listing["list"] if o["id"] == order_no)
        self.assertEqual(row["statusIndex"], 0)
        self.assertEqual(row["address"]["fCity"], "San Jose")
        self.assertEqual(len(row["items"]), 2)

        # 发货
        r = self.admin.post(f"/api/admin/orders/{order_no}/ship", json={"trackingNo": "PF20261229TEST", "carrier": "DHL"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(r.get_json()["order"]["statusIndex"], 1)
        self.assertEqual(r.get_json()["order"]["status"], "已发货")
        self.assertIn("PF20261229TEST", self.buyer.get("/account").get_data(as_text=True))
        self.assertIn("DHL", self.buyer.get("/account").get_data(as_text=True))
        # 已发货改单号不重复写日志
        r = self.admin.post(f"/api/admin/orders/{order_no}/ship", json={"trackingNo": "PF20261229NEW", "carrier": "FedEx"})
        self.assertEqual(r.get_json()["message"], "物流单号已更新")
        self.assertEqual([l["status"] for l in r.get_json()["order"]["statusLogs"]], ["待付款", "已下单", "已发货"])
        # 不能跳级
        r = self.admin.post(f"/api/admin/orders/{order_no}/status", json={"statusIndex": 3})
        self.assertEqual(r.status_code, 400)
        # 1 → 2 → 3
        r = self.admin.post(f"/api/admin/orders/{order_no}/status", json={"statusIndex": 2})
        self.assertEqual(r.get_json()["order"]["status"], "运输中")
        r = self.admin.post(f"/api/admin/orders/{order_no}/status", json={"statusIndex": 3})
        self.assertEqual(r.get_json()["order"]["status"], "已签收")
        self.assertEqual([l["status"] for l in r.get_json()["order"]["statusLogs"]], ["待付款", "已下单", "已发货", "运输中", "已签收"])
        account_html = self.buyer.get("/account").get_data(as_text=True)
        self.assertIn("PF20261229NEW", account_html)
        self.assertIn("已签收", account_html)
        # 已签收不可改单号
        r = self.admin.post(f"/api/admin/orders/{order_no}/ship", json={"trackingNo": "X", "carrier": "DHL"})
        self.assertEqual(r.status_code, 400)
        # 已签收后不能更推进
        r = self.admin.post(f"/api/admin/orders/{order_no}/status", json={"statusIndex": 3})
        self.assertEqual(r.status_code, 400)

    def test_unpaid_order_cannot_ship(self) -> None:
        self.register_buyer()
        order = self.place_order(self.buyer, [(1, "深青绿 · 3L", 1)], pay=False)["order"]
        self.assertEqual(order["pay_status"], "unpaid")
        self.admin_login()
        r = self.admin.post(f"/api/admin/orders/{order['order_no']}/ship", json={"trackingNo": "X", "carrier": "DHL"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("尚未付款", r.get_json()["error"])

    def test_return_review_reject_refund(self) -> None:
        self.register_buyer()
        with self.app.app_context():
            conn = get_db()
            stock_before = int(conn.execute("SELECT stock FROM products WHERE id = 1").fetchone()["stock"])
            vstock_before = int(conn.execute(
                "SELECT stock FROM product_variants WHERE product_id = 1 AND label = ?", ("深青绿 · 3L",)
            ).fetchone()["stock"])
        order_no = self.place_order(self.buyer, [(1, "深青绿 · 3L", 1)])["order"]["order_no"]
        with self.app.app_context():
            conn = get_db()
            self.assertEqual(int(conn.execute("SELECT stock FROM products WHERE id = 1").fetchone()["stock"]), stock_before - 1)
            self.assertEqual(int(conn.execute(
                "SELECT stock FROM product_variants WHERE product_id = 1 AND label = ?", ("深青绿 · 3L",)
            ).fetchone()["stock"]), vstock_before - 1)
        self.admin_login()
        self.admin.post(f"/api/admin/orders/{order_no}/ship", json={"trackingNo": "SF001", "carrier": "顺丰国际"})
        self.admin.post(f"/api/admin/orders/{order_no}/status", json={"statusIndex": 2})
        self.admin.post(f"/api/admin/orders/{order_no}/status", json={"statusIndex": 3})

        # 买家提交售后（第 1 条：将被驳回）
        r = self.buyer.post("/api/returns", json={"order_no": order_no, "type": "换货", "reason": "想换个颜色试试"})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        rno1 = r.get_json()["return"]["return_no"]
        # 重复提交同订单售后被拦截
        dup = self.buyer.post("/api/returns", json={"order_no": order_no, "type": "退货", "reason": "又提交一次试试"})
        self.assertEqual(dup.status_code, 400)
        self.assertIn("已提交过售后", dup.get_json()["error"])

        listing = self.admin.get("/api/admin/returns?status=待审核").get_json()
        self.assertEqual(listing["counts"]["待审核"], 1)
        item = listing["list"][0]
        self.assertEqual(item["id"], rno1)
        self.assertEqual(item["orderId"], order_no)
        self.assertEqual(item["email"], "buyer@example.com")

        # 驳回不填原因 → 400
        r = self.admin.post(f"/api/admin/returns/{rno1}/review", json={"approved": False, "note": ""})
        self.assertEqual(r.status_code, 400)
        r = self.admin.post(f"/api/admin/returns/{rno1}/review", json={"approved": False, "note": "商品无质量问题，暂不支持换色"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["return"]["status"], "已驳回")
        html = self.buyer.get("/account").get_data(as_text=True)
        self.assertIn("已驳回", html)
        self.assertIn("暂不支持换色", html)
        # 驳斥后订单仍为已签收且不在售后中 tab
        o = self.admin.get(f"/api/admin/orders/{order_no}").get_json()["order"]
        self.assertEqual(o["status"], "已签收")
        self.assertEqual(o["afterSaleStatus"], "售后已驳回")
        # 被驳回后可以重新申请
        r = self.buyer.post("/api/returns", json={"order_no": order_no, "type": "退货", "reason": "还是想退货，再申请一次"})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        rno2 = r.get_json()["return"]["return_no"]

        # 通过（不填备注 → 服务端生成默认备注）
        r = self.admin.post(f"/api/admin/returns/{rno2}/review", json={"approved": True, "note": ""})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        ret = r.get_json()["return"]
        self.assertEqual(ret["status"], "已通过")
        self.assertIn("5–7 个工作日", ret["reviewNote"])
        self.assertIn("$89.00", ret["reviewNote"])
        html = self.buyer.get("/account").get_data(as_text=True)
        self.assertIn("已通过", html)
        self.assertIn("退款处理中", html)
        self.assertIn("5–7 个工作日", html)
        # 已审核不可再审
        r = self.admin.post(f"/api/admin/returns/{rno2}/review", json={"approved": False, "note": "再驳回一次"})
        self.assertEqual(r.status_code, 409)

        # 确认退款完成
        r = self.admin.post(f"/api/admin/returns/{rno2}/refund")
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(r.get_json()["return"]["status"], "已退款")
        self.assertTrue(r.get_json()["return"]["refundedAt"])
        o = self.admin.get(f"/api/admin/orders/{order_no}").get_json()["order"]
        self.assertEqual(o["status"], "已退款")
        self.assertTrue(o["refunded"])
        self.assertEqual(o["statusIndex"], 3)
        self.assertEqual(o["afterSaleStatus"], "已退款")
        # 库存回补：商品库存与商品 1 对应规格库存各加回 1
        with self.app.app_context():
            conn = get_db()
            self.assertEqual(int(conn.execute("SELECT stock FROM products WHERE id = 1").fetchone()["stock"]), stock_before)
            self.assertEqual(int(conn.execute(
                "SELECT stock FROM product_variants WHERE product_id = 1 AND label = ?", ("深青绿 · 3L",)
            ).fetchone()["stock"]), vstock_before)
        # 重复调退款接口：被拒且库存不再增加
        r = self.admin.post(f"/api/admin/returns/{rno2}/refund")
        self.assertEqual(r.status_code, 409)
        with self.app.app_context():
            conn = get_db()
            self.assertEqual(int(conn.execute("SELECT stock FROM products WHERE id = 1").fetchone()["stock"]), stock_before)
            self.assertEqual(int(conn.execute(
                "SELECT stock FROM product_variants WHERE product_id = 1 AND label = ?", ("深青绿 · 3L",)
            ).fetchone()["stock"]), vstock_before)
        html = self.buyer.get("/account").get_data(as_text=True)
        self.assertIn("已退款", html)
        # 已退款订单不可再发货 / 推进
        r = self.admin.post(f"/api/admin/orders/{order_no}/ship", json={"trackingNo": "X", "carrier": "DHL"})
        self.assertEqual(r.status_code, 400)
        r = self.admin.post(f"/api/admin/orders/{order_no}/status", json={"statusIndex": 3})
        self.assertEqual(r.status_code, 400)
        # 统计只算有效支付订单：已退款后订单数与成交金额都归零
        stats = self.admin.get("/api/admin/overview").get_json()["stats"]
        self.assertEqual(stats["orderCount"], 0)
        self.assertEqual(stats["revenue"], 0.0)
        # 售后 tab 计数
        lst = self.admin.get("/api/admin/orders?status=aftersale").get_json()
        self.assertEqual(lst["counts"]["aftersale"], 1)
        self.assertEqual(len(lst["list"]), 1)

    def test_coupon_admin_and_checkout_integration(self) -> None:
        self.admin_login()
        # 新建
        r = self.admin.post("/api/admin/coupons", json={
            "code": "vip50", "type": "percent", "value": 50, "minSubtotal": 100, "maxUses": 2,
            "expiresAt": "2099-12-31", "enabled": True,
        })
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        c = r.get_json()["coupon"]
        self.assertEqual(c["code"], "VIP50")
        self.assertEqual(c["label"], "VIP50（5 折）")
        self.assertTrue(c["enabled"])
        # 重复编码
        r = self.admin.post("/api/admin/coupons", json={"code": "VIP50", "type": "fixed", "value": 5})
        self.assertEqual(r.status_code, 409)
        # 非法编码 / 数值
        self.assertEqual(self.admin.post("/api/admin/coupons", json={"code": "A!", "type": "percent", "value": 10}).status_code, 400)
        self.assertEqual(self.admin.post("/api/admin/coupons", json={"code": "ABC", "type": "percent", "value": 150}).status_code, 400)
        self.assertEqual(self.admin.post("/api/admin/coupons", json={"code": "ABC", "type": "fixed", "value": 10, "expiresAt": "2026/01/01"}).status_code, 400)
        # 停用 PURR10 → 前台提示已停用
        r = self.admin.post("/api/admin/coupons/PURR10/toggle")
        self.assertFalse(r.get_json()["coupon"]["enabled"])
        self.admin.post("/api/admin/coupons/PURR10/toggle")  # 重新启用

        # 停用 PURR10 后前台校验
        self.admin.post("/api/admin/coupons/PURR10/toggle")
        self.buyer.post("/api/cart/items", json={"product_id": 1, "variant": "深青绿 · 3L", "qty": 1})
        r = self.buyer.post("/api/cart/coupon", json={"code": "PURR10"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("停用", r.get_json()["error"])
        self.admin.post("/api/admin/coupons/PURR10/toggle")

        # 门槛未满
        r = self.buyer.post("/api/cart/coupon", json={"code": "VIP50"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("还差", r.get_json()["error"])
        # 加满 100 后可用
        self.buyer.post("/api/cart/items", json={"product_id": 16, "variant": "加价购", "qty": 1})
        r = self.buyer.post("/api/cart/coupon", json={"code": "VIP50"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertAlmostEqual(float(r.get_json()["cart"]["discount"]), 59.0, places=2)

        # 过期券
        r = self.admin.post("/api/admin/coupons", json={"code": "OLD01", "type": "fixed", "value": 5, "expiresAt": "2020-01-01", "enabled": True})
        self.assertEqual(r.status_code, 201)
        self.buyer.post("/api/cart/coupon", json={"code": "VIP50"})  # 清除
        self.buyer.delete("/api/cart/coupon")
        r = self.buyer.post("/api/cart/coupon", json={"code": "OLD01"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("过期", r.get_json()["error"])

        # 列表 / 编辑 / 删除
        lst = self.admin.get("/api/admin/coupons").get_json()["list"]
        self.assertTrue(any(x["code"] == "OLD01" for x in lst))
        r = self.admin.put("/api/admin/coupons/OLD01", json={"code": "OLD02", "type": "fixed", "value": 8, "minSubtotal": 0, "maxUses": 0, "expiresAt": "", "enabled": False})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(r.get_json()["coupon"]["code"], "OLD02")
        self.assertFalse(r.get_json()["coupon"]["enabled"])
        r = self.admin.delete("/api/admin/coupons/OLD02")
        self.assertEqual(r.status_code, 200)
        r = self.buyer.post("/api/cart/coupon", json={"code": "OLD02"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("无效", r.get_json()["error"])

    def test_users_and_subscribers(self) -> None:
        self.register_buyer("keep@example.com", "oldpwd1")
        order_no = self.place_order(self.buyer, [(16, "", 1)], email="keep@example.com")["order"]["order_no"]
        self.admin_login()
        data = self.admin.get("/api/admin/users").get_json()
        u = next(x for x in data["list"] if x["email"] == "keep@example.com")
        self.assertEqual(u["orderCount"], 1)
        self.assertGreater(u["totalSpent"], 0)
        # 管理员不在买家列表
        self.assertFalse(any(x["email"] == "admin@purrfeeder.com" for x in data["list"]))

        # 重置密码（太短 → 400）
        r = self.admin.post("/api/admin/users/password", json={"email": "keep@example.com", "password": "123"})
        self.assertEqual(r.status_code, 400)
        r = self.admin.post("/api/admin/users/password", json={"email": "keep@example.com", "password": "newpwd123"})
        self.assertEqual(r.status_code, 200)
        # 老密码失效、新密码可登录（新 client 避免已有会话干扰）
        fresh = self.app.test_client()
        self.assertEqual(fresh.post("/api/auth/login", json={"account": "keep@example.com", "password": "oldpwd1"}).status_code, 401)
        self.assertEqual(fresh.post("/api/auth/login", json={"account": "keep@example.com", "password": "newpwd123"}).status_code, 200)

        # 订阅：前台提交邮箱 → 后台可见；手动添加 / 重复 / 移除
        r = self.buyer.post("/api/newsletter", json={"email": "sub1@example.com"})
        self.assertIn(r.status_code, (200, 201), r.get_data(as_text=True))
        subs = self.admin.get("/api/admin/subscribers").get_json()["list"]
        self.assertTrue(any(s["email"] == "sub1@example.com" and s["active"] for s in subs))
        r = self.admin.post("/api/admin/subscribers", json={"email": "sub2@example.com"})
        self.assertEqual(r.status_code, 201)
        r = self.admin.post("/api/admin/subscribers", json={"email": "sub2@example.com"})
        self.assertEqual(r.status_code, 409)
        r = self.admin.post("/api/admin/subscribers", json={"email": "not-an-email"})
        self.assertEqual(r.status_code, 400)
        r = self.admin.delete("/api/admin/subscribers/sub2@example.com")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["subscriber"]["active"])
        subs = self.admin.get("/api/admin/subscribers").get_json()["list"]
        self.assertFalse(next(s for s in subs if s["email"] == "sub2@example.com")["active"])

        # 删除账号：买家消失，历史订单保留
        r = self.admin.delete("/api/admin/users/keep@example.com")
        self.assertEqual(r.status_code, 200)
        self.assertIn("历史订单保留", r.get_json()["message"])
        data = self.admin.get("/api/admin/users").get_json()
        self.assertFalse(any(x["email"] == "keep@example.com" for x in data["list"]))
        orders = self.admin.get("/api/admin/orders").get_json()["list"]
        self.assertTrue(any(o["id"] == order_no for o in orders))
        # 已删除账号无法登录
        fresh2 = self.app.test_client()
        self.assertEqual(fresh2.post("/api/auth/login", json={"account": "keep@example.com", "password": "newpwd123"}).status_code, 401)

    def test_featured_product_and_user_status_controls(self) -> None:
        # 商品：设为首页热门推荐 → 首页热销区出现；取消 → 消失
        self.admin_login()
        plist = {x["id"]: x for x in self.admin.get("/api/admin/products").get_json()["list"]}
        pid, prod = next((pid, x) for pid, x in plist.items() if not x["isFeatured"] and x["onShelf"] and x["id"] != 1)
        self.assertFalse(prod["isFeatured"])
        r = self.admin.put(f"/api/admin/products/{pid}", json={
            "name": prod["name"], "price": prod["price"], "originPrice": prod["originPrice"],
            "stock": prod["stock"], "onShelf": prod["onShelf"], "isFeatured": True,
        })
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertTrue(r.get_json()["product"]["isFeatured"])
        with self.app.app_context():
            conn = get_db()
            self.assertEqual(conn.execute("SELECT is_featured FROM products WHERE id = ?", (pid,)).fetchone()["is_featured"], 1)
        home = self.buyer.get("/").get_data(as_text=True)
        self.assertIn(prod["name"], home)
        # 未传 isFeatured 时保持原值（其他调用方不会误清热门标记）
        r = self.admin.put(f"/api/admin/products/{pid}", json={
            "name": prod["name"], "price": prod["price"], "originPrice": prod["originPrice"],
            "stock": prod["stock"], "onShelf": prod["onShelf"],
        })
        self.assertTrue(r.get_json()["product"]["isFeatured"])
        r = self.admin.put(f"/api/admin/products/{pid}", json={
            "name": prod["name"], "price": prod["price"], "originPrice": prod["originPrice"],
            "stock": prod["stock"], "onShelf": prod["onShelf"], "isFeatured": False,
        })
        self.assertFalse(r.get_json()["product"]["isFeatured"])
        with self.app.app_context():
            conn = get_db()
            self.assertEqual(conn.execute("SELECT is_featured FROM products WHERE id = ?", (pid,)).fetchone()["is_featured"], 0)

        # 用户：禁用后无法登录，启用后恢复；管理员不可被禁用
        self.register_buyer("lockme@example.com", "lockpwd1")
        uid = next(x["id"] for x in self.admin.get("/api/admin/users").get_json()["list"] if x["email"] == "lockme@example.com")
        r = self.admin.post("/api/admin/users/status", json={"email": "lockme@example.com", "status": "disabled"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(r.get_json()["status"], "disabled")
        u = next(x for x in self.admin.get("/api/admin/users").get_json()["list"] if x["email"] == "lockme@example.com")
        self.assertEqual(u["status"], "disabled")
        fresh = self.app.test_client()
        r = fresh.post("/api/auth/login", json={"account": "lockme@example.com", "password": "lockpwd1"})
        self.assertEqual(r.status_code, 403)
        self.assertIn("禁用", r.get_json()["error"])
        r = self.admin.post(f"/api/admin/users/{uid}/status", json={"status": "active"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(fresh.post("/api/auth/login", json={"account": "lockme@example.com", "password": "lockpwd1"}).status_code, 200)
        # 非法状态值 + 管理员保护 + 未登录拦截
        self.assertEqual(self.admin.post(f"/api/admin/users/{uid}/status", json={"status": "frozen"}).status_code, 400)
        r = self.admin.post("/api/admin/users/status", json={"email": "admin@purrfeeder.com", "status": "disabled"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("管理员", r.get_json()["error"])
        anon = self.app.test_client()
        self.assertEqual(anon.post("/api/admin/users/status", json={"email": "lockme@example.com", "status": "disabled"}).status_code, 401)
        self.assertEqual(anon.post(f"/api/admin/products/{pid}/toggle").status_code, 401)

    def test_demo_seed_then_reset_keeps_accounts(self) -> None:
        self.register_buyer("persist@example.com")
        self.buyer.post("/api/newsletter", json={"email": "persist@example.com"})
        self.admin_login()
        r = self.admin.post("/api/admin/demo/seed")
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(r.get_json()["orders"], 24)
        self.assertEqual(r.get_json()["returns"], 3)
        self.assertEqual(r.get_json()["events"], 1169)

        stats = self.admin.get("/api/admin/overview").get_json()
        s = stats["stats"]
        self.assertEqual(s["visitors"], 1000)
        self.assertEqual(s["addCartRate"], 9.5)
        self.assertEqual(s["conversionRate"], 2.4)
        self.assertEqual(s["cartAbandonRate"], 52.0)
        self.assertEqual(s["orderCount"], 24)
        self.assertEqual(s["pendingOrders"], 8)
        self.assertEqual(s["pendingReturns"], 2)
        self.assertEqual(s["subscriberCount"], 1)
        funnel = {f["key"]: f["users"] for f in s["funnel"]}
        self.assertEqual(funnel, {"visit": 1000, "cart": 95, "checkout": 50, "purchase": 24})
        self.assertEqual(len(s["trend7d"]), 7)
        self.assertEqual(sum(d["orders"] for d in s["trend7d"]), 24)
        self.assertEqual(len(stats["latestOrders"]), 5)
        # 第二步：counts 新增 unpaid（未付款）tab，演示订单全部已支付故为 0
        self.assertEqual(stats["counts"], {"all": 24, "0": 8, "1": 6, "2": 5, "3": 5, "unpaid": 0, "aftersale": 3})

        ret = self.admin.get("/api/admin/returns").get_json()
        self.assertEqual(ret["counts"], {"all": 3, "待审核": 2, "已通过": 1, "已退款": 0, "已驳回": 0})
        approved = next(x for x in ret["list"] if x["status"] == "已通过")
        self.assertIn("5–7 个工作日", approved["reviewNote"])
        # 演示订单包含两种售后状态
        aftersale_orders = self.admin.get("/api/admin/orders?status=aftersale").get_json()["list"]
        self.assertEqual(len(aftersale_orders), 3)

        # 重置业务数据
        r = self.admin.post("/api/admin/demo/reset")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["message"], "业务数据已重置为初始状态")
        self.assertEqual(self.admin.get("/api/admin/me").status_code, 200)  # 管理员仍在线
        self.assertEqual(self.admin.get("/api/admin/orders").get_json()["counts"]["all"], 0)
        self.assertEqual(self.admin.get("/api/admin/returns").get_json()["counts"]["all"], 0)
        coupons = {c["code"]: c for c in self.admin.get("/api/admin/coupons").get_json()["list"]}
        self.assertEqual(set(coupons.keys()), {"PURR10", "WELCOME"})
        self.assertEqual(coupons["PURR10"]["value"], 10.0)
        self.assertTrue(coupons["PURR10"]["enabled"])
        products = {p["id"]: p for p in self.admin.get("/api/admin/products").get_json()["list"]}
        self.assertEqual(products[1]["price"], 89.0)
        self.assertEqual(products[1]["stock"], 120)
        self.assertTrue(products[1]["onShelf"])
        # 重置会恢复种子的上下架状态：默认只有 12/13/15 三款停产/清仓款保持下架，其余全部上架
        off_ids = {p["id"] for p in products.values() if not p["onShelf"]}
        self.assertEqual(off_ids, {12, 13, 15})
        self.assertEqual(products[18]["onShelf"], True)
        users = self.admin.get("/api/admin/users").get_json()
        self.assertTrue(any(u["email"] == "persist@example.com" for u in users["list"]))
        self.assertTrue(any(x["email"] == "persist@example.com" and x["active"] for x in users["subscribers"]))
        stats2 = self.admin.get("/api/admin/overview").get_json()["stats"]
        self.assertEqual(stats2["visitors"], 0)
        self.assertEqual(stats2["orderCount"], 0)

    def test_orders_sort_pagination_and_carrier_consistency(self) -> None:
        from purrfeeder.admin_api import CARRIERS, carrier_mismatch, detect_carrier

        self.admin_login()
        self.assertEqual(self.admin.post("/api/admin/demo/seed").status_code, 200)

        # 不传 pageSize：保持旧行为，返回全部筛选结果（CSV 导出与旧脚本不受影响）
        all_body = self.admin.get("/api/admin/orders").get_json()
        self.assertEqual(len(all_body["list"]), 24)
        self.assertEqual(all_body["filteredTotal"], 24)
        # 演示订单的买家不再重复：24 笔订单对应 24 位不同买家（姓名 / 邮箱 / 地址各不相同）
        self.assertEqual(len({o["email"] for o in all_body["list"]}), 24)
        self.assertEqual(len({o["address"]["fName"] for o in all_body["list"]}), 24)
        self.assertEqual(len({o["address"]["fAddr"] for o in all_body["list"]}), 24)
        # 按下单时间倒序，且首屏 5 条与仪表盘「最新订单」一致（不再出现 12-26 后面跟着 12-25 的乱序）
        dates = [o["createdAt"] for o in all_body["list"]]
        self.assertEqual(dates, sorted(dates, reverse=True))
        latest = self.admin.get("/api/admin/overview").get_json()["latestOrders"]
        self.assertEqual([o["id"] for o in latest], [o["id"] for o in all_body["list"][:5]])

        # 分页：每页 10 条 → 3 页（10 / 10 / 4）；页码越界自动收敛到末页
        p1 = self.admin.get("/api/admin/orders?status=all&page=1&pageSize=10").get_json()
        self.assertEqual((len(p1["list"]), p1["page"], p1["totalPages"], p1["filteredTotal"]), (10, 1, 3, 24))
        self.assertEqual(p1["counts"], all_body["counts"])
        p2 = self.admin.get("/api/admin/orders?status=all&page=2&pageSize=10").get_json()
        p3 = self.admin.get("/api/admin/orders?status=all&page=3&pageSize=10").get_json()
        self.assertEqual((len(p2["list"]), len(p3["list"]), p3["page"]), (10, 4, 3))
        p99 = self.admin.get("/api/admin/orders?status=all&page=99&pageSize=10").get_json()
        self.assertEqual(p99["page"], 3)
        ids = [o["id"] for o in p1["list"] + p2["list"] + p3["list"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids, [o["id"] for o in all_body["list"]])
        # 筛选 + 分页：待发货 8 条 ≤ 每页 10 条 → 1 页
        ship = self.admin.get("/api/admin/orders?status=0&page=1&pageSize=10").get_json()
        self.assertEqual((len(ship["list"]), ship["totalPages"], ship["filteredTotal"]), (8, 1, 8))

        # 物流：演示订单生成的单号必须与物流公司格式一致（不再出现 SF… 单号配 UPS / FedEx / DHL）
        for o in all_body["list"]:
            if o["trackingNo"]:
                self.assertIsNone(carrier_mismatch(o["trackingNo"], o["shippingCarrier"]), o)
                self.assertEqual(detect_carrier(o["trackingNo"]), o["shippingCarrier"], o)
        self.assertEqual({o["shippingCarrier"] for o in all_body["list"] if o["trackingNo"]}, set(CARRIERS))

        # 发货接口：单号格式属于别家承运商时拦截；不传物流公司时按单号格式自动识别
        self.register_buyer()
        order_no = self.place_order(self.buyer, [(16, "", 1)])["order"]["order_no"]
        bad = self.admin.post(f"/api/admin/orders/{order_no}/ship", json={"trackingNo": "SF7000003151", "carrier": "UPS"})
        self.assertEqual(bad.status_code, 400, bad.get_data(as_text=True))
        self.assertEqual(bad.get_json()["code"], "carrier_mismatch")
        self.assertIn("顺丰国际", bad.get_json()["error"])
        bad2 = self.admin.post(f"/api/admin/orders/{order_no}/ship", json={"trackingNo": "1Z999AA11000003288", "carrier": "顺丰国际"})
        self.assertEqual(bad2.status_code, 400, bad2.get_data(as_text=True))
        auto = self.admin.post(f"/api/admin/orders/{order_no}/ship", json={"trackingNo": "SF7000003151"})
        self.assertEqual(auto.status_code, 200, auto.get_data(as_text=True))
        detail = self.admin.get(f"/api/admin/orders/{order_no}").get_json()["order"]
        self.assertEqual(detail["shippingCarrier"], "顺丰国际")
        self.assertEqual(detail["trackingNo"], "SF7000003151")

    def test_logistics_route_for_order_detail_map(self) -> None:
        """订单详情返回物流地图数据：按履约阶段推进进度，未发货返回 None，并随发货生成轨迹。"""
        self.admin_login()
        self.assertEqual(self.admin.post("/api/admin/demo/seed").status_code, 200)
        demo = self.admin.get("/api/admin/orders").get_json()["list"]
        delivered = next(o for o in demo if o["statusIndex"] == 3 and o["trackingNo"])
        transit = next(o for o in demo if o["statusIndex"] == 2 and o["trackingNo"])
        unshipped = next(o for o in demo if o["statusIndex"] == 0 and not o["trackingNo"])

        d = self.admin.get(f"/api/admin/orders/{delivered['id']}").get_json()["order"]
        rt = d["logisticsRoute"]
        self.assertEqual(rt["stage"], "已签收")
        self.assertEqual(rt["progress"], 1.0)
        self.assertEqual([s["status"] for s in rt["steps"]], ["已签收", "运输中", "已发货"])
        self.assertEqual(rt["trackingNo"], delivered["trackingNo"])
        self.assertEqual(rt["carrier"], delivered["shippingCarrier"])
        self.assertTrue(rt["origin"]["name"] and rt["hub"]["name"] and rt["destination"]["city"])
        self.assertIn(delivered["address"]["fCity"], rt["destination"]["city"])
        self.assertTrue(all(s["time"] and s["desc"] for s in rt["steps"]))
        self.assertIn("签收", rt["eta"])

        t = self.admin.get(f"/api/admin/orders/{transit['id']}").get_json()["order"]["logisticsRoute"]
        self.assertEqual((t["stage"], t["progress"]), ("运输中", 0.66))
        self.assertEqual([s["status"] for s in t["steps"]], ["运输中", "已发货"])
        self.assertTrue(t["updatedAt"])

        u = self.admin.get(f"/api/admin/orders/{unshipped['id']}").get_json()["order"]
        self.assertIsNone(u["logisticsRoute"])

        # 新订单发货后立即生成地图数据：已发货进度 0.28，物流公司 / 单号与详情一致
        self.register_buyer()
        order_no = self.place_order(self.buyer, [(1, "深青绿 · 3L", 1)])["order"]["order_no"]
        before = self.admin.get(f"/api/admin/orders/{order_no}").get_json()["order"]
        self.assertIsNone(before["logisticsRoute"])
        r = self.admin.post(f"/api/admin/orders/{order_no}/ship", json={"trackingNo": "1Z999AA10000099999", "carrier": "UPS"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        after = self.admin.get(f"/api/admin/orders/{order_no}").get_json()["order"]["logisticsRoute"]
        self.assertEqual((after["stage"], after["progress"]), ("已发货", 0.28))
        self.assertEqual(after["carrier"], "UPS")
        self.assertEqual([s["status"] for s in after["steps"]], ["已发货"])
        self.assertIn("UPS", after["hub"]["name"])

    def test_products_create_delete_and_batch_shelf(self) -> None:
        self.admin_login()
        payload = {
            "name": "PurrFeeder 智能喂食器 接口自测款", "price": 99.0, "originPrice": 129.0, "stock": 7,
            "category": "main", "tag": "新品", "badge": "", "description": "后台新增接口自测",
            "images": ["images/product_1.png"],
        }
        # 新增：返回 201，编号延续现有最大 id，字段与图片落库
        r = self.admin.post("/api/admin/products", json=payload)
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        created = r.get_json()["product"]
        pid = created["id"]
        self.assertGreater(pid, 29)
        self.assertEqual(created["name"], payload["name"])
        self.assertEqual(created["price"], 99.0)
        self.assertEqual(created["originPrice"], 129.0)
        self.assertEqual(created["stock"], 7)
        self.assertTrue(created["onShelf"])
        self.assertEqual([x["url"] for x in created["images"]], ["images/product_1.png"])
        # 非法输入：缺图 / 缺名称 / 划线价低于售价 / 无效品类 均被拒
        self.assertEqual(self.admin.post("/api/admin/products", json={**payload, "images": []}).status_code, 400)
        self.assertEqual(self.admin.post("/api/admin/products", json={**payload, "name": "  "}).status_code, 400)
        self.assertEqual(self.admin.post("/api/admin/products", json={**payload, "originPrice": 50}).status_code, 400)
        self.assertEqual(self.admin.post("/api/admin/products", json={**payload, "category": "nope"}).status_code, 400)
        # 批量上架 / 下架
        r = self.admin.post("/api/admin/products/batch-shelf", json={"ids": [pid], "onShelf": False})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(r.get_json()["updated"], 1)
        lst = {p["id"]: p for p in self.admin.get("/api/admin/products").get_json()["list"]}
        self.assertFalse(lst[pid]["onShelf"])
        r = self.admin.post("/api/admin/products/batch-shelf", json={"ids": [pid], "onShelf": True})
        self.assertEqual(r.get_json()["updated"], 1)
        lst = {p["id"]: p for p in self.admin.get("/api/admin/products").get_json()["list"]}
        self.assertTrue(lst[pid]["onShelf"])
        self.assertEqual(self.admin.post("/api/admin/products/batch-shelf", json={"ids": [], "onShelf": True}).status_code, 400)
        # 未被引用的商品可删除，删除后列表不再包含它
        r = self.admin.delete(f"/api/admin/products/{pid}")
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertNotIn(pid, {p["id"] for p in self.admin.get("/api/admin/products").get_json()["list"]})
        self.assertEqual(self.admin.delete(f"/api/admin/products/{pid}").status_code, 404)
        # 已被订单引用的商品不可删除：400 + 引导改为下架
        self.register_buyer()
        self.place_order(self.buyer, [(16, "", 1)])
        r = self.admin.delete("/api/admin/products/16")
        self.assertEqual(r.status_code, 400)
        self.assertIn("无法删除", r.get_json()["error"])
        self.assertIn("下架", r.get_json()["error"])
        self.assertIn(16, {p["id"] for p in self.admin.get("/api/admin/products").get_json()["list"]})


if __name__ == "__main__":
    unittest.main()