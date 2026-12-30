"""详细检查补的回归测试：禁用账号旧会话即时失效 + 购物车优惠码提示跟随启用的优惠码。"""
from __future__ import annotations

import re
import unittest

from purrfeeder import create_app
from purrfeeder.db import get_db
from tests.pg_support import reset_database, test_database_url


class AuditSessionAndCouponsTestCase(unittest.TestCase):
    def setUp(self) -> None:
        db_url = test_database_url()
        reset_database(db_url)
        self.app = create_app({
            "TESTING": True,
            "DATABASE_URL": db_url,
            "SECRET_KEY": "audit-secret",
        })
        self.buyer = self.app.test_client()
        self.admin = self.app.test_client()

    def _register_buyer(self, email="auditbuyer@example.com", name="AuditBuyer"):
        r = self.buyer.post("/api/auth/send-code", json={"email": email, "purpose": "register"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        code = r.get_json()["devCode"]
        r = self.buyer.post("/api/auth/register", json={
            "name": name, "email": email, "password": "buyer123", "code": code,
        })
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))

    def _admin_login(self):
        r = self.admin.post("/api/admin/login", json={"account": "admin", "password": "123456"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))

    def test_disabled_buyer_existing_session_is_invalidated(self) -> None:
        self._register_buyer()
        # 会话正常
        self.assertEqual(self.buyer.get("/api/profile").status_code, 200)
        self.assertEqual(self.buyer.get("/api/orders").status_code, 200)

        # 管理员禁用该买家
        self._admin_login()
        r = self.admin.post("/api/admin/users/status", json={
            "email": "auditbuyer@example.com", "status": "disabled",
        })
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))

        # 旧会话立即失效：受保护接口全部回到未登录 401
        for path in ("/api/orders", "/api/returns", "/api/profile"):
            self.assertEqual(self.buyer.get(path).status_code, 401, path)
        r = self.buyer.post("/api/returns", json={"order_no": "X", "type": "退货", "reason": "test reason"})
        self.assertEqual(r.status_code, 401)

        # SSR 页面也不再把被禁用账号当作已登录用户渲染
        resp = self.buyer.get("/account")
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/login?next=/account", resp.headers["Location"])
        self.assertNotIn("AuditBuyer", resp.get_data(as_text=True))

        # 重新启用后，旧会话也不会“复活”，必须重新登录
        r = self.admin.post("/api/admin/users/status", json={
            "email": "auditbuyer@example.com", "status": "active",
        })
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.buyer.get("/api/profile").status_code, 401)
        r = self.buyer.post("/api/auth/login", json={"account": "auditbuyer@example.com", "password": "buyer123"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(self.buyer.get("/api/profile").status_code, 200)

    def test_cart_coupon_hint_follows_active_coupons(self) -> None:
        html = self.buyer.get("/cart").get_data(as_text=True)
        m = re.search(r'id="couponHint"[^>]*>(.*?)</div>', html, re.S)
        self.assertIsNotNone(m)
        self.assertIn("PURR10", m.group(1))
        self.assertIn("WELCOME", m.group(1))
        self.assertIn('"promo_codes":["PURR10","WELCOME"]', html.replace(" ", ""))

        # 后台停用 WELCOME 后：页面与 bootstrap 都不再宣传该优惠码
        with self.app.app_context():
            conn = get_db()
            conn.execute("UPDATE coupons SET active = 0 WHERE code = 'WELCOME'")
            conn.commit()
        html = self.buyer.get("/cart").get_data(as_text=True)
        m = re.search(r'id="couponHint"[^>]*>(.*?)</div>', html, re.S)
        self.assertIsNotNone(m)
        self.assertIn("PURR10", m.group(1))
        self.assertNotIn("WELCOME", m.group(1))
        self.assertIn('"promo_codes":["PURR10"]', html.replace(" ", ""))

        # 英文页面提示同样跟随
        html_en = self.buyer.get("/cart?lang=en").get_data(as_text=True)
        self.assertNotIn("WELCOME", re.search(r'id="couponHint"[^>]*>(.*?)</div>', html_en, re.S).group(1))


if __name__ == "__main__":
    unittest.main(verbosity=2)