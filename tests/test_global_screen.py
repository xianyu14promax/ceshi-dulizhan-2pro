# -*- coding: utf-8 -*-
"""全球数据大屏（/admin/screen + /api/admin/screen）回归测试。

覆盖点：
1. 接口鉴权：未登录 401、普通买家 403、管理员 200；
2. 页面路由：/admin/screen 独立全屏页可访问，后台 admin.html 有「全球数据大屏」入口；
3. 聚合口径：演示数据灌入后，summary / countries / continents / statusMix / topProducts /
   recentOrders 与数据库真实订单一致，且分布为全球多国（非单一美国）；
4. 空数据兜底：未灌演示数据时接口不报错、返回全 0 / 空数组；
5. 本地静态依赖：ECharts 脚本、world.json 世界地图、大屏 CSS/JS 均可正常访问。
"""
from __future__ import annotations

import json
import unittest

from purrfeeder import create_app
from purrfeeder.db import get_db
from tests.pg_support import reset_database, test_database_url


class GlobalScreenTestCase(unittest.TestCase):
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
        self.guest = self.app.test_client()

    # ------------------------------------------------------------------ helpers
    def admin_login(self):
        resp = self.admin.post("/api/admin/login", json={"account": "admin", "password": "123456"})
        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True))
        return resp.get_json()

    def register_buyer(self, email="buyer@example.com", password="buyer123"):
        code_resp = self.buyer.post("/api/auth/send-code", json={"email": email, "purpose": "register"})
        self.assertEqual(code_resp.status_code, 200, code_resp.get_data(as_text=True))
        code = code_resp.get_json().get("devCode")
        resp = self.buyer.post("/api/auth/register", json={
            "name": "测试买家", "email": email, "password": password, "code": code,
        })
        self.assertEqual(resp.status_code, 201, resp.get_data(as_text=True))
        return resp.get_json()

    def seed_demo(self) -> dict:
        resp = self.admin.post("/api/admin/demo/seed")
        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True))
        return resp.get_json()

    def screen(self) -> dict:
        resp = self.admin.get("/api/admin/screen")
        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True))
        body = resp.get_json()
        self.assertTrue(body.get("ok"))
        return body

    # ------------------------------------------------------------------ 鉴权与页面
    def test_screen_api_requires_admin(self) -> None:
        self.assertEqual(self.guest.get("/api/admin/screen").status_code, 401)
        self.register_buyer()
        self.assertEqual(self.buyer.get("/api/admin/screen").status_code, 403)
        self.admin_login()
        self.assertEqual(self.admin.get("/api/admin/screen").status_code, 200)

    def test_screen_page_and_admin_entry(self) -> None:
        # 大屏页面始终可访问（未登录由前端引导层接管，不暴露任何数据）
        page = self.guest.get("/admin/screen")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        for token in ("全球运营数据大屏", "scrGate", "admin_screen.css", "admin_screen.js",
                      "vendor/echarts/echarts.min.js"):
            self.assertIn(token, html)
        # 大屏页面服务端不内嵌订单数据
        self.assertNotIn("lucas.almeida@example.com", html)

        # 商家后台（顶栏 + 侧栏）提供大屏入口
        admin_html = self.guest.get("/admin").get_data(as_text=True)
        self.assertIn('href="/admin/screen"', admin_html)
        self.assertGreaterEqual(admin_html.count("/admin/screen"), 2)
        self.assertIn('id="admScreenBtn"', admin_html)

    def test_static_assets_present(self) -> None:
        echarts = self.guest.get("/static/vendor/echarts/echarts.min.js")
        self.assertEqual(echarts.status_code, 200)
        self.assertGreater(len(echarts.data), 100_000)
        world = self.guest.get("/static/vendor/echarts/world.json")
        self.assertEqual(world.status_code, 200)
        geo = json.loads(world.data)
        self.assertIn("features", geo)
        names = {f["properties"]["name"] for f in geo["features"]}
        for cn in ("United States", "Canada", "United Kingdom", "Japan", "Brazil", "Australia"):
            self.assertIn(cn, names)
        self.assertEqual(self.guest.get("/static/js/admin_screen.js").status_code, 200)
        self.assertEqual(self.guest.get("/static/css/admin_screen.css").status_code, 200)

    # ------------------------------------------------------------------ 空数据
    def test_empty_database_returns_zero_shell(self) -> None:
        self.admin_login()
        body = self.screen()
        sm = body["summary"]
        self.assertEqual(sm["orders"], 0)
        self.assertEqual(sm["revenue"], 0.0)
        self.assertEqual(sm["countries"], 0)
        self.assertEqual(sm["continents"], 0)
        self.assertEqual(sm["units"], 0)
        self.assertEqual(body["countries"], [])
        self.assertEqual(body["continents"], [])
        self.assertEqual(body["statusMix"], [])
        self.assertEqual(body["topProducts"], [])
        self.assertEqual(body["recentOrders"], [])

    # ------------------------------------------------------------------ 全球聚合口径
    def test_summary_matches_database(self) -> None:
        self.admin_login()
        seeded = self.seed_demo()
        self.assertEqual(seeded["orders"], 24)

        body = self.screen()
        sm = body["summary"]

        with self.app.app_context():
            conn = get_db()
            rows = conn.execute(
                "SELECT id, order_no, total, status, pay_status, country, city FROM orders"
            ).fetchall()
            items = conn.execute("SELECT order_id, qty FROM order_items").fetchall()
            eff = [r for r in rows
                   if (r["pay_status"] or "paid") == "paid" and (r["status"] or "") not in ("已取消", "已退款")]
            eff_ids = {r["id"] for r in eff}
            exp_orders = len(eff)
            exp_rev = round(sum(float(r["total"] or 0) for r in eff), 2)
            exp_units = sum(int(i["qty"] or 0) for i in items if i["order_id"] in eff_ids)
            exp_countries = {((r["country"] or "").strip() or "未知") for r in eff}
            latest = max(eff, key=lambda r: (str(r["order_no"]), r["id"])) if eff else None
            latest_order_no = latest["order_no"] if latest else None

        self.assertEqual(sm["orders"], exp_orders)
        self.assertEqual(sm["orders"], 24)
        self.assertAlmostEqual(sm["revenue"], exp_rev, places=2)
        self.assertEqual(sm["units"], exp_units)
        self.assertEqual(sm["countries"], len(exp_countries))
        self.assertEqual(sm["aov"], round(exp_rev / exp_orders, 2))
        self.assertGreaterEqual(sm["pendingShip"], 1)
        self.assertGreaterEqual(sm["pendingReturns"], 1)
        self.assertGreater(sm["visitors"], 0)

        # 真实库里 24 单来自 18 个国家、6 个大洲（不再是清一色美国）
        self.assertEqual(sm["countries"], 18)
        self.assertEqual(sm["continents"], 6)
        countries = body["countries"]
        self.assertEqual(len(countries), len(exp_countries))
        self.assertEqual(sum(c["orders"] for c in countries), sm["orders"])
        self.assertAlmostEqual(sum(c["revenue"] for c in countries), sm["revenue"], places=1)
        self.assertEqual(sum(c["units"] for c in countries), sm["units"])
        self.assertGreater(len(countries), 10)
        names = {c["country"] for c in countries}
        for cn in ("美国", "加拿大", "英国", "日本", "德国", "巴西", "澳大利亚", "南非"):
            self.assertIn(cn, names)

        # 排序：销售额倒序；字段完整性
        revs = [c["revenue"] for c in countries]
        self.assertEqual(revs, sorted(revs, reverse=True))
        for c in countries:
            self.assertTrue(c["countryEn"])
            self.assertIn(c["continent"], ("亚洲", "欧洲", "北美洲", "南美洲", "非洲", "大洋洲"))
            self.assertGreaterEqual(c["orders"], 1)
            self.assertEqual(c["aov"], round(c["revenue"] / c["orders"], 2))

        # 大洲：6 个大洲齐全、订单数合计一致、各洲占比合计 ≈ 100
        continents = body["continents"]
        self.assertEqual(len(continents), 6)
        self.assertEqual(sum(k["orders"] for k in continents), sm["orders"])
        self.assertAlmostEqual(sum(k["revenue"] for k in continents), sm["revenue"], places=1)
        self.assertAlmostEqual(sum(k["orderShare"] for k in continents), 100.0, delta=0.5)
        self.assertAlmostEqual(sum(k["revenueShare"] for k in continents), 100.0, delta=0.5)
        self.assertEqual(sum(k["countries"] for k in continents), sm["countries"])

        # 履约状态与最新订单
        status_mix = body["statusMix"]
        self.assertEqual(sum(s["count"] for s in status_mix), sm["orders"])
        self.assertEqual({s["status"] for s in status_mix}, {"已下单", "已发货", "运输中", "已签收"})
        recent = body["recentOrders"]
        self.assertEqual(len(recent), 14)
        self.assertEqual(recent[0]["id"], latest_order_no)
        for o in recent:
            self.assertTrue(o["country"])
            self.assertIn(o["status"], ("已下单", "已发货", "运输中", "已签收"))

        # 热销商品：最多 6 条、金额倒序，单品行金额 = Σ(数量 × 单价)，且只统计有效支付订单
        prods = body["topProducts"]
        self.assertGreaterEqual(len(prods), 1)
        self.assertLessEqual(len(prods), 6)
        self.assertEqual([p["revenue"] for p in prods], sorted([p["revenue"] for p in prods], reverse=True))
        with self.app.app_context():
            conn = get_db()
            placeholders = ",".join("?" for _ in eff_ids) or "NULL"
            exp_prod = conn.execute(
                f"SELECT product_id, SUM(qty * price) AS rev FROM order_items"
                f" WHERE order_id IN ({placeholders}) GROUP BY product_id",
                tuple(eff_ids),
            ).fetchall()
            exp_prod_rev = {r["product_id"]: round(float(r["rev"] or 0), 2) for r in exp_prod}
        for p in prods:
            self.assertAlmostEqual(p["revenue"], exp_prod_rev.get(p["id"], 0.0), places=2)
            self.assertGreater(p["qty"], 0)

        # 城市榜
        self.assertGreaterEqual(len(body["topCities"]), 1)
        self.assertLessEqual(len(body["topCities"]), 8)

        # 生成时间存在
        self.assertTrue(body["generatedAt"])


if __name__ == "__main__":
    unittest.main()