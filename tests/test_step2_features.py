from __future__ import annotations

import hashlib
import hmac
import time
import unittest

from purrfeeder import create_app
from purrfeeder.db import get_db
from tests.pg_support import reset_database, test_database_url

PAY_SECRET = "purrfeeder_demo_pay_secret_2026"


def _hmac_sign(prepay_id: str, order_no: str, amount: float, channel: str, timestamp: str, secret: str) -> str:
    raw = f"prepay_id={prepay_id}&order_no={order_no}&amount={float(amount):.2f}&channel={channel}&timestamp={timestamp}"
    return hmac.new(secret.encode("utf-8"), raw.encode("utf-8"), hashlib.sha256).hexdigest()


class Step2FeaturesTestCase(unittest.TestCase):
    """第二步：验证码注册/找回/短信登录、轮播热销、多图品类评论、微信支付宝模拟支付。"""

    def setUp(self) -> None:
        db_url = test_database_url()
        reset_database(db_url)
        self.app = create_app({
            "TESTING": True,
            "DATABASE_URL": db_url,
            "SECRET_KEY": "step2-secret",
        })
        self.admin = self.app.test_client()
        self.buyer = self.app.test_client()
        self.guest = self.app.test_client()

    # ------------------------------------------------------------------ helpers
    def admin_login(self):
        r = self.admin.post("/api/admin/login", json={"account": "admin", "password": "123456"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        return r.get_json()

    def send_code(self, client, email, purpose="register"):
        r = client.post("/api/auth/send-code", json={"email": email, "purpose": purpose})
        return r

    def register_buyer(self, email="buyer@example.com", password="buyer123", name="测试买家", client=None):
        c = client or self.buyer
        code_resp = self.send_code(c, email, "register")
        self.assertEqual(code_resp.status_code, 200, code_resp.get_data(as_text=True))
        code = code_resp.get_json()["devCode"]
        r = c.post("/api/auth/register", json={
            "name": name, "email": email, "password": password, "code": code,
        })
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        return r.get_json()

    def sql(self, query, params=(), fetchone=False, fetchall=False):
        with self.app.app_context():
            conn = get_db()
            cur = conn.execute(query, params)
            if fetchone:
                return cur.fetchone()
            if fetchall:
                return cur.fetchall()
            conn.commit()

    def place_order(self, client, items, payment_method="wechat", coupon="", email="buyer@example.com"):
        for pid, variant, qty in items:
            r = client.post("/api/cart/items", json={"product_id": pid, "variant": variant, "qty": qty})
            self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        if coupon:
            r = client.post("/api/cart/coupon", json={"code": coupon})
            self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        r = client.post("/api/orders", json={
            "fName": "测试买家", "fPhone": "+1 555 010 2233", "fEmail": email,
            "fCountry": "美国", "fState": "CA", "fCity": "San Jose", "fZip": "95112",
            "fAddr": "123 Cat Street", "payment_method": payment_method,
        })
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        return r.get_json()

    # ------------------------------------------------------------------ 1. 验证码
    def test_email_code_register_reset_and_sms(self) -> None:
        # 参数校验
        self.assertEqual(self.send_code(self.buyer, "not-an-email").status_code, 400)
        self.assertEqual(self.buyer.post("/api/auth/send-code", json={"email": "a@b.com", "purpose": "bad"}).status_code, 400)
        nobody = self.send_code(self.buyer, "nobody@example.com", "reset")
        self.assertEqual(nobody.status_code, 200)
        nb = nobody.get_json()
        self.assertFalse(nb.get("devCode"))
        self.assertFalse(nb.get("codeInConsole"))

        email = "newuser@example.com"
        r = self.send_code(self.buyer, email, "register")
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        body = r.get_json()
        self.assertTrue(body.get("demo"))
        code = body.get("devCode")
        self.assertTrue(code and len(code) == 6 and code.isdigit())

        # 60 秒内重复发送被限流
        r2 = self.send_code(self.buyer, email, "register")
        self.assertEqual(r2.status_code, 429)
        self.assertIn("秒后再试", r2.get_json()["error"])
        self.assertGreater(r2.get_json()["retryAfter"], 0)

        # 注册：缺码 / 错码失败
        base = {"name": "新用户", "email": email, "password": "secret1"}
        self.assertEqual(self.buyer.post("/api/auth/register", json=base).status_code, 400)
        wrong = "000000" if code != "000000" else "111111"
        r = self.buyer.post("/api/auth/register", json={**base, "code": wrong})
        self.assertEqual(r.status_code, 400)
        self.assertIn("验证码不正确", r.get_json()["error"])

        # 正确验证码注册成功并自动登录
        r = self.buyer.post("/api/auth/register", json={**base, "code": code})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        me = self.buyer.get("/api/auth/me").get_json()
        self.assertEqual(me["user"]["email"], email)

        # 同一验证码不能再次注册另一个邮箱
        r = self.buyer.post("/api/auth/register", json={
            "name": "复制者", "email": "other@example.com", "password": "secret1", "code": code,
        })
        self.assertEqual(r.status_code, 400)
        # 已注册邮箱不能再发注册码
        r3 = self.send_code(self.guest, email, "register")
        self.assertEqual(r3.status_code, 400)
        self.assertIn("已注册", r3.get_json()["error"])

        # 所有用户密码均为哈希，不含明文
        rows = self.sql("SELECT username, password_hash FROM users", fetchall=True)
        for row in rows:
            self.assertNotEqual(row["password_hash"], "secret1")
            self.assertNotIn(row["password_hash"], ("123456", "secret1", "buyer123"))
            self.assertNotIn("secret1", row["password_hash"])

        # 找回密码：重置码 → 新密码生效，旧密码失效，重置码一次性
        r = self.send_code(self.guest, email, "reset")
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        reset_code = r.get_json()["devCode"]
        r = self.guest.post("/api/auth/forgot", json={"email": email, "code": "999999" if reset_code != "999999" else "888888", "newPassword": "newpass1"})
        self.assertEqual(r.status_code, 400)
        r = self.guest.post("/api/auth/forgot", json={"email": email, "code": reset_code, "newPassword": "newpass1"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(self.guest.post("/api/auth/login", json={"account": email, "password": "secret1"}).status_code, 401)
        self.assertEqual(self.guest.post("/api/auth/login", json={"account": email, "password": "newpass1"}).status_code, 200)
        # 重置码复用失败
        r = self.guest.post("/api/auth/forgot", json={"email": email, "code": reset_code, "newPassword": "another1"})
        self.assertEqual(r.status_code, 400)

        # 短信验证码登录（模拟）：首次自动创建买家并保持登录
        sms_client = self.app.test_client()
        self.assertEqual(sms_client.post("/api/auth/send-sms-code", json={"phone": "123"}).status_code, 400)
        r = sms_client.post("/api/auth/send-sms-code", json={"phone": "13800138000", "purpose": "login"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        sms_body = r.get_json()
        self.assertTrue(sms_body.get("demo"))
        sms_code = sms_body["devCode"]
        self.assertEqual(sms_client.post("/api/auth/sms-login", json={"phone": "13800138000", "code": "000000" if sms_code != "000000" else "111111"}).status_code, 400)
        r = sms_client.post("/api/auth/sms-login", json={"phone": "13800138000", "code": sms_code})
        self.assertTrue(r.status_code in (200, 201), r.get_data(as_text=True))
        me = sms_client.get("/api/auth/me").get_json()
        self.assertIsNotNone(me["user"])
        self.assertEqual(me["user"]["email"], "13800138000@sms.demo.local")
        page = sms_client.get("/account")
        self.assertEqual(page.status_code, 200)
        self.assertIn("acctApp", page.get_data(as_text=True))

    # ------------------------------------------------------------------ 2. 权限边界
    def test_admin_endpoints_require_admin(self) -> None:
        self.register_buyer()
        checks = [
            ("get", "/api/admin/banners", 401),
            ("get", "/api/admin/reviews", 401),
            ("post", "/api/admin/products/1/feature", 401),
            ("post", "/api/admin/reviews/1/feature", 401),
            ("post", "/api/admin/products/1/toggle", 401),
            ("post", "/api/admin/banners", 401),
        ]
        for method, path, expected in checks:
            r = getattr(self.guest, method)(path, json={} if method == "post" else None)
            self.assertEqual(r.status_code, expected, path)
            r = getattr(self.buyer, method)(path, json={} if method == "post" else None)
            self.assertEqual(r.status_code, 403, path)

    # ------------------------------------------------------------------ 3. 轮播图
    def test_home_carousel_banner_crud(self) -> None:
        html = self.guest.get("/").get_data(as_text=True)
        self.assertEqual(html.count('class="hero-slide'), 1)
        self.assertIn('class="hero-slide active"', html)
        self.assertNotIn("hero-arrow", html)
        self.assertNotIn("hero-dots", html)

        self.admin_login()
        res = self.admin.get("/api/admin/banners").get_json()
        self.assertEqual(len(res["list"]), 1)
        self.assertEqual(res["list"][0]["linkUrl"], "/products")
        self.assertIn("product_1_large.jpg", res["imageOptions"])

        # 非法链接 / 空图片被拒
        r = self.admin.post("/api/admin/banners", json={"title": "x", "image": "images/product_1_large.jpg", "linkUrl": "javascript:alert(1)"})
        self.assertEqual(r.status_code, 400)
        r = self.admin.post("/api/admin/banners", json={"title": "x", "image": "", "linkUrl": "/products"})
        self.assertEqual(r.status_code, 400)

        # 新增第 2 条启用轮播 → 首页出现箭头与 2 个圆点
        r = self.admin.post("/api/admin/banners", json={
            "title": "第二屏标题\n第二行", "subtitle": "副标题", "image": "images/product_1_large.jpg",
            "linkUrl": "/products/1", "enabled": True,
        })
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        b2 = r.get_json()["banner"]
        html = self.guest.get("/").get_data(as_text=True)
        self.assertEqual(html.count('class="hero-slide'), 2)
        self.assertEqual(html.count('<button class="hero-dot'), 2)
        self.assertIn("hero-arrow", html)
        self.assertIn("第二屏标题", html)
        self.assertIn("images/product_1_large.jpg", html)

        # 排序互换后第 2 条成为第一张
        ids = [b["id"] for b in self.admin.get("/api/admin/banners").get_json()["list"]]
        r = self.admin.post("/api/admin/banners/reorder", json={"ids": list(reversed(ids))})
        self.assertEqual(r.status_code, 200)
        html = self.guest.get("/").get_data(as_text=True)
        self.assertLess(html.index("第二屏标题"), html.index("多宠家庭"))

        # 停用第 2 条 → 首页回退单图无箭头
        r = self.admin.put(f"/api/admin/banners/{b2['id']}", json={"enabled": False})
        self.assertEqual(r.status_code, 200)
        html = self.guest.get("/").get_data(as_text=True)
        self.assertEqual(html.count('class="hero-slide'), 1)
        self.assertNotIn("hero-arrow", html)

        # 删除第 2 条 → 仍为单图无报错
        r = self.admin.delete(f"/api/admin/banners/{b2['id']}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.guest.get("/").status_code, 200)

    # ------------------------------------------------------------------ 4. 热门产品
    def test_hot_products_ordering_and_off_shelf_filter(self) -> None:
        self.admin_login()
        res = self.admin.get("/api/admin/hot-products").get_json()
        self.assertEqual(res["max"], 8)
        self.assertEqual(set(p["id"] for p in res["list"]), {1, 16, 17, 24})
        self.assertTrue(any(p["id"] == 3 for p in res["available"]))

        # 商品 3 加入热门并排到第 1
        r = self.admin.post("/api/admin/products/3/feature", json={"featured": True})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        res = self.admin.get("/api/admin/hot-products").get_json()
        self.assertIn(3, [p["id"] for p in res["list"]])
        for _ in range(6):
            r = self.admin.post("/api/admin/products/3/hot-sort", json={"move": "up"})
            self.assertEqual(r.status_code, 200)
        res = self.admin.get("/api/admin/hot-products").get_json()
        self.assertEqual(res["list"][0]["id"], 3)
        html = self.guest.get("/").get_data(as_text=True)
        grid = html[html.index('id="productGrid"'):html.index("</section>", html.index('id="productGrid"'))]
        self.assertLess(grid.index("/products/3"), grid.index("/products/1"))

        # 上移 / 下移接口
        r = self.admin.post("/api/admin/products/3/hot-sort", json={"move": "down"})
        self.assertEqual(r.status_code, 200)
        self.assertNotEqual(r.get_json()["list"][0]["id"], 3)

        # 下架后不混入首页热销
        r = self.admin.post("/api/admin/products/3/toggle")
        self.assertEqual(r.status_code, 200)
        html = self.guest.get("/").get_data(as_text=True)
        self.assertNotIn('href="/products/3"', html)
        # 重新上架并移出热门
        self.admin.post("/api/admin/products/3/toggle")
        r = self.admin.post("/api/admin/products/3/feature", json={"featured": False})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(set(p["id"] for p in self.admin.get("/api/admin/hot-products").get_json()["list"]), {1, 16, 17, 24})

    # ------------------------------------------------------------------ 5. 多图 + 品类
    def test_product_multi_images_and_categories(self) -> None:
        self.admin_login()
        r = self.admin.put("/api/admin/products/2", json={
            "name": "静音款", "price": 79, "originPrice": 99, "stock": 100,
            "onShelf": True, "isFeatured": False, "category": "parts",
            "images": ["images/product_1_silent.jpg", "images/detail-cutaway.png", "images/detail-demo.png"],
        })
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        prod = r.get_json()["product"]
        self.assertEqual([im["url"] for im in prod["images"]], ["images/product_1_silent.jpg", "images/detail-cutaway.png", "images/detail-demo.png"])

        # 详情页 gallery 3 张缩略图，且文件都可访问
        html = self.guest.get("/products/2").get_data(as_text=True)
        self.assertEqual(html.count('class="thumb '), 3)
        for u in ("/static/images/product_1_silent.jpg", "/static/images/detail-cutaway.png", "/static/images/detail-demo.png"):
            self.assertIn(u, html)
            self.assertEqual(self.guest.get(u).status_code, 200)

        # 空图 / 超 12 张被拒
        r = self.admin.put("/api/admin/products/2", json={"name": "静音款", "price": 79, "stock": 100, "images": []})
        self.assertEqual(r.status_code, 400)
        r = self.admin.put("/api/admin/products/2", json={"name": "静音款", "price": 79, "stock": 100, "images": [f"images/p{i}.png" for i in range(13)]})
        self.assertEqual(r.status_code, 400)

        # 新增品类 → 商品改品类 → 前台筛选可见 → 非空品类不能删
        r = self.admin.post("/api/admin/categories", json={"slug": "cat-dog-treats", "name": "宠物零食", "nameEn": "Dog Treats"})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        self.assertEqual(self.admin.post("/api/admin/categories", json={"slug": "cat-dog-treats", "name": "重复"}).status_code, 409)
        r = self.admin.put("/api/admin/products/2", json={
            "name": "静音款", "price": 79, "originPrice": 99, "stock": 100,
            "onShelf": True, "isFeatured": False, "category": "cat-dog-treats",
        })
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        r = self.admin.post("/api/admin/product-2-fake", json={})
        self.assertEqual(r.status_code, 404)
        page = self.guest.get("/products?cat=cat-dog-treats")
        self.assertEqual(page.status_code, 200)
        page_html = page.get_data(as_text=True)
        self.assertIn("静音款", page_html)
        self.assertIn("宠物零食", self.guest.get("/products").get_data(as_text=True))
        r = self.admin.delete("/api/admin/categories/cat-dog-treats")
        self.assertEqual(r.status_code, 400)
        self.assertIn("该品类下还有 1 件商品", r.get_json()["error"])
        # 改回原品类后可删除
        self.admin.put("/api/admin/products/2", json={
            "name": "静音款", "price": 79, "originPrice": 99, "stock": 100,
            "onShelf": True, "isFeatured": False, "category": "parts",
        })
        r = self.admin.delete("/api/admin/categories/cat-dog-treats")
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))

    # ------------------------------------------------------------------ 6. 评论
    def test_reviews_submit_hide_feature_delete(self) -> None:
        # 未登录不能发评论
        r = self.guest.post("/api/products/1/reviews", json={"rating": 5, "text": "好"})
        self.assertEqual(r.status_code, 401)
        self.register_buyer(name="评论买家")
        self.assertEqual(self.buyer.post("/api/products/1/reviews", json={"rating": 6, "text": "好"}).status_code, 400)
        self.assertEqual(self.buyer.post("/api/products/1/reviews", json={"rating": 4, "text": "   "}).status_code, 400)
        self.assertEqual(self.buyer.post("/api/products/9999/reviews", json={"rating": 4, "text": "好"}).status_code, 404)

        payload_text = "<script>alert(1)</script>好评测试"
        r = self.buyer.post("/api/products/1/reviews", json={"rating": 4, "text": payload_text})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        rv = r.get_json()["review"]
        rid = rv["id"]
        self.assertEqual(rv["author"], "评论买家")

        detail = self.guest.get("/products/1").get_data(as_text=True)
        self.assertNotIn(payload_text, detail)  # 原始 <script> 不得出现
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;好评测试", detail)

        # 后台按关键词搜到 → 隐藏 → 详情消失
        self.admin_login()
        res = self.admin.get("/api/admin/reviews?keyword=好评测试").get_json()
        self.assertEqual(len(res["list"]), 1)
        self.assertEqual(res["list"][0]["id"], rid)
        r = self.admin.post(f"/api/admin/reviews/{rid}/status", json={"status": "hidden"})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("好评测试", self.guest.get("/products/1").get_data(as_text=True))

        # 恢复显示 + 设为精选 → 详情最前 + 首页热门评论出现
        self.admin.post(f"/api/admin/reviews/{rid}/status", json={"status": "visible"})
        r = self.admin.post(f"/api/admin/reviews/{rid}/feature", json={"isFeatured": True})
        self.assertEqual(r.status_code, 200)
        detail = self.guest.get("/products/1").get_data(as_text=True)
        self.assertIn("好评测试", detail)
        self.assertLess(detail.index("好评测试"), detail.index("三只猫一直不知道"))
        home = self.guest.get("/").get_data(as_text=True)
        self.assertIn("好评测试", home)
        self.assertIn('id="homeReviews"', home)

        # 后台删除 → 前台消失
        r = self.admin.delete(f"/api/admin/reviews/{rid}")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("好评测试", self.guest.get("/").get_data(as_text=True))
        self.assertNotIn("好评测试", self.guest.get("/products/1").get_data(as_text=True))

    # ------------------------------------------------------------------ 7. 微信模拟支付
    def test_wechat_pay_flow_stock_sales_idempotent(self) -> None:
        self.register_buyer(email="paybuyer@example.com", name="支付买家")
        res = self.place_order(self.buyer, [(1, "深青绿 · 3L", 2)], payment_method="wechat", coupon="PURR10", email="paybuyer@example.com")
        order_no = res["orderNo"]
        self.assertTrue(order_no.startswith("PF"))
        self.assertTrue(res["cashierUrl"].startswith("/cashier?order_no="))
        self.assertEqual(res["payStatus"], "unpaid")
        self.assertAlmostEqual(float(res["total"]), 160.20, places=2)

        # 下单预扣库存，但不加销量、不核销优惠码
        o = self.sql("SELECT * FROM orders WHERE order_no = ?", (order_no,), fetchone=True)
        self.assertEqual(o["pay_status"], "unpaid")
        self.assertEqual(o["pay_channel"], "wechat")
        self.assertEqual(self.sql("SELECT stock FROM products WHERE id = 1", fetchone=True)["stock"], 118)
        self.assertEqual(self.sql("SELECT stock FROM product_variants WHERE product_id = 1 AND label = ?", ("深青绿 · 3L",), fetchone=True)["stock"], 118)
        self.assertEqual(self.sql("SELECT sales FROM products WHERE id = 1", fetchone=True)["sales"], 3200)
        self.assertEqual(self.sql("SELECT used_count FROM coupons WHERE code = 'PURR10'", fetchone=True)["used_count"], 0)

        # 账户页可见待付款 + 去支付 + 取消订单按钮
        acct = self.buyer.get("/account").get_data(as_text=True)
        self.assertIn("待付款", acct)
        self.assertIn("去支付", acct)
        self.assertIn(f'data-order-cancel="{order_no}"', acct)
        self.assertIn("-$17.80", acct)

        # 后台未付款 tab 有 1 单，待发货 tab 不含，且发货被拒
        self.admin_login()
        adm = self.admin.get("/api/admin/orders?status=unpaid").get_json()
        self.assertEqual(adm["counts"]["unpaid"], 1)
        self.assertTrue(any(x["id"] == order_no for x in adm["list"]))
        pending = self.admin.get("/api/admin/orders?status=0").get_json()
        self.assertFalse(any(x["id"] == order_no for x in pending["list"]))
        r = self.admin.post(f"/api/admin/orders/{order_no}/ship", json={"trackingNo": "PF202612290001", "carrier": "DHL"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("尚未付款", r.get_json()["error"])
        detail = self.admin.get(f"/api/admin/orders/{order_no}").get_json()["order"]
        self.assertTrue(detail["unpaid"])

        # 收银台页面可打开
        cash = self.buyer.get(f"/cashier?order_no={order_no}")
        self.assertEqual(cash.status_code, 200)
        self.assertIn("模拟收银台", cash.get_data(as_text=True))

        # 越权 prepay：其他登录用户 403，游客 403
        other = self.app.test_client()
        self.register_buyer(email="otherpay@example.com", name="别人", client=other)
        self.assertEqual(other.post("/api/pay/prepay", json={"orderNo": order_no, "channel": "wechat"}).status_code, 403)
        self.assertEqual(self.guest.post("/api/pay/prepay", json={"orderNo": order_no, "channel": "wechat"}).status_code, 403)
        self.assertEqual(self.buyer.post("/api/pay/prepay", json={"orderNo": order_no, "channel": "paypal"}).status_code, 200)
        self.assertEqual(self.buyer.post("/api/pay/prepay", json={"orderNo": order_no, "channel": "stripe"}).status_code, 400)

        # 预支付
        r = self.buyer.post("/api/pay/prepay", json={"orderNo": order_no, "channel": "wechat"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        pre = r.get_json()
        self.assertTrue(pre["prepayId"].startswith("PREPAY_"))
        self.assertEqual(pre["channelName"], "微信支付")
        self.assertTrue(pre["qrContent"].startswith("purrfeeder://pay?"))
        self.assertAlmostEqual(float(pre["amount"]), 160.20, places=2)

        # 错误签名 → 400，数据库不变
        bad = {
            "prepay_id": pre["prepayId"], "order_no": order_no, "amount": pre["amount"],
            "channel": "wechat", "timestamp": pre["timestamp"], "sign": "0" * 64, "trade_no": pre["tradeNo"],
        }
        r = self.guest.post("/api/pay/notify", json=bad)
        self.assertEqual(r.status_code, 400)
        self.assertIn("签名验证失败", r.get_json()["error"])
        self.assertEqual(self.sql("SELECT pay_status FROM orders WHERE order_no = ?", (order_no,), fetchone=True)["pay_status"], "unpaid")
        self.assertEqual(self.sql("SELECT sales FROM products WHERE id = 1", fetchone=True)["sales"], 3200)

        # 篡改金额（签名针对篡改后金额）→ 400，数据库不变
        tampered_ts = str(int(time.time()))
        tampered_amount = 1.00
        tampered = {
            "prepay_id": pre["prepayId"], "order_no": order_no, "amount": tampered_amount,
            "channel": "wechat", "timestamp": tampered_ts,
            "sign": _hmac_sign(pre["prepayId"], order_no, tampered_amount, "wechat", tampered_ts, secret=self.app.config["PAY_NOTIFY_SECRET"]),
            "trade_no": pre["tradeNo"],
        }
        r = self.guest.post("/api/pay/notify", json=tampered)
        self.assertEqual(r.status_code, 400)
        self.assertIn("金额与订单应付金额不一致", r.get_json()["error"])
        self.assertEqual(self.sql("SELECT pay_status FROM orders WHERE order_no = ?", (order_no,), fetchone=True)["pay_status"], "unpaid")

        # 正确回调 → 已支付，销量 +2，库存不再扣，优惠码核销 +1
        good = {
            "prepay_id": pre["prepayId"], "order_no": order_no, "amount": pre["amount"],
            "channel": "wechat", "timestamp": pre["timestamp"], "sign": pre["sign"], "trade_no": pre["tradeNo"],
        }
        r = self.guest.post("/api/pay/notify", json=good)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        body = r.get_json()
        self.assertTrue(body["ok"])
        self.assertTrue(body["firstPaid"])
        o = self.sql("SELECT * FROM orders WHERE order_no = ?", (order_no,), fetchone=True)
        self.assertEqual(o["pay_status"], "paid")
        self.assertEqual(o["status"], "已下单")
        self.assertTrue(o["paid_at"])
        self.assertEqual(self.sql("SELECT stock FROM products WHERE id = 1", fetchone=True)["stock"], 118)
        self.assertEqual(self.sql("SELECT stock FROM product_variants WHERE product_id = 1 AND label = ?", ("深青绿 · 3L",), fetchone=True)["stock"], 118)
        self.assertEqual(self.sql("SELECT sales FROM products WHERE id = 1", fetchone=True)["sales"], 3202)
        self.assertEqual(self.sql("SELECT used_count FROM coupons WHERE code = 'PURR10'", fetchone=True)["used_count"], 1)

        # 重复回调 2 次：均 firstPaid=false，销量与券次数不变
        for _ in range(2):
            r = self.guest.post("/api/pay/notify", json=good)
            self.assertEqual(r.status_code, 200)
            self.assertFalse(r.get_json()["firstPaid"])
        self.assertEqual(self.sql("SELECT sales FROM products WHERE id = 1", fetchone=True)["sales"], 3202)
        self.assertEqual(self.sql("SELECT used_count FROM coupons WHERE code = 'PURR10'", fetchone=True)["used_count"], 1)
        self.assertEqual(self.sql("SELECT stock FROM products WHERE id = 1", fetchone=True)["stock"], 118)

        # 支付状态查询
        st = self.buyer.get(f"/api/pay/status?order_no={order_no}").get_json()
        self.assertEqual(st["payStatus"], "paid")
        self.assertEqual(st["status"], "已下单")
        self.assertEqual(self.guest.get(f"/api/pay/status?order_no={order_no}").status_code, 403)

        # 后台待发货出现该订单且可发货；账户页显示优惠行
        pending = self.admin.get("/api/admin/orders?status=0").get_json()
        self.assertTrue(any(x["id"] == order_no for x in pending["list"]))
        self.assertEqual(pending["counts"]["unpaid"], 0)
        r = self.admin.post(f"/api/admin/orders/{order_no}/ship", json={"trackingNo": "PF202612290001", "carrier": "DHL"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        acct = self.buyer.get("/account").get_data(as_text=True)
        self.assertIn("PURR10", acct)
        self.assertIn("-$17.80", acct)
        self.assertIn("$160.20", acct)
        # 已支付订单不可取消
        r = self.buyer.post(f"/api/orders/{order_no}/cancel", json={})
        self.assertEqual(r.status_code, 400)
        self.assertIn("已支付订单", r.get_json()["error"])

    # ------------------------------------------------------------------ 8. 支付宝 + 取消回补
    def test_alipay_cancel_restores_stock_once(self) -> None:
        self.register_buyer(email="cancel@example.com", name="取消买家")
        res = self.place_order(self.buyer, [(1, "深青绿 · 3L", 1)], payment_method="alipay", email="cancel@example.com")
        order_no = res["orderNo"]
        self.assertTrue(res["cashierUrl"].startswith("/cashier?order_no="))
        self.assertEqual(self.sql("SELECT stock FROM products WHERE id = 1", fetchone=True)["stock"], 119)
        self.assertEqual(self.sql("SELECT stock FROM product_variants WHERE product_id = 1 AND label = ?", ("深青绿 · 3L",), fetchone=True)["stock"], 119)
        # 支付宝预支付
        r = self.buyer.post("/api/pay/prepay", json={"orderNo": order_no, "channel": "alipay"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["channelName"], "支付宝支付")

        # 取消订单 → 库存回补
        self.assertEqual(self.buyer.post(f"/api/orders/{order_no}/cancel", json={}).status_code, 200)
        self.assertEqual(self.sql("SELECT pay_status FROM orders WHERE order_no = ?", (order_no,), fetchone=True)["pay_status"], "unpaid")
        self.assertEqual(self.sql("SELECT status FROM orders WHERE order_no = ?", (order_no,), fetchone=True)["status"], "已取消")
        self.assertEqual(self.sql("SELECT stock FROM products WHERE id = 1", fetchone=True)["stock"], 120)
        self.assertEqual(self.sql("SELECT stock FROM product_variants WHERE product_id = 1 AND label = ?", ("深青绿 · 3L",), fetchone=True)["stock"], 120)
        # 再次取消不重复回补
        r = self.buyer.post(f"/api/orders/{order_no}/cancel", json={})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json().get("alreadyCancelled"))
        self.assertEqual(self.sql("SELECT stock FROM products WHERE id = 1", fetchone=True)["stock"], 120)
        self.assertEqual(self.sql("SELECT stock FROM product_variants WHERE product_id = 1 AND label = ?", ("深青绿 · 3L",), fetchone=True)["stock"], 120)
        # 已取消订单不能再 prepay
        r = self.buyer.post("/api/pay/prepay", json={"orderNo": order_no, "channel": "alipay"})
        self.assertEqual(r.status_code, 400)
        # 账户页显示已取消
        self.assertIn("已取消", self.buyer.get("/account").get_data(as_text=True))
        # 越权取消他人订单
        other = self.app.test_client()
        self.register_buyer(email="other2@example.com", name="别人2", client=other)
        res2 = self.place_order(other, [(1, "深青绿 · 3L", 1)], payment_method="wechat", email="other2@example.com")
        self.assertEqual(self.buyer.post(f"/api/orders/{res2['orderNo']}/cancel", json={}).status_code, 403)
        other.post(f"/api/orders/{res2['orderNo']}/cancel", json={})

        # 游客也可以走收银台并取消回补
        g2 = self.app.test_client()
        g2.post("/api/cart/items", json={"product_id": 1, "variant": "深青绿 · 3L", "qty": 1})
        r = g2.post("/api/orders", json={
            "fName": "游客", "fPhone": "+1 555 010 0000", "fEmail": "guest@example.com",
            "fCountry": "美国", "fState": "CA", "fCity": "San Jose", "fZip": "95112",
            "fAddr": "1 Guest Rd", "payment_method": "wechat",
        })
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        gno = r.get_json()["orderNo"]
        self.assertEqual(self.guest.post("/api/pay/prepay", json={"orderNo": gno, "channel": "wechat"}).status_code, 403)
        self.assertEqual(g2.post("/api/pay/prepay", json={"orderNo": gno, "channel": "wechat"}).status_code, 200)
        self.assertEqual(g2.post(f"/api/orders/{gno}/cancel", json={}).status_code, 200)
        self.assertEqual(self.sql("SELECT stock FROM products WHERE id = 1", fetchone=True)["stock"], 120)

    # ------------------------------------------------------------------ 9. 重置业务数据
    def test_demo_reset_restores_step2_defaults(self) -> None:
        self.admin_login()
        self.admin.post("/api/admin/banners", json={"title": "临时轮播", "image": "images/product_1_large.jpg", "linkUrl": "/products/1", "enabled": True})
        self.admin.post("/api/admin/categories", json={"slug": "temp-cat", "name": "临时品类"})
        self.register_buyer()
        self.buyer.post("/api/products/1/reviews", json={"rating": 1, "text": "临时评论"})
        self.place_order(self.buyer, [(1, "深青绿 · 3L", 1)], payment_method="wechat", coupon="PURR10", email="buyer@example.com")
        r = self.admin.post("/api/admin/demo/reset", json={})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(self.sql("SELECT COUNT(*) AS n FROM banners", fetchone=True)["n"], 1)
        self.assertEqual(self.sql("SELECT COUNT(*) AS n FROM categories", fetchone=True)["n"], 3)
        self.assertEqual(self.sql("SELECT COUNT(*) AS n FROM reviews", fetchone=True)["n"], 59)
        self.assertEqual(self.sql("SELECT COUNT(*) AS n FROM reviews WHERE status = 'hidden'", fetchone=True)["n"], 0)
        self.assertEqual(self.sql("SELECT COUNT(*) AS n FROM verification_codes", fetchone=True)["n"], 0)
        self.assertEqual(self.sql("SELECT COUNT(*) AS n FROM product_images", fetchone=True)["n"], 87)
        self.assertEqual(self.sql("SELECT COUNT(*) AS n FROM orders", fetchone=True)["n"], 0)
        self.assertEqual(self.sql("SELECT stock FROM products WHERE id = 1", fetchone=True)["stock"], 120)
        self.assertEqual(self.sql("SELECT sales FROM products WHERE id = 1", fetchone=True)["sales"], 3200)
        self.assertEqual(self.sql("SELECT used_count FROM coupons WHERE code = 'PURR10'", fetchone=True)["used_count"], 0)
        # 重置后前台首页仍是单图 / 热门 4 个
        html = self.guest.get("/").get_data(as_text=True)
        self.assertEqual(html.count('class="hero-slide'), 1)
        self.assertNotIn("临时评论", html)

    # ------------------------------------------------------------------ 10. 隐私文案
    def test_policy_privacy_wording_updated(self) -> None:
        html = self.guest.get("/policy").get_data(as_text=True)
        self.assertIn("服务端数据库", html)
        self.assertIn("哈希", html)
        self.assertNotIn("保存在本机浏览器", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)