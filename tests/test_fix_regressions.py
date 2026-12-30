"""第三步收尾修复回归：价格两位小数、看板支付口径（转化率 ≤100%、未付款/取消不计）。"""
from __future__ import annotations

import hashlib
import hmac
import json
import unittest

from purrfeeder import create_app
from purrfeeder.db import get_db
from tests.pg_support import reset_database, test_database_url

PAY_SECRET = "purrfeeder_demo_pay_secret_2026"
ADDR = {
    "fName": "测试买家", "fPhone": "+1 555 010 2233", "fEmail": "buyer@example.com",
    "fCountry": "美国", "fState": "CA", "fCity": "San Jose", "fZip": "95112",
    "fAddr": "123 Cat Street",
}


def _sign(prepay: dict, secret: str) -> str:
    raw = (
        f"prepay_id={prepay['prepayId']}&order_no={prepay['orderNo']}"
        f"&amount={float(prepay['amount']):.2f}&channel={prepay['channel']}&timestamp={prepay['timestamp']}"
    )
    return hmac.new(secret.encode("utf-8"), raw.encode("utf-8"), hashlib.sha256).hexdigest()


class FixRegressionsTestCase(unittest.TestCase):
    def setUp(self) -> None:
        db_url = test_database_url()
        reset_database(db_url)
        self.app = create_app({
            "TESTING": True,
            "DATABASE_URL": db_url,
            "SECRET_KEY": "fix-secret",
        })
        self.admin = self.app.test_client()
        self.buyer = self.app.test_client()
        self.assertEqual(self.admin.post(
            "/api/admin/login", json={"account": "admin", "password": "123456"}
        ).status_code, 200)

    def _sql(self, query, params=()):
        with self.app.app_context():
            conn = get_db()
            cur = conn.execute(query, params)
            conn.commit()
            return cur

    def _stats(self) -> dict:
        r = self.admin.get("/api/admin/overview")
        self.assertEqual(r.status_code, 200)
        return r.get_json()["stats"]

    def _track(self, client, event: str, vid: str):
        r = client.post("/api/track", json={"event": event, "params": {"vid": vid}})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))

    def _place(self, client, product_id: int, payment: str, vid: str, variant: str = ""):
        r = client.post("/api/cart/items", json={"product_id": product_id, "variant": variant, "qty": 1})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        r = client.post("/api/orders", json={**ADDR, "payment_method": payment, "vid": vid})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        return r.get_json()

    def _pay_simulated(self, client, order_no: str, channel: str = "wechat"):
        pre = client.post("/api/pay/prepay", json={"orderNo": order_no, "channel": channel})
        self.assertEqual(pre.status_code, 200, pre.get_data(as_text=True))
        p = pre.get_json()
        body = {
            "prepay_id": p["prepayId"], "order_no": p["orderNo"], "amount": p["amount"],
            "channel": p["channel"], "timestamp": p["timestamp"],
            "sign": _sign(p, self.app.config["PAY_NOTIFY_SECRET"]),
            "trade_no": p["tradeNo"],
        }
        r = client.post("/api/pay/notify", json=body)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        return r.get_json()

    # ------------------------------------------------------------------ 1. 价格格式
    def test_prices_render_two_decimals(self) -> None:
        prod2 = next(x for x in self.admin.get("/api/admin/products").get_json()["list"] if x["id"] == 2)
        r = self.admin.put("/api/admin/products/2", json={
            "name": prod2["name"], "price": 123.45, "originPrice": 150.00,
            "stock": prod2["stock"], "category": prod2["cat"],
            "description": prod2["description"], "tag": prod2["tag"], "badge": prod2["badge"],
            "images": [x["url"] for x in prod2["images"]], "onShelf": True,
        })
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        html = self.buyer.get("/products/2").get_data(as_text=True)
        self.assertIn('id="priceNow">$123.45<', html)
        self.assertIn('class="price-origin">$150.00<', html)
        # 配件加购价：同样两位小数
        r = self.admin.put("/api/admin/products/16", json={"name": "不锈钢双碗配件", "price": 12.34, "stock": 100})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        html = self.buyer.get("/products/1").get_data(as_text=True)
        self.assertIn("不锈钢双碗配件 · $12.34", html)
        # 加入购物车后单价、小计、推荐加价购价格全部两位小数
        r = self.buyer.post("/api/cart/items", json={"product_id": 2, "variant": "", "qty": 1})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        cart_html = self.buyer.get("/cart").get_data(as_text=True)
        self.assertIn('class="item-price">$123.45<', cart_html)
        self.assertIn('class="upsell-price">$12.34<', cart_html)
        self.assertNotIn("$123<", cart_html)

    # ------------------------------------------------------------------ 2. 看板支付口径
    def test_unpaid_and_cancelled_do_not_count_and_rate_never_exceeds_100(self) -> None:
        # 访客 A：访问 + 发起结算
        self._track(self.buyer, "page_view", "visitor_a")
        self._track(self.buyer, "begin_checkout", "visitor_a")

        # 1 笔未付款订单：不应增加累计订单与成交金额，也不应算支付转化
        res = self._place(self.buyer, 1, "wechat", "visitor_a", variant="深青绿 · 3L")
        order_no = res["orderNo"]
        s = self._stats()
        self.assertEqual((s["visitors"], s["orderCount"], s["revenue"], s["conversionRate"], s["purchaseOrders"]), (1, 0, 0.0, 0.0, 0))
        self.assertEqual(s["purchaseUsers"], 0)
        self.assertEqual(s["cartAbandonRate"], 100.0)
        self.assertEqual(s["funnel"][-1]["name"], "支付成功")
        self.assertEqual(s["funnel"][-1]["users"], 0)

        # 取消该未付款订单：指标保持合理
        self.assertEqual(self.buyer.post(f"/api/orders/{order_no}/cancel", json={}).status_code, 200)
        s = self._stats()
        self.assertEqual((s["orderCount"], s["revenue"], s["conversionRate"], s["purchaseOrders"]), (0, 0.0, 0.0, 0))
        self.assertEqual(s["cartAbandonRate"], 100.0)

        # 同一访客真正支付 2 笔：paid 访客 1 / 总访客 1 = 100%，订单 2 笔，金额 2×119（商品 2 售价 $119）
        paid_nos = []
        for _ in range(2):
            r = self._place(self.buyer, 2, "wechat", "visitor_a")
            self.assertTrue(self._pay_simulated(self.buyer, r["orderNo"])["firstPaid"])
            paid_nos.append(r["orderNo"])
        s = self._stats()
        self.assertEqual(s["orderCount"], 2)
        self.assertEqual(s["revenue"], 238.0)
        self.assertEqual(s["conversionRate"], 100.0)
        self.assertEqual(s["purchaseUsers"], 1)
        self.assertEqual(s["purchaseOrders"], 2)
        self.assertEqual(s["cartAbandonRate"], 0.0)
        self.assertEqual(s["funnel"][-1]["name"], "支付成功")
        self.assertEqual(s["funnel"][-1]["users"], 1)
        with self.app.app_context():
            conn = get_db()
            n = conn.execute("SELECT COUNT(*) AS n FROM events WHERE event = 'purchase'").fetchone()["n"]
            self.assertEqual(n, 2)  # 每笔首次支付成功写 1 条，重复回调不会多写

        # 访客 B 只访问并发起结算、不支付：总访客 2，支付访客 1 → 转化率 50%、弃购率 50%
        other = self.app.test_client()
        self._track(other, "page_view", "visitor_b")
        self._track(other, "begin_checkout", "visitor_b")
        s = self._stats()
        self.assertEqual(s["visitors"], 2)
        self.assertEqual(s["checkoutUsers"], 2)
        self.assertEqual(s["orderCount"], 2)
        self.assertEqual(s["revenue"], 238.0)
        self.assertEqual(s["conversionRate"], 50.0)
        self.assertEqual(s["cartAbandonRate"], 50.0)
        self.assertLessEqual(s["conversionRate"], 100.0)
        self.assertLessEqual(s["cartAbandonRate"], 100.0)

        # 取消时间线不影响已支付；改一笔为已退款后，有效订单数/金额同步减少
        with self.app.app_context():
            conn = get_db()
            conn.execute("UPDATE orders SET status = '已退款', pay_status = 'refunded' WHERE order_no = ?", (paid_nos[0],))
            conn.commit()
        s = self._stats()
        self.assertEqual(s["orderCount"], 1)
        self.assertEqual(s["revenue"], 119.0)
        self.assertEqual(s["conversionRate"], 50.0)

    # ------------------------------------------------------------------ 3. PayPal 也走收银台，首次成功才写 purchase
    def test_paypal_unpaid_then_cashier_paid_records_once_and_sales(self) -> None:
        self._track(self.buyer, "page_view", "visitor_paypal")
        with self.app.app_context():
            conn = get_db()
            sales_before = int(conn.execute("SELECT sales FROM products WHERE id = 2").fetchone()["sales"])
        res = self._place(self.buyer, 2, "paypal", "visitor_paypal")
        order_no = res["order"]["order_no"]
        self.assertTrue(res["cashierUrl"].startswith("/cashier?order_no="))

        # 未付阶段：不计订单/金额/转化，不写 purchase，不加销量
        s = self._stats()
        self.assertEqual(s["orderCount"], 0)
        self.assertEqual(s["revenue"], 0.0)
        self.assertEqual(s["conversionRate"], 0.0)
        with self.app.app_context():
            conn = get_db()
            self.assertEqual(conn.execute("SELECT COUNT(*) AS n FROM events WHERE event = 'purchase'").fetchone()["n"], 0)
            self.assertEqual(int(conn.execute("SELECT sales FROM products WHERE id = 2").fetchone()["sales"]), sales_before)

        pre_res = self.buyer.post("/api/pay/prepay", json={"orderNo": order_no, "channel": "paypal"})
        self.assertEqual(pre_res.status_code, 200, pre_res.get_data(as_text=True))
        pre = pre_res.get_json()
        body = {
            "prepay_id": pre["prepayId"], "order_no": pre["orderNo"], "amount": pre["amount"],
            "channel": pre["channel"], "timestamp": pre["timestamp"], "sign": pre["sign"],
            "trade_no": pre["tradeNo"],
        }
        first_res = self.buyer.post("/api/pay/notify", json=body)
        self.assertEqual(first_res.status_code, 200, first_res.get_data(as_text=True))
        self.assertTrue(first_res.get_json()["firstPaid"])
        s = self._stats()
        self.assertEqual(s["orderCount"], 1)
        self.assertEqual(s["revenue"], 119.0)
        self.assertEqual(s["conversionRate"], 100.0)
        self.assertEqual(s["purchaseUsers"], 1)
        self.assertEqual(s["funnel"][-1]["name"], "支付成功")
        with self.app.app_context():
            conn = get_db()
            rows = conn.execute("SELECT payload FROM events WHERE event = 'purchase'").fetchall()
            self.assertEqual(len(rows), 1)
            payload = json.loads(rows[0]["payload"])
            self.assertEqual(payload["vid"], "visitor_paypal")
            self.assertEqual(payload["order_no"], order_no)
            self.assertEqual(payload["source"], "pay_notify")
            self.assertEqual(payload["payment_type"], "paypal")
            self.assertEqual(payload["payment_name"], "PayPal")
            self.assertEqual(int(conn.execute("SELECT sales FROM products WHERE id = 2").fetchone()["sales"]), sales_before + 1)

        # 重放两次：销量、purchase 事件、统计都不重复
        for _ in range(2):
            r = self.buyer.post("/api/pay/notify", json=body)
            self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
            self.assertFalse(r.get_json()["firstPaid"])
        s = self._stats()
        self.assertEqual(s["orderCount"], 1)
        with self.app.app_context():
            conn = get_db()
            self.assertEqual(int(conn.execute("SELECT sales FROM products WHERE id = 2").fetchone()["sales"]), sales_before + 1)
            self.assertEqual(conn.execute("SELECT COUNT(*) AS n FROM events WHERE event = 'purchase'").fetchone()["n"], 1)


if __name__ == "__main__":
    unittest.main()