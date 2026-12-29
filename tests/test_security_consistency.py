"""全量安全与一致性回归：验证码泄露/枚举/登录限流/支付与售后一致性/i18n key。"""
from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from purrfeeder import create_app
from purrfeeder.db import get_db
from purrfeeder.i18n import T
from tests.pg_support import reset_database, test_database_url

ADDR = {
    "fName": "测试买家", "fPhone": "+1 555 010 2233", "fEmail": "buyer@example.com",
    "fCountry": "美国", "fState": "CA", "fCity": "San Jose", "fZip": "95112",
    "fAddr": "123 Cat Street",
}


class SecurityConsistencyTestCase(unittest.TestCase):
    def setUp(self) -> None:
        db_url = test_database_url()
        reset_database(db_url)
        self.app = create_app({
            "TESTING": True,
            "DATABASE_URL": db_url,
            "SECRET_KEY": "security-secret",
        })
        self.client = self.app.test_client()

    # ------------------------------------------------------------------ helpers
    def _sql(self, query, params=(), one=False):
        with self.app.app_context():
            conn = get_db()
            cur = conn.execute(query, params)
            if one:
                return cur.fetchone()
            conn.commit()
            return cur

    def _register(self, client=None, email="buyer@example.com", name="测试买家", password="buyer123"):
        c = client or self.client
        code_resp = c.post("/api/auth/send-code", json={"email": email, "purpose": "register"})
        self.assertEqual(code_resp.status_code, 200, code_resp.get_data(as_text=True))
        code = code_resp.get_json()["devCode"]
        r = c.post("/api/auth/register", json={
            "name": name, "email": email, "password": password, "code": code,
        })
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        return r.get_json()

    def _place_order(self, client, product_id=1, variant="深青绿 · 3L", payment="paypal", coupon="", email="buyer@example.com"):
        r = client.post("/api/cart/items", json={"product_id": product_id, "variant": variant, "qty": 1})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        if coupon:
            r = client.post("/api/cart/coupon", json={"code": coupon})
            self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        r = client.post("/api/orders", json={**ADDR, "fEmail": email, "payment_method": payment})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        return r.get_json()

    def _prepay_body(self, client, order_no, channel="paypal"):
        pre = client.post("/api/pay/prepay", json={"orderNo": order_no, "channel": channel})
        self.assertEqual(pre.status_code, 200, pre.get_data(as_text=True))
        p = pre.get_json()
        return {
            "prepay_id": p["prepayId"], "order_no": p["orderNo"], "amount": p["amount"],
            "channel": p["channel"], "timestamp": p["timestamp"], "sign": p["sign"],
            "trade_no": p["tradeNo"],
        }

    # ------------------------------------------------------------------ 1. 非回环不返回 devCode
    def test_non_loopback_never_returns_dev_code(self) -> None:
        remote = {"REMOTE_ADDR": "192.168.1.50"}
        r = self.client.post("/api/auth/send-code", json={
            "email": "newfar@example.com", "purpose": "register",
        }, environ_base=remote)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertIsNone(r.get_json().get("devCode"))

        r = self.client.post("/api/auth/send-code", json={
            "email": "admin@purrfeeder.com", "purpose": "reset",
        }, environ_base=remote)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertIsNone(r.get_json().get("devCode"))

        r = self.client.post("/api/auth/send-sms-code", json={
            "phone": "13800138000", "purpose": "login",
        }, environ_base=remote)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertIsNone(r.get_json().get("devCode"))

    def test_admin_sms_target_never_exposes_dev_code_on_loopback(self) -> None:
        phone = "13900001111"
        self._sql(
            "INSERT INTO users(username, name, email, password_hash, is_admin) VALUES (?, ?, ?, ?, 1)",
            (f"u_{phone}", "短信管理员", f"{phone}@sms.demo.local", "x"),
        )
        r = self.client.post("/api/auth/send-sms-code", json={"phone": phone, "purpose": "login"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertIsNone(r.get_json().get("devCode"))

    # ------------------------------------------------------------------ 2. 本机管理员重置码
    def test_loopback_admin_reset_code_only_in_console_and_can_recover(self) -> None:
        r = self.client.post("/api/auth/send-code", json={
            "email": "admin@purrfeeder.com", "purpose": "reset",
        })
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        body = r.get_json()
        self.assertTrue(body.get("codeInConsole"))
        self.assertIsNone(body.get("devCode"))

        # 错码无法改密，管理员原密码仍可登录
        bad = self.client.post("/api/auth/forgot", json={
            "email": "admin@purrfeeder.com", "code": "000000", "newPassword": "hacked123",
        })
        self.assertEqual(bad.status_code, 400)
        fresh = self.app.test_client()
        still = fresh.post("/api/auth/login", json={"account": "admin", "password": "123456"})
        self.assertEqual(still.status_code, 200, still.get_data(as_text=True))

        # 从“服务器命令行窗口”等价的数据库记录拿到真实验证码
        row = self._sql(
            """SELECT code FROM verification_codes
               WHERE target = 'admin@purrfeeder.com' AND channel = 'email' AND purpose = 'reset' AND used = 0
               ORDER BY id DESC LIMIT 1""",
            one=True,
        )
        self.assertTrue(row)
        ok = self.client.post("/api/auth/forgot", json={
            "email": "admin@purrfeeder.com", "code": row["code"], "newPassword": "newadmin123",
        })
        self.assertEqual(ok.status_code, 200, ok.get_data(as_text=True))

        admin = self.app.test_client()
        login = admin.post("/api/auth/login", json={"account": "admin@purrfeeder.com", "password": "newadmin123"})
        self.assertEqual(login.status_code, 200, login.get_data(as_text=True))
        self.assertEqual(admin.get("/api/admin/overview").status_code, 200)

    # ------------------------------------------------------------------ 3. 邮箱枚举防护
    def test_email_enumeration_protection(self) -> None:
        first = self.client.post("/api/auth/send-code", json={
            "email": "nobody@example.com", "purpose": "reset",
        })
        self.assertEqual(first.status_code, 200, first.get_data(as_text=True))
        b = first.get_json()
        self.assertIsNone(b.get("devCode"))
        self.assertFalse(b.get("codeInConsole"))

        second = self.client.post("/api/auth/send-code", json={
            "email": "nobody@example.com", "purpose": "reset",
        })
        self.assertEqual(second.status_code, 429)
        self.assertGreater(second.get_json().get("retryAfter", 0), 0)

        forgot = self.client.post("/api/auth/forgot", json={
            "email": "nobody@example.com", "code": "123456", "newPassword": "whatever123",
        })
        self.assertEqual(forgot.status_code, 400)
        self.assertEqual(forgot.get_json()["error"], "验证码不正确或已失效")

    # ------------------------------------------------------------------ 4. 登录限流
    def test_login_rate_limit_front_and_admin(self) -> None:
        email = "ratelimit1@example.com"
        self._register(self.app.test_client(), email=email, password="buyer123", name="RateUser")
        c = self.app.test_client()
        ip = {"REMOTE_ADDR": "10.0.0.21"}
        for i in range(8):
            r = c.post("/api/auth/login", json={"account": email, "password": "wrongpass"}, environ_base=ip)
            self.assertEqual(r.status_code, 401, f"attempt {i + 1}: {r.get_data(as_text=True)}")
        r = c.post("/api/auth/login", json={"account": email, "password": "wrongpass"}, environ_base=ip)
        self.assertEqual(r.status_code, 429)
        self.assertIn("尝试次数过多", r.get_json()["error"])

        # 成功清零：另一账号错 3 次后成功，再错 1 次仍是 401
        email2 = "ratelimit2@example.com"
        self._register(self.app.test_client(), email=email2, password="buyer123", name="ClearUser")
        c2 = self.app.test_client()
        ip2 = {"REMOTE_ADDR": "10.0.0.22"}
        for _ in range(3):
            r = c2.post("/api/auth/login", json={"account": email2, "password": "wrongpass"}, environ_base=ip2)
            self.assertEqual(r.status_code, 401)
        r = c2.post("/api/auth/login", json={"account": email2, "password": "buyer123"}, environ_base=ip2)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        r = c2.post("/api/auth/login", json={"account": email2, "password": "wrongpass"}, environ_base=ip2)
        self.assertEqual(r.status_code, 401)

        # 后台登录同样限流，且 401 文案不包含默认口令
        ac = self.app.test_client()
        ip3 = {"REMOTE_ADDR": "10.0.0.23"}
        for i in range(8):
            r = ac.post("/api/admin/login", json={"account": "admin", "password": "bad"}, environ_base=ip3)
            self.assertEqual(r.status_code, 401, f"admin attempt {i + 1}")
            self.assertNotIn("123456", r.get_json()["error"])
        r = ac.post("/api/admin/login", json={"account": "admin", "password": "bad"}, environ_base=ip3)
        self.assertEqual(r.status_code, 429)
        self.assertIn("尝试次数过多", r.get_json()["error"])

    # ------------------------------------------------------------------ 5. 支付与售后库存一致性
    def test_payment_whitelist_unpaid_returns_and_coupon_max_uses(self) -> None:
        self._register(self.client, email="buyer@example.com")

        # 不传 / stripe 下单 400（用独立游客购物车，避免污染买家购物车）
        guest = self.app.test_client()
        guest.post("/api/cart/items", json={"product_id": 1, "variant": "深青绿 · 3L", "qty": 1})
        no_pay = guest.post("/api/orders", json=ADDR)
        self.assertEqual(no_pay.status_code, 400)
        stripe = guest.post("/api/orders", json={**ADDR, "payment_method": "stripe"})
        self.assertEqual(stripe.status_code, 400)
        self.assertIn("支付方式", stripe.get_json()["error"])

        # 已注册买家（未加购）做后续订单测试
        buyer = self.app.test_client()
        login = buyer.post("/api/auth/login", json={"account": "buyer@example.com", "password": "buyer123"})
        self.assertEqual(login.status_code, 200, login.get_data(as_text=True))

        # 未付 PayPal 直接售后 → 400
        res = self._place_order(buyer, product_id=1, variant="深青绿 · 3L", payment="paypal")
        order_no = res["orderNo"]
        ret = buyer.post("/api/returns", json={
            "order_no": order_no, "type": "退货", "reason": "测试未付款售后拦截",
        })
        self.assertEqual(ret.status_code, 400)

        # 取消订单回补库存后仍不可售后
        with self.app.app_context():
            conn = get_db()
            stock_before = int(conn.execute("SELECT stock FROM products WHERE id = 1").fetchone()["stock"])
        self.assertEqual(buyer.post(f"/api/orders/{order_no}/cancel", json={}).status_code, 200)
        with self.app.app_context():
            conn = get_db()
            self.assertEqual(int(conn.execute("SELECT stock FROM products WHERE id = 1").fetchone()["stock"]), stock_before + 1)
        ret2 = buyer.post("/api/returns", json={
            "order_no": order_no, "type": "退货", "reason": "测试已取消售后拦截",
        })
        self.assertEqual(ret2.status_code, 400)

        # 使用次数上限 1 的券：两笔未付单，第 2 笔通知应 409 且回滚彻底
        self._sql("UPDATE coupons SET max_uses = 1, used_count = 0, active = 1 WHERE code = 'PURR10'")
        with self.app.app_context():
            conn = get_db()
            sales_before = int(conn.execute("SELECT sales FROM products WHERE id = 1").fetchone()["sales"])
        a = self.app.test_client()
        b = self.app.test_client()
        oa = self._place_order(a, product_id=1, variant="深青绿 · 3L", payment="paypal", coupon="PURR10")["orderNo"]
        ob = self._place_order(b, product_id=1, variant="深青绿 · 3L", payment="paypal", coupon="PURR10")["orderNo"]
        self.assertEqual(self._sql("SELECT used_count FROM coupons WHERE code = 'PURR10'", one=True)["used_count"], 0)

        body_a = self._prepay_body(a, oa, "paypal")
        ra = a.post("/api/pay/notify", json=body_a)
        self.assertEqual(ra.status_code, 200, ra.get_data(as_text=True))
        self.assertTrue(ra.get_json()["firstPaid"])
        self.assertEqual(self._sql("SELECT used_count FROM coupons WHERE code = 'PURR10'", one=True)["used_count"], 1)

        body_b = self._prepay_body(b, ob, "paypal")
        rb = b.post("/api/pay/notify", json=body_b)
        self.assertEqual(rb.status_code, 409, rb.get_data(as_text=True))
        self.assertIn("优惠码", rb.get_json()["error"])
        order_b = self._sql("SELECT pay_status, status FROM orders WHERE order_no = ?", (ob,), one=True)
        self.assertEqual(order_b["pay_status"], "unpaid")
        self.assertEqual(order_b["status"], "待付款")
        self.assertEqual(self._sql("SELECT used_count FROM coupons WHERE code = 'PURR10'", one=True)["used_count"], 1)
        with self.app.app_context():
            conn = get_db()
            sales_after = int(conn.execute("SELECT sales FROM products WHERE id = 1").fetchone()["sales"])
        # 仅 A 单增加 1 销量，B 单回滚不加
        self.assertEqual(sales_after, sales_before + 1)
        self.assertEqual(self._sql("SELECT COUNT(*) AS n FROM events WHERE event = 'purchase'", one=True)["n"], 1)

    # ------------------------------------------------------------------ 6. i18n key 一致
    def test_i18n_dict_keys_equal(self) -> None:
        self.assertEqual(set(T["zh"].keys()), set(T["en"].keys()))

    # ------------------------------------------------------------------ 7. 真实 SMTP 分支
    def test_smtp_configured_success_and_failure(self) -> None:
        with patch("purrfeeder.auth.mail.is_smtp_configured", return_value=True), patch(
            "purrfeeder.auth.mail.send_email_code", return_value=(True, "")
        ) as sender:
            r = self.client.post("/api/auth/send-code", json={
                "email": "smtpuser@example.com", "purpose": "register",
            })
            self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
            body = r.get_json()
            self.assertFalse(body.get("demo"))
            self.assertIsNone(body.get("devCode"))
            self.assertEqual(sender.call_count, 1)

        with patch("purrfeeder.auth.mail.is_smtp_configured", return_value=True), patch(
            "purrfeeder.auth.mail.send_email_code", return_value=(False, "smtp down")
        ):
            r = self.client.post("/api/auth/send-code", json={
                "email": "smtpfail@example.com", "purpose": "register",
            })
            self.assertEqual(r.status_code, 502, r.get_data(as_text=True))
        row = self._sql(
            """SELECT COUNT(*) AS n FROM verification_codes
               WHERE target = 'smtpfail@example.com' AND purpose = 'register' AND used = 0""",
            one=True,
        )
        self.assertEqual(row["n"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)