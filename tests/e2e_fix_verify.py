"""第三步收尾修复的真实浏览器验证（独立测试库 purrfeeder_fix_test + 独立端口 5098）。

记录真实数值：
1) 后台把商品 2 价格改为 123.45 → 详情 #priceNow / 购物车单价、小计、应付全部 $123.45；
2) 1 个访客下未付款单 / 取消单不增加累计订单、成交金额与支付转化；同访客支付 2 笔转化率 100%；
   再加 1 个只结算不支付的访客 → 转化率 50%、弃购率 50%；生成演示数据后转化率 2.4%、漏斗不超过 100%；
3) 不污染正式库 purrfeeder；结束删除测试库与测试进程。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg
from psycopg.rows import dict_row
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 5098
BASE = f"http://127.0.0.1:{PORT}"
TEST_DB = "purrfeeder_fix_test"
SHOT_DIR = Path(os.environ.get("PF_SHOT_DIR") or (ROOT.parent / "测试脚本" / "flask_fix_shots"))
ADDR = {
    "fName": "修复验证买家", "fPhone": "+1 555 010 2233", "fEmail": "fixbuyer@example.com",
    "fCountry": "美国", "fState": "CA", "fCity": "San Jose", "fZip": "95112",
    "fAddr": "123 Cat Street",
}


def admin_dsn(dbname: str = "postgres") -> str:
    return f"postgresql://postgres@127.0.0.1:55432/{dbname}"


def wait_health(timeout: float = 25.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(BASE + "/api/health", timeout=2) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.3)
    raise RuntimeError("Flask server did not become healthy")


def main() -> int:
    tmp = tempfile.TemporaryDirectory()
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from tests.pg_support import reset_database

    # 独立测试库：存在则删掉重建
    with psycopg.connect(admin_dsn("postgres"), autocommit=True) as c:
        c.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        c.execute(f"CREATE DATABASE {TEST_DB}")
    db_url = admin_dsn(TEST_DB)
    reset_database(db_url)

    env = os.environ.copy()
    env.update({
        "PORT": str(PORT),
        "DATABASE_URL": db_url,
        "HTTP_PROXY": "",
        "HTTPS_PROXY": "",
        "NO_PROXY": "127.0.0.1,localhost",
    })
    env.pop("PURRFEEDER_DATABASE_URL", None)
    env.pop("PURRFEEDER_DATABASE", None)
    log_path = os.path.join(tmp.name, "server.log")
    log = open(log_path, "w", encoding="utf-8")
    server = subprocess.Popen(
        [sys.executable, "app.py"], cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT
    )
    page_errors: list[str] = []
    report: dict = {}
    try:
        wait_health()
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=EDGE, headless=True, args=["--no-sandbox"])
            viewport = {"width": 1440, "height": 900}

            def watch(pg):
                pg.on("pageerror", lambda exc: page_errors.append(f"{pg.url}: {exc}"))

            # ---------------- 管理员登录
            actx = browser.new_context(viewport=viewport, locale="zh-CN")
            apage = actx.new_page()
            watch(apage)
            apage.goto(BASE + "/admin", wait_until="networkidle")
            expect(apage.locator("#admGate")).to_be_visible()
            apage.fill("#admAccount", "admin")
            apage.fill("#admPwd", "123456")
            with apage.expect_response(lambda r: "/api/admin/login" in r.url and r.request.method == "POST" and r.status == 200):
                apage.click("#admLoginBtn")
            expect(apage.locator("#admShell")).to_be_visible()

            def admin_fetch_json(path: str, method: str = "GET", body: dict | None = None):
                return apage.evaluate(
                    """async ([path, method, body]) => {
                        const res = await fetch(path, {
                            method, credentials: 'same-origin',
                            headers: {'Content-Type': 'application/json', 'Accept': 'application/json'},
                            body: method === 'GET' ? undefined : JSON.stringify(body || {})
                        });
                        return {status: res.status, data: await res.json()};
                    }""",
                    [path, method, body or {}],
                )

            def stats() -> dict:
                r = admin_fetch_json("/api/admin/overview")
                assert r["status"] == 200, r
                return r["data"]["stats"]

            def db_effective_paid() -> tuple[int, float]:
                with psycopg.connect(db_url, row_factory=dict_row) as conn:
                    row = conn.execute(
                        "SELECT COUNT(*) AS n, COALESCE(SUM(total), 0) AS total FROM orders "
                        "WHERE pay_status = 'paid' AND status NOT IN ('已取消', '已退款')"
                    ).fetchone()
                    return int(row["n"]), round(float(row["total"]), 2)

            # ============================================================ 1. 价格两位小数一致
            apage.click('#admNav a[data-module="products"]')
            expect(apage.locator("#panel-products")).to_be_visible()
            expect(apage.locator('#prodTable [data-prod-edit="2"]')).to_be_visible()
            apage.locator('#prodTable [data-prod-edit="2"]').click()
            expect(apage.locator("#pmPrice")).to_be_visible()
            apage.fill("#pmPrice", "123.45")
            with apage.expect_response(lambda r: r.url.endswith("/api/admin/products/2") and r.request.method == "PUT" and r.status == 200):
                apage.click("#pmSave")
            expect(apage.locator("#toast")).to_contain_text("已保存")
            expect(apage.locator("#admOverlay")).not_to_have_class(re.compile(r"\bshow\b"))

            bctx = browser.new_context(viewport=viewport, locale="zh-CN")
            bpage = bctx.new_page()
            watch(bpage)
            bpage.goto(BASE + "/products/2", wait_until="networkidle")
            price_now = bpage.locator("#priceNow").inner_text().strip()
            assert price_now == "$123.45", price_now
            origin_text = bpage.locator(".price-origin").inner_text().strip() if bpage.locator(".price-origin").count() else ""
            if origin_text:
                assert re.fullmatch(r"\$\d+\.\d{2}", origin_text), origin_text
            bpage.screenshot(path=str(SHOT_DIR / "01_detail_price_123_45.png"), full_page=False)
            with bpage.expect_response(lambda r: "/api/cart/items" in r.url and r.request.method == "POST" and r.status == 200):
                bpage.click("#addCart")
            bpage.goto(BASE + "/cart", wait_until="networkidle")
            item_price = bpage.locator(".item-price").first.inner_text().strip()
            subtotal = bpage.locator("#subtotal").inner_text().strip()
            total = bpage.locator("#totalVal").inner_text().strip()
            upsell_prices = bpage.locator(".upsell-price").all_inner_texts()
            assert item_price == "$123.45" and subtotal == "$123.45" and total == "$123.45", (item_price, subtotal, total)
            assert upsell_prices and all(re.fullmatch(r"\$\d+\.\d{2}", x.strip()) for x in upsell_prices), upsell_prices
            bpage.screenshot(path=str(SHOT_DIR / "02_cart_price_123_45.png"), full_page=False)
            report["price"] = {"detail": price_now, "detail_origin": origin_text, "cart_item": item_price, "subtotal": subtotal, "total": total, "upsell": upsell_prices}
            # 恢复 109.00
            apage.locator('#prodTable [data-prod-edit="2"]').click()
            expect(apage.locator("#pmPrice")).to_be_visible()
            apage.fill("#pmPrice", "109.00")
            with apage.expect_response(lambda r: r.url.endswith("/api/admin/products/2") and r.request.method == "PUT" and r.status == 200):
                apage.click("#pmSave")
            expect(apage.locator("#toast")).to_contain_text("已保存")
            expect(apage.locator("#admOverlay")).not_to_have_class(re.compile(r"\bshow\b"))
            bpage.goto(BASE + "/products/2", wait_until="networkidle")
            restored = bpage.locator("#priceNow").inner_text().strip()
            assert restored == "$109.00", restored
            report["price"]["restored_detail"] = restored

            # ============================================================ 2. 看板口径（独立访客）
            r = admin_fetch_json("/api/admin/demo/reset", "POST", {})
            assert r["status"] == 200, r
            bpage.goto(BASE + "/", wait_until="networkidle")
            bpage.wait_for_timeout(600)  # page_view /api/track
            vid_a = bpage.evaluate("() => PF.visitorId()")

            def buyer_track(event: str, params: dict | None = None):
                bpage.evaluate("([ev, p]) => PF.track(ev, p)", [event, params or {}])
                bpage.wait_for_timeout(450)

            def buyer_post(path: str, body: dict | None = None):
                return bpage.evaluate(
                    """async ([path, body]) => await PF.api(path, {method: 'POST', body: body || {}})""",
                    [path, body or {}],
                )

            def pay_order(order_no: str) -> dict:
                pre = buyer_post("/api/pay/prepay", {"orderNo": order_no, "channel": "wechat"})
                res = buyer_post("/api/pay/notify", {
                    "prepay_id": pre["prepayId"], "order_no": pre["orderNo"], "amount": pre["amount"],
                    "channel": pre["channel"], "timestamp": pre["timestamp"], "sign": pre["sign"],
                    "trade_no": pre["tradeNo"],
                })
                return res

            s0 = stats()
            report["stats"] = {"baseline": {k: s0[k] for k in ("visitors", "orderCount", "revenue", "conversionRate", "cartAbandonRate", "purchaseOrders", "purchaseUsers")}}

            buyer_track("begin_checkout", {"value": 89, "items": 1})
            buyer_post("/api/cart/items", {"product_id": 1, "variant": "深青绿 · 3L", "qty": 1})
            unpaid = buyer_post("/api/orders", {**ADDR, "payment_method": "wechat", "vid": vid_a})
            unpaid_no = unpaid["orderNo"]
            s_unpaid = stats()
            assert s_unpaid["orderCount"] == 0 and s_unpaid["revenue"] == 0.0 and s_unpaid["conversionRate"] == 0.0, s_unpaid
            assert s_unpaid["purchaseOrders"] == 0 and s_unpaid["funnel"][-1]["name"] == "支付成功" and s_unpaid["funnel"][-1]["users"] == 0
            assert s_unpaid["purchaseUsers"] == 0 and s_unpaid["cartAbandonRate"] == 100.0
            report["stats"]["after_unpaid"] = {k: s_unpaid[k] for k in ("visitors", "orderCount", "revenue", "conversionRate", "cartAbandonRate", "purchaseOrders", "purchaseUsers")}
            report["stats"]["after_unpaid"]["funnel_purchase"] = s_unpaid["funnel"][-1]

            buyer_post(f"/api/orders/{unpaid_no}/cancel", {})
            s_cancel = stats()
            assert s_cancel["orderCount"] == 0 and s_cancel["revenue"] == 0.0 and s_cancel["conversionRate"] == 0.0 and s_cancel["purchaseOrders"] == 0
            report["stats"]["after_cancel"] = {k: s_cancel[k] for k in ("visitors", "orderCount", "revenue", "conversionRate", "cartAbandonRate", "purchaseOrders", "purchaseUsers")}

            # 同一访客真实支付 2 笔（商品 2 ×2 = 238.00，单价 $119）
            for _ in range(2):
                buyer_post("/api/cart/items", {"product_id": 2, "variant": "", "qty": 1})
                o = buyer_post("/api/orders", {**ADDR, "payment_method": "wechat", "vid": vid_a})
                res = pay_order(o["orderNo"])
                assert res.get("firstPaid") is True, res
            s_paid = stats()
            db_n, db_total = db_effective_paid()
            assert s_paid["orderCount"] == 2 == db_n and s_paid["revenue"] == 238.0 == db_total, (s_paid, db_n, db_total)
            assert s_paid["conversionRate"] == 100.0 and s_paid["cartAbandonRate"] == 0.0, s_paid
            assert s_paid["purchaseOrders"] == 2 and s_paid["purchaseUsers"] == 1 and s_paid["visitors"] == 1
            assert s_paid["funnel"][-1]["name"] == "支付成功" and s_paid["funnel"][-1]["users"] == 1
            report["stats"]["after_2_paid_same_visitor"] = {k: s_paid[k] for k in ("visitors", "orderCount", "revenue", "conversionRate", "cartAbandonRate", "purchaseOrders", "purchaseUsers")}
            report["stats"]["db_effective_paid_after_2"] = {"orders": db_n, "total": db_total}

            # 第二个访客：只访问 + 发起结算，不支付
            b2ctx = browser.new_context(viewport=viewport, locale="zh-CN")
            b2 = b2ctx.new_page()
            watch(b2)
            b2.goto(BASE + "/", wait_until="networkidle")
            b2.wait_for_timeout(600)
            b2.evaluate("() => PF.track('begin_checkout', {value: 89, items: 1})")
            b2.wait_for_timeout(500)
            s_two = stats()
            assert (s_two["visitors"], s_two["checkoutUsers"], s_two["orderCount"], s_two["revenue"], s_two["conversionRate"], s_two["cartAbandonRate"]) == (2, 2, 2, 238.0, 50.0, 50.0), s_two
            assert s_two["conversionRate"] <= 100 and s_two["cartAbandonRate"] <= 100
            report["stats"]["with_second_unpaid_visitor"] = {k: s_two[k] for k in ("visitors", "checkoutUsers", "orderCount", "revenue", "conversionRate", "cartAbandonRate", "purchaseOrders", "purchaseUsers")}
            b2ctx.close()

            # 重置并点「生成演示数据」，检查漏斗/转化率递减合理不超 100%
            r = admin_fetch_json("/api/admin/demo/reset", "POST", {})
            assert r["status"] == 200
            apage.click('#admNav a[data-module="dashboard"]')
            expect(apage.locator("#panel-dashboard")).to_be_visible()
            apage.wait_for_timeout(300)
            with apage.expect_response(lambda r: "/api/admin/demo/seed" in r.url and r.request.method == "POST" and r.status == 200):
                apage.click("#admSeedBtn")
                expect(apage.locator("#admConfirmOk")).to_be_visible()
                apage.click("#admConfirmOk")
            expect(apage.locator("#toast")).to_contain_text("已生成演示数据")
            apage.wait_for_timeout(800)
            s_seed = stats()
            funnel = {f["key"]: f for f in s_seed["funnel"]}
            assert s_seed["visitors"] == 1000 and s_seed["orderCount"] == 24 and s_seed["purchaseOrders"] == 24
            assert s_seed["conversionRate"] == 2.4 and s_seed["cartAbandonRate"] == 52.0, s_seed
            assert [funnel[k]["users"] for k in ("visit", "cart", "checkout", "purchase")] == [1000, 95, 50, 24]
            assert funnel["purchase"]["name"] == "支付成功" and s_seed["purchaseUsers"] == 24
            assert all(0 <= x <= 100 for x in (s_seed["conversionRate"], s_seed["cartAbandonRate"]))
            db_n2, db_total2 = db_effective_paid()
            assert db_n2 == 24 and s_seed["revenue"] == db_total2, (s_seed["revenue"], db_total2)
            apage.screenshot(path=str(SHOT_DIR / "03_admin_dashboard_seed.png"), full_page=False)
            report["stats"]["after_demo_seed"] = {
                k: s_seed[k] for k in ("visitors", "orderCount", "revenue", "conversionRate", "cartAbandonRate", "purchaseOrders", "purchaseUsers")
            }
            report["stats"]["after_demo_seed"]["funnel"] = [
                {"key": f["key"], "name": f["name"], "users": f["users"]} for f in s_seed["funnel"]
            ]
            report["stats"]["after_demo_seed"]["db_effective_paid"] = {"orders": db_n2, "total": db_total2}

            assert not page_errors, page_errors
            browser.close()

        print("FIX VERIFY OK")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        print("SHOTS:", SHOT_DIR)
        return 0
    except Exception:
        print("PAGE ERRORS:", page_errors[-10:])
        raise
    finally:
        server.terminate()
        try:
            server.wait(timeout=8)
        except Exception:
            server.kill()
        log.close()
        time.sleep(1.0)
        try:
            with psycopg.connect(admin_dsn("postgres"), autocommit=True) as c:
                c.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        except Exception as exc:
            print("drop test database failed:", exc)


if __name__ == "__main__":
    raise SystemExit(main())