"""通知邮件回归：订单确认 / 发货通知 / 售后审核结果 / 订阅群发。

重点覆盖：
- 四类邮件均沿用验证码邮件的品牌外壳（深绿卡片 + 荧光绿徽标 + logo CID 内嵌）；
- 演示模式（PG_MAIL_FORCE_DEMO=1，未配置 SMTP）不真实发信、写 email_logs、接口返回 demo=True；
- 真实 SMTP 路径（mock get_smtp_config + _deliver）每类都只发一封且收件人正确、HTML 为品牌模板；
- 发信失败不阻断支付 / 发货 / 审核主流程；
- 重复回调、修改单号、退订邮箱不会重复或误发邮件。
"""
from __future__ import annotations

import unittest
from unittest import mock

from purrfeeder import create_app
from purrfeeder import mail
from purrfeeder.db import get_db
from tests.pg_support import reset_database, test_database_url

ADDR = {
    "fName": "邮件测试买家", "fPhone": "+1 555 010 2233", "fEmail": "mailbuyer@example.com",
    "fCountry": "美国", "fState": "CA", "fCity": "San Jose", "fZip": "95112",
    "fAddr": "123 Cat Street",
}
SMTP_CFG = {"host": "smtp.fake.local", "port": 465, "user": "bot@fake.local", "password": "x", "from": "bot@fake.local"}


class MailNotificationTestCase(unittest.TestCase):
    def setUp(self) -> None:
        db_url = test_database_url()
        reset_database(db_url)
        self.app = create_app({"TESTING": True, "DATABASE_URL": db_url, "SECRET_KEY": "mail-test-secret"})
        self.admin = self.app.test_client()
        self.buyer = self.app.test_client()

    # ------------------------------------------------------------------ helpers
    def admin_login(self):
        r = self.admin.post("/api/admin/login", json={"account": "admin", "password": "123456"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))

    def register_buyer(self, email="mailbuyer@example.com"):
        c = self.buyer.post("/api/auth/send-code", json={"email": email, "purpose": "register"})
        code = c.get_json()["devCode"]
        r = self.buyer.post("/api/auth/register", json={"name": "邮件买家", "email": email, "password": "buyer123", "code": code})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))

    def place_order(self, client=None, items=None, email="mailbuyer@example.com"):
        client = client or self.buyer
        for pid, variant, qty in (items or [(16, "", 1)]):
            r = client.post("/api/cart/items", json={"product_id": pid, "variant": variant, "qty": qty})
            self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        r = client.post("/api/orders", json={**ADDR, "fEmail": email, "payment_method": "paypal"})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        return r.get_json()["orderNo"]

    def pay_order(self, order_no, client=None):
        client = client or self.buyer
        pre = client.post("/api/pay/prepay", json={"orderNo": order_no, "channel": "paypal"}).get_json()
        r = client.post("/api/pay/notify", json={
            "prepay_id": pre["prepayId"], "order_no": pre["orderNo"], "amount": pre["amount"],
            "channel": pre["channel"], "timestamp": pre["timestamp"], "sign": pre["sign"],
            "trade_no": pre["tradeNo"],
        })
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        return r.get_json()

    def mail_logs(self, kind=None, ref_no=None):
        with self.app.app_context():
            rows = get_db().execute("SELECT * FROM email_logs ORDER BY id ASC").fetchall()
            out = [dict(r) for r in rows]
        if kind is not None:
            out = [r for r in out if r["kind"] == kind]
        if ref_no is not None:
            out = [r for r in out if r["ref_no"] == ref_no]
        return out

    # ------------------------------------------------------------------ rendering
    def test_brand_templates_render_same_design_shell(self) -> None:
        order = {
            "order_no": "PF20261230-777", "email": "mailbuyer@example.com", "name": "邮件测试买家",
            "phone": "+1 555 010 2233", "address": "123 Cat Street", "city": "San Jose",
            "state": "CA", "zip": "95112", "country": "美国", "payment_name": "PayPal",
            "paid_at": "2026-12-30 20:00:00", "subtotal": 199.0, "discount": 10.0, "shipping": 0.0,
            "total": 189.0, "coupon_code": "CAT10",
        }
        items = [{"name": "PurrFeeder 双碗智能喂食器", "variant": "深青绿 / 3L", "price": 199.0, "qty": 1}]
        with self.app.app_context():
            captured = []

            def fake_deliver(msg, cfg):
                captured.append(msg)
                return True, ""

            with mock.patch("purrfeeder.mail.get_smtp_config", return_value=SMTP_CFG), \
                    mock.patch("purrfeeder.mail._deliver", side_effect=fake_deliver):
                r1 = mail.send_order_confirmation_email(order, items)
                r2 = mail.send_shipping_email(order, items, "SF7000003151", "顺丰国际")
                r3 = mail.send_return_result_email(
                    "mailbuyer@example.com", order_no=order["order_no"], return_no="RT20261230-AB12",
                    return_type="退货", approved=True, note="审核通过，将在 5–7 个工作日内原路退回 $189.00",
                )
                r4 = mail.send_return_result_email(
                    "mailbuyer@example.com", order_no=order["order_no"], return_no="RT20261230-CD34",
                    return_type="保修", approved=False, note="人为进水不在保修范围内",
                )
                r5 = mail.send_broadcast_email("fan@example.com", "新品上市 · 双碗款开启预售", "第一段介绍。\n\n第二段<b>不能</b>当 HTML 解析。")

        self.assertEqual([r["sent"] for r in (r1, r2, r3, r4, r5)], [True] * 5)
        self.assertEqual([r["demo"] for r in (r1, r2, r3, r4, r5)], [False] * 5)
        self.assertEqual(len(captured), 5)

        brand_tokens = ["#06110F", "#0B1B17", "#C8FF6B", "border-radius:24px", "PurrFeeder"]
        for msg in captured:
            html = msg.get_body(preferencelist=("html",)).get_content()
            text = msg.get_body(preferencelist=("plain",)).get_content()
            self.assertIn("cid:", html)  # logo 走内嵌 CID，不依赖外链图片
            self.assertNotIn("{{LOGO_CID}}", html)
            self.assertNotIn("{{", html)
            for token in brand_tokens:
                self.assertIn(token, html)
            # 真实发信时必须把站点 logo 作为内嵌图片（CID related part）发出去
            self.assertTrue(any(p.get_content_type() == "image/png" and not p.is_multipart() for p in msg.walk()))
            self.assertTrue(text.strip())

        order_html = captured[0].get_body(preferencelist=("html",)).get_content()
        self.assertIn("PF20261230-777", order_html)
        self.assertIn("双碗智能喂食器", order_html)
        self.assertIn("$189.00", order_html)
        self.assertIn("ORDER CONFIRMED", order_html)
        self.assertIn("邮件测试买家", order_html)

        ship_html = captured[1].get_body(preferencelist=("html",)).get_content()
        self.assertIn("SF7000003151", ship_html)
        self.assertIn("顺丰国际", ship_html)
        self.assertIn("SHIPPED", ship_html)

        approve_html = captured[2].get_body(preferencelist=("html",)).get_content()
        self.assertIn("RT20261230-AB12", approve_html)
        self.assertIn("你的售后申请已通过", approve_html)
        self.assertIn("RETURN ADDRESS", approve_html)
        self.assertIn("Harbor Blvd", approve_html)
        self.assertIn("$189.00", approve_html)
        self.assertIn("寄回步骤", approve_html)

        reject_html = captured[3].get_body(preferencelist=("html",)).get_content()
        self.assertIn("你的售后申请未通过", reject_html)
        self.assertIn("人为进水不在保修范围内", reject_html)
        self.assertNotIn("RETURN ADDRESS", reject_html)

        news_html = captured[4].get_body(preferencelist=("html",)).get_content()
        self.assertIn("新品上市 · 双碗款开启预售", news_html)
        self.assertIn("NEWSLETTER", news_html)
        self.assertIn("&lt;b&gt;不能&lt;/b&gt;", news_html)  # 管理员正文按纯文本转义
        self.assertIn("邮件订阅", news_html)

    # ------------------------------------------------------------------ order confirm
    def test_paid_order_sends_confirmation_once_in_demo_mode(self) -> None:
        self.register_buyer()
        order_no = self.place_order()
        # 未支付前不发任何订单确认邮件
        self.assertEqual(self.mail_logs("order_confirm"), [])
        pre = self.buyer.post("/api/pay/prepay", json={"orderNo": order_no, "channel": "paypal"}).get_json()
        notify_payload = {
            "prepay_id": pre["prepayId"], "order_no": pre["orderNo"], "amount": pre["amount"],
            "channel": pre["channel"], "timestamp": pre["timestamp"], "sign": pre["sign"],
            "trade_no": pre["tradeNo"],
        }
        first = self.buyer.post("/api/pay/notify", json=notify_payload)
        paid = first.get_json()
        self.assertTrue(paid["firstPaid"])
        self.assertEqual(paid["email"], {"sent": True, "demo": True, "to": "mailbuyer@example.com", "error": ""})
        logs = self.mail_logs("order_confirm", order_no)
        self.assertEqual(len(logs), 1)
        self.assertEqual((logs[0]["status"], logs[0]["to_email"]), ("demo", "mailbuyer@example.com"))
        self.assertIn("订单确认", logs[0]["subject"])

        # 重复投递同一支付回调（幂等）：firstPaid=False，不会再发确认邮件，也不新增日志
        again = self.buyer.post("/api/pay/notify", json=notify_payload)
        self.assertEqual(again.status_code, 200)
        self.assertFalse(again.get_json()["firstPaid"])
        self.assertNotIn("email", again.get_json())
        self.assertEqual(len(self.mail_logs("order_confirm", order_no)), 1)
        # 已支付订单不能重新预支付
        self.assertEqual(self.buyer.post("/api/pay/prepay", json={"orderNo": order_no, "channel": "paypal"}).status_code, 400)

    def test_order_confirmation_real_smtp_and_failure_does_not_block_payment(self) -> None:
        self.register_buyer()
        order_no = self.place_order()
        sent_messages = []

        def fake_deliver(msg, cfg):
            sent_messages.append(msg)
            return True, ""

        with mock.patch("purrfeeder.mail.get_smtp_config", return_value=SMTP_CFG), \
                mock.patch("purrfeeder.mail._deliver", side_effect=fake_deliver):
            paid = self.pay_order(order_no)
        self.assertEqual(paid["email"], {"sent": True, "demo": False, "to": "mailbuyer@example.com", "error": ""})
        self.assertEqual(len(sent_messages), 1)
        self.assertEqual(sent_messages[0]["To"], "mailbuyer@example.com")
        self.assertIn(order_no, sent_messages[0]["Subject"])
        self.assertEqual(self.mail_logs("order_confirm", order_no)[0]["status"], "sent")

        # SMTP 故障：支付仍成功、邮件结果如实回报 failed
        order_no2 = self.place_order()
        with mock.patch("purrfeeder.mail.get_smtp_config", return_value=SMTP_CFG), \
                mock.patch("purrfeeder.mail._deliver", return_value=(False, "SMTPConnectError: down")):
            paid2 = self.pay_order(order_no2)
        self.assertTrue(paid2["firstPaid"])
        self.assertEqual(paid2["status"], "paid")
        self.assertFalse(paid2["email"]["sent"])
        self.assertFalse(paid2["email"]["demo"])
        self.assertIn("SMTPConnectError", paid2["email"]["error"])
        failed = self.mail_logs("order_confirm", order_no2)
        self.assertEqual((failed[0]["status"], failed[0]["error"]), ("failed", "SMTPConnectError: down"))
        # 订单本身仍是已支付已下单
        with self.app.app_context():
            row = get_db().execute("SELECT pay_status, status FROM orders WHERE order_no = ?", (order_no2,)).fetchone()
        self.assertEqual((row["pay_status"], row["status"]), ("paid", "已下单"))

    # ------------------------------------------------------------------ shipping
    def test_ship_sends_shipping_notice_once_and_update_tracking_does_not_resend(self) -> None:
        self.register_buyer()
        order_no = self.place_order()
        self.pay_order(order_no)
        self.admin_login()
        # 非法物流公司被拦截时不应发邮件
        bad = self.admin.post(f"/api/admin/orders/{order_no}/ship", json={"trackingNo": "SF7000003151", "carrier": "UPS"})
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(self.mail_logs("shipping"), [])

        first = self.admin.post(f"/api/admin/orders/{order_no}/ship", json={"trackingNo": "SF7000003151", "carrier": "顺丰国际"})
        self.assertEqual(first.status_code, 200, first.get_data(as_text=True))
        self.assertEqual(first.get_json()["email"], {"sent": True, "demo": True, "to": "mailbuyer@example.com", "error": ""})
        logs = self.mail_logs("shipping", order_no)
        self.assertEqual(len(logs), 1)
        self.assertIn("发货通知", logs[0]["subject"])

        # 修改单号（状态 1→1）不重复发信
        upd = self.admin.post(f"/api/admin/orders/{order_no}/ship", json={"trackingNo": "SF7000003152", "carrier": "顺丰国际"})
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.get_json()["message"], "物流单号已更新")
        self.assertNotIn("email", upd.get_json())
        self.assertEqual(len(self.mail_logs("shipping", order_no)), 1)

    def test_shipping_email_real_smtp_contains_tracking_and_carrier(self) -> None:
        self.register_buyer()
        order_no = self.place_order()
        self.pay_order(order_no)
        self.admin_login()
        captured = []

        def fake_deliver(msg, cfg):
            captured.append(msg)
            return True, ""

        with mock.patch("purrfeeder.mail.get_smtp_config", return_value=SMTP_CFG), \
                mock.patch("purrfeeder.mail._deliver", side_effect=fake_deliver):
            r = self.admin.post(f"/api/admin/orders/{order_no}/ship", json={"trackingNo": "1Z999AA11000003288", "carrier": "UPS"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertTrue(r.get_json()["email"]["sent"])
        self.assertFalse(r.get_json()["email"]["demo"])
        self.assertEqual(len(captured), 1)
        html = captured[0].get_body(preferencelist=("html",)).get_content()
        self.assertIn("1Z999AA11000003288", html)
        self.assertIn("UPS", html)
        self.assertIn(order_no, captured[0]["Subject"])

    # ------------------------------------------------------------------ return review
    def test_return_review_approve_and_reject_send_result_emails(self) -> None:
        self.register_buyer()
        order_no = self.place_order()
        self.pay_order(order_no)
        ret = self.buyer.post("/api/returns", json={"order_no": order_no, "type": "退货", "reason": "尺寸不太合适想退"})
        self.assertEqual(ret.status_code, 201, ret.get_data(as_text=True))
        return_no = ret.get_json()["return"]["return_no"]
        self.admin_login()

        # 驳回必须填写原因；校验失败不发信
        bad = self.admin.post(f"/api/admin/returns/{return_no}/review", json={"approved": False, "note": ""})
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(self.mail_logs("return_result"), [])

        approved = self.admin.post(f"/api/admin/returns/{return_no}/review", json={"approved": True, "note": ""})
        self.assertEqual(approved.status_code, 200, approved.get_data(as_text=True))
        body = approved.get_json()
        self.assertEqual(body["message"], "已通过售后申请")
        self.assertEqual(body["email"], {"sent": True, "demo": True, "to": "mailbuyer@example.com", "error": ""})
        logs = self.mail_logs("return_result", return_no)
        self.assertEqual(len(logs), 1)
        self.assertIn("已通过", logs[0]["subject"])
        # 重复审核不再发信
        dup = self.admin.post(f"/api/admin/returns/{return_no}/review", json={"approved": True, "note": ""})
        self.assertEqual(dup.status_code, 409)
        self.assertEqual(len(self.mail_logs("return_result", return_no)), 1)

        # 第二笔订单走驳回，真实 SMTP 路径验证邮件正文
        order_no2 = self.place_order()
        self.pay_order(order_no2)
        ret2 = self.buyer.post("/api/returns", json={"order_no": order_no2, "type": "保修", "reason": "使用中出现异响需要检修"})
        return_no2 = ret2.get_json()["return"]["return_no"]
        captured = []

        def fake_deliver(msg, cfg):
            captured.append(msg)
            return True, ""

        with mock.patch("purrfeeder.mail.get_smtp_config", return_value=SMTP_CFG), \
                mock.patch("purrfeeder.mail._deliver", side_effect=fake_deliver):
            rejected = self.admin.post(f"/api/admin/returns/{return_no2}/review", json={"approved": False, "note": "属于人为损坏，不在保修范围内"})
        self.assertEqual(rejected.status_code, 200, rejected.get_data(as_text=True))
        rj = rejected.get_json()
        self.assertEqual(rj["message"], "已驳回售后申请")
        self.assertTrue(rj["email"]["sent"])
        self.assertFalse(rj["email"]["demo"])
        self.assertEqual(len(captured), 1)
        html = captured[0].get_body(preferencelist=("html",)).get_content()
        self.assertIn("你的售后申请未通过", html)
        self.assertIn("属于人为损坏，不在保修范围内", html)
        self.assertNotIn("RETURN ADDRESS", html)
        self.assertIn(return_no2, captured[0]["Subject"])

    # ------------------------------------------------------------------ broadcast
    def test_broadcast_requires_admin_and_validates_input(self) -> None:
        anon = self.app.test_client()
        self.assertEqual(anon.post("/api/admin/subscribers/broadcast", json={"subject": "你好啊", "body": "正文内容"}).status_code, 401)
        self.register_buyer()
        self.assertEqual(self.buyer.post("/api/admin/subscribers/broadcast", json={"subject": "你好啊", "body": "正文内容"}).status_code, 403)
        self.admin_login()
        # 没有有效订阅邮箱
        r = self.admin.post("/api/admin/subscribers/broadcast", json={"subject": "新品通知", "body": "这是一段正文"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("没有有效", r.get_json()["error"])
        # 参数校验
        self.admin.post("/api/admin/subscribers", json={"email": "fan@example.com"})
        self.assertEqual(self.admin.post("/api/admin/subscribers/broadcast", json={"subject": "", "body": "这是一段正文"}).status_code, 400)
        self.assertEqual(self.admin.post("/api/admin/subscribers/broadcast", json={"subject": "新品通知", "body": "短"}).status_code, 400)
        self.assertEqual(self.admin.post("/api/admin/subscribers/broadcast", json={"subject": "新" * 81, "body": "这是一段正文"}).status_code, 400)
        self.assertEqual(self.mail_logs("broadcast"), [])

    def test_broadcast_sends_one_mail_per_active_subscriber_in_demo_and_real_mode(self) -> None:
        self.admin_login()
        for em in ("fan1@example.com", "fan2@example.com", "gone@example.com"):
            r = self.admin.post("/api/admin/subscribers", json={"email": em})
            self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        # gone 退订后不应收到
        self.assertEqual(self.admin.delete("/api/admin/subscribers/gone@example.com").status_code, 200)

        demo = self.admin.post("/api/admin/subscribers/broadcast", json={
            "subject": "补货通知 · 双碗款到货", "body": "两款配色已补货。\n\n本周下单赠送备用碗。",
        })
        self.assertEqual(demo.status_code, 200, demo.get_data(as_text=True))
        body = demo.get_json()
        self.assertEqual((body["total"], body["sent"], body["failed"]), (2, 2, 0))
        self.assertTrue(body["demo"])
        self.assertIn("演示模式", body["message"])
        self.assertEqual(sorted(r["to_email"] for r in self.mail_logs("broadcast")), ["fan1@example.com", "fan2@example.com"])

        # 真实 SMTP：一对一发送，每封 To 仅本人，互不暴露其他订阅者
        captured = []

        def fake_deliver(msg, cfg):
            captured.append(msg)
            return True, ""

        with mock.patch("purrfeeder.mail.get_smtp_config", return_value=SMTP_CFG), \
                mock.patch("purrfeeder.mail._deliver", side_effect=fake_deliver):
            real = self.admin.post("/api/admin/subscribers/broadcast", json={
                "subject": "补货通知 · 双碗款到货", "body": "两款配色已补货。\n\n本周下单赠送备用碗。",
            })
        self.assertEqual(real.status_code, 200, real.get_data(as_text=True))
        rb = real.get_json()
        self.assertEqual((rb["total"], rb["sent"], rb["failed"], rb["demo"]), (2, 2, 0, False))
        self.assertIn("成功发送 2 封", rb["message"])
        self.assertEqual(sorted(m["To"] for m in captured), ["fan1@example.com", "fan2@example.com"])
        for msg in captured:
            html = msg.get_body(preferencelist=("html",)).get_content()
            self.assertIn("补货通知 · 双碗款到货", html)
            self.assertIn("NEWSLETTER", html)
            self.assertIn("本周下单赠送备用碗", html)
            self.assertNotIn("fan2@example.com" if msg["To"] == "fan1@example.com" else "fan1@example.com", html)
        # 真实发送日志 status=sent，共 4 条（2 条 demo + 2 条 sent）
        logs = self.mail_logs("broadcast")
        self.assertEqual([r["status"] for r in logs], ["demo", "demo", "sent", "sent"])

    def test_broadcast_reports_partial_failures_without_aborting_batch(self) -> None:
        self.admin_login()
        for em in ("ok@example.com", "bad@example.com", "ok2@example.com"):
            self.admin.post("/api/admin/subscribers", json={"email": em})
        calls = []

        def flaky_deliver(msg, cfg):
            calls.append(msg["To"])
            if msg["To"] == "bad@example.com":
                return False, "SMTPServerDisconnected: dropped"
            return True, ""

        with mock.patch("purrfeeder.mail.get_smtp_config", return_value=SMTP_CFG), \
                mock.patch("purrfeeder.mail._deliver", side_effect=flaky_deliver):
            r = self.admin.post("/api/admin/subscribers/broadcast", json={"subject": "系统维护通知", "body": "周六凌晨进行维护。"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        body = r.get_json()
        self.assertEqual((body["total"], body["sent"], body["failed"], body["demo"]), (3, 2, 1, False))
        self.assertEqual(body["failures"], [{"email": "bad@example.com", "error": "SMTPServerDisconnected: dropped"}])
        self.assertEqual(body["message"], "群发完成：成功 2 封，失败 1 封")
        self.assertEqual(len(calls), 3)  # 单个失败不会中断后续收件人


if __name__ == "__main__":
    unittest.main(verbosity=2)
