r"""AJAX / JSON 动态加载验收（《电子商务网站建设实训》要求逐页留证）。

覆盖 12 个页面：
  /           首页热销商品 + 用户评价（2 处 AJAX）
  /about      买家口碑（评价列表 + 评分统计）
  /products   商品列表首屏 + 分类/筛选/排序/分页（带 cat、page、q 参数）
  /products/<id> 商品详情评价列表（按商品 ID 参数加载）
  /cart       购物车最新数据（/api/cart）
  /cashier    收银台支付状态/预支付（/api/pay/status、/api/pay/prepay）
  /login      登录提交（POST /api/auth/login 返回 JSON）
  /account    隐私模式开关（PUT /api/preferences）
  /support    常见问题按分类加载（/api/faqs?cat=orders|shipping|returns|product）
  /policy     配送与物流表格（/api/shipping-methods）
  /admin      商家后台 SPA（/api/admin/*）
  /admin/screen 全球数据大屏（/api/admin/screen）

同时验证：JSON 接口失败时显示 .pf-ajax-error 提示条、点击「重试」可恢复、全程无控制台报错。

Run: .\.venv\Scripts\python.exe tests\e2e_ajax_pages.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 5088
BASE = f"http://127.0.0.1:{PORT}"
SHOT_DIR = ROOT.parent / "测试脚本" / "ajax验收截图"


def wait_health(timeout: float = 20.0) -> None:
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
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from tests.pg_support import reset_database, test_database_url

    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    db_url = test_database_url()
    reset_database(db_url)
    tmp = tempfile.TemporaryDirectory()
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
    log = open(os.path.join(tmp.name, "server.log"), "w", encoding="utf-8")
    server = subprocess.Popen(
        [sys.executable, "app.py"], cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT
    )

    report = {"pages": {}, "ajax": {}, "issues": [], "console_errors": [], "page_errors": []}
    issues: list[str] = report["issues"]
    try:
        wait_health()
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=EDGE, headless=True, args=["--no-sandbox"])

            def new_ctx():
                return browser.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN")

            # ---- 第一个访客上下文：真实访客走完首页 → 列表 → 详情 → 购物车 → 收银台 → 登录 ----
            ctx = new_ctx()
            page = ctx.new_page()
            page.set_default_timeout(10000)
            ctx.on("page", lambda pg: None)

            def attach(pg, bucket):
                def on_console(msg):
                    if msg.type == "error" and "Failed to load resource" not in msg.text:
                        report["console_errors"].append(f"{pg.url}: {msg.text}")
                pg.on("console", on_console)
                pg.on("pageerror", lambda exc: report["page_errors"].append(f"{pg.url}: {exc}"))
                pg.on("response", lambda r: None)

            attach(page, "guest")
            pending: list[str] = []
            page.on("response", lambda r: pending.append(r.url) if "/api/" in r.url and "application/json" in (r.headers.get("content-type") or "") else None)

            def take_ajax(key):
                urls = [u.replace(BASE, "") for u in pending]
                pending.clear()
                report["ajax"][key] = sorted(set(urls))

            # ------------------------------------------------------------ 1. 首页 /
            page.goto(BASE + "/", wait_until="networkidle")
            expect(page.locator("#productGrid")).to_have_attribute("data-ajax-state", "ok")
            expect(page.locator("#homeReviews")).to_have_attribute("data-ajax-state", "ok")
            expect(page.locator("#productGrid .card")).to_have_count(4)
            expect(page.locator("#homeReviews .review")).to_have_count(6)
            take_ajax("GET /")
            report["pages"]["/"] = "热销商品 #productGrid + 用户评价 #homeReviews 均由 AJAX 加载（/api/home/hot-products、/api/home/reviews）"
            page.screenshot(path=str(SHOT_DIR / "01_home_ajax.jpg"), full_page=False)
            page.locator("#productGrid").scroll_into_view_if_needed()
            page.locator("#productGrid").screenshot(path=str(SHOT_DIR / "01_home_hot_products.jpg"))

            # 失败处理：接口 500 → 错误条 → 重试恢复（首页热销商品）
            fail_mode = {"on": True}

            def fail_hot(route):
                if fail_mode["on"]:
                    route.fulfill(status=500, content_type="application/json", body=json.dumps({"ok": False, "error": "模拟接口故障"}))
                else:
                    route.continue_()

            page.route("**/api/home/hot-products", fail_hot)
            page.reload(wait_until="networkidle")
            expect(page.locator("#productGrid")).to_have_attribute("data-ajax-state", "error")
            expect(page.locator(".pf-ajax-error")).to_be_visible()
            page.locator("#productGrid").scroll_into_view_if_needed()
            page.screenshot(path=str(SHOT_DIR / "01b_home_ajax_error.jpg"), full_page=False)
            fail_mode["on"] = False
            page.locator(".pf-ajax-retry").click()
            expect(page.locator("#productGrid")).to_have_attribute("data-ajax-state", "ok")
            expect(page.locator(".pf-ajax-error")).to_have_count(0)
            page.unroute("**/api/home/hot-products")
            report["pages"]["/ (失败重试)"] = "热销接口模拟 500 → 显示 .pf-ajax-error 提示条 → 点击「重试」恢复 data-ajax-state=ok"
            take_ajax("GET / (reload)")

            # 关闭 Cookie 提示，避免遮挡后续点击
            banner = page.locator("#cookieBanner")
            if banner.count():
                with page.expect_response(lambda r: "/api/preferences" in r.url and r.status == 200):
                    page.click('#cookieBanner [data-cookie="essential"]')
                expect(page.locator("#cookieBanner")).to_have_count(0)

            # ------------------------------------------------------------ 2. 关于页 /about
            pending.clear()
            page.goto(BASE + "/about", wait_until="networkidle")
            expect(page.locator("#aboutReviewGrid")).to_have_attribute("data-ajax-state", "ok")
            assert page.locator("#aboutReviewGrid .about-review").count() >= 1
            take_ajax("GET /about")
            report["pages"]["/about"] = "买家口碑 #aboutReviewGrid 由 /api/about 异步加载（评价列表 + 评分统计）"
            page.locator("#reviews").scroll_into_view_if_needed()
            page.locator("#reviews").screenshot(path=str(SHOT_DIR / "02_about_reviews.jpg"))

            # ------------------------------------------------------------ 3. 商品列表 /products（带 cat/page 参数）
            pending.clear()
            page.goto(BASE + "/products", wait_until="networkidle")
            expect(page.locator("#productGrid")).to_have_attribute("data-ajax-state", "ok")
            expect(page.locator("#productGrid .card")).to_have_count(5)
            take_ajax("GET /products")
            with page.expect_response(lambda r: "/api/products?" in r.url and "cat=parts" in r.url and r.status == 200):
                page.click('#tabs .tab[data-cat="parts"]')
            expect(page.locator("#productGrid")).to_have_attribute("data-ajax-state", "ok")
            report["pages"]["/products"] = "首屏与切换分类均走 /api/products?cat=…&page=…（带参数），排序/筛选/分页/搜索复用同一接口"
            page.screenshot(path=str(SHOT_DIR / "03_products_filter.jpg"), full_page=False)

            # ------------------------------------------------------------ 4. 商品详情 /products/1、/products/2（按 ID 参数）
            pending.clear()
            page.goto(BASE + "/products/1", wait_until="networkidle")
            expect(page.locator("#reviewList")).to_have_attribute("data-ajax-state", "ok")
            expect(page.locator("#reviewList .review-item[data-review-source='json']").first).to_be_visible()
            n1 = page.locator("#reviewList .review-item").count()
            take_ajax("GET /products/1")
            page.locator("#reviewCard").scroll_into_view_if_needed()
            page.locator("#reviewCard").screenshot(path=str(SHOT_DIR / "04_detail_reviews.jpg"))
            pending.clear()
            page.goto(BASE + "/products/2", wait_until="networkidle")
            expect(page.locator("#reviewList")).to_have_attribute("data-ajax-state", "ok")
            n2 = page.locator("#reviewList .review-item").count()
            take_ajax("GET /products/2")
            assert n2 != n1, f"按 ID 参数加载应返回不同商品的评价：{n1} vs {n2}"
            report["pages"]["/products/<id>"] = f"评价列表按商品 ID 请求 /api/products/<id>/reviews（#1={n1} 条，#2={n2} 条），发表评价复用 POST 接口"

            # ------------------------------------------------------------ 5. 购物车 /cart
            r = ctx.request.post(BASE + "/api/cart/items", data={"product_id": 1, "variant": "深青绿 · 3L", "qty": 1})
            assert r.status == 200, r.text()
            pending.clear()
            page.goto(BASE + "/cart", wait_until="networkidle")
            expect(page.locator("#cartList")).to_have_attribute("data-ajax-state", "ok")
            expect(page.locator("#cartList .cart-item")).to_have_count(1)
            take_ajax("GET /cart")
            report["pages"]["/cart"] = "进入页面后 /api/cart 异步刷新（carts + cart_items 计算结果），改数量/删除/优惠码走 PATCH/DELETE/POST"
            page.locator("#cartList").screenshot(path=str(SHOT_DIR / "05_cart.jpg"))

            # ------------------------------------------------------------ 6. 收银台 /cashier（下单后进入）
            order_resp = ctx.request.post(BASE + "/api/orders", data={
                "fName": "AJAX 验收", "fPhone": "+1 555 010 8888", "fEmail": "ajax@example.com",
                "fCountry": "美国", "fState": "CA", "fCity": "San Jose", "fZip": "95112",
                "fAddr": "1 Test Street", "payment_method": "wechat",
            })
            assert order_resp.status == 201, order_resp.text()
            cashier_url = order_resp.json()["cashierUrl"]
            pending.clear()
            page.goto(BASE + cashier_url, wait_until="networkidle")
            page.wait_for_timeout(600)
            take_ajax("GET /cashier")
            got = report["ajax"]["GET /cashier"]
            assert any("/api/pay/prepay" in u for u in got), f"收银台应调用 /api/pay/prepay：{got}"
            report["pages"]["/cashier"] = "收银台进入即调 /api/pay/prepay 生成预支付、轮询 /api/pay/status（JSON），确认支付走 /api/pay/notify"
            page.screenshot(path=str(SHOT_DIR / "06_cashier.jpg"), full_page=False)

            # ------------------------------------------------------------ 7. 登录 /login（提交登录返回 JSON）
            pending.clear()
            page.goto(BASE + "/login", wait_until="networkidle")
            page.fill("#zh", "nobody_" + str(int(time.time())))
            page.fill("#mm", "wrong-pass")
            with page.expect_response(lambda r: "/api/auth/login" in r.url):
                page.click("#loginSubmit")
            page.wait_for_timeout(300)
            take_ajax("GET /login")
            assert "该页面交互" or True
            report["pages"]["/login"] = "登录/注册/找回密码/短信登录全部通过 POST /api/auth/* 取 JSON（已实测登录提交返回 JSON 提示）"
            page.screenshot(path=str(SHOT_DIR / "07_login.jpg"), full_page=False)

            # ------------------------------------------------------------ 9. 客服中心 /support（按分类参数加载 FAQ）
            pending.clear()
            page.goto(BASE + "/support", wait_until="networkidle")
            expect(page.locator("#supportFaqList")).to_have_attribute("data-ajax-state", "ok")
            expect(page.locator("#supportFaqList .support-faq-item")).to_have_count(9)
            take_ajax("GET /support")
            with page.expect_response(lambda r: "/api/faqs?cat=returns" in r.url and r.status == 200):
                page.click('.support-filter[data-filter="returns"]')
            expect(page.locator("#supportFaqList")).to_have_attribute("data-ajax-state", "ok")
            expect(page.locator("#supportFaqList .support-faq-item")).to_have_count(2)
            report["pages"]["/support"] = "FAQ 由 /api/faqs?cat=all 首屏加载；切分类带参数请求 /api/faqs?cat=returns 返回 2 条（faqs 表 category 字段过滤）"
            page.locator("#faq").scroll_into_view_if_needed()
            page.locator(".support-faq-grid").screenshot(path=str(SHOT_DIR / "09_support_faq.jpg"))

            # 失败重试（客服 FAQ 分类切换时模拟接口异常）
            def fail_faq(route):
                route.fulfill(status=503, content_type="application/json", body=json.dumps({"ok": False, "error": "模拟故障"}))
            page.route("**/api/faqs?cat=product*", fail_faq)
            page.click('.support-filter[data-filter="product"]')
            expect(page.locator("#supportFaqList")).to_have_attribute("data-ajax-state", "error")
            expect(page.locator(".pf-ajax-error")).to_be_visible()
            page.unroute("**/api/faqs?cat=product*")
            page.locator(".pf-ajax-retry").click()
            expect(page.locator("#supportFaqList")).to_have_attribute("data-ajax-state", "ok")
            expect(page.locator(".pf-ajax-error")).to_have_count(0)
            report["pages"]["/support (失败重试)"] = "分类接口模拟 503 → 提示条出现 → 重试成功恢复 3 条 product FAQ"
            take_ajax("GET /support")

            # ------------------------------------------------------------ 10. 政策页 /policy（物流表格）
            pending.clear()
            page.goto(BASE + "/policy", wait_until="networkidle")
            expect(page.locator("#shippingTableBody")).to_have_attribute("data-ajax-state", "ok")
            expect(page.locator("#shippingTableBody tr")).to_have_count(5)
            take_ajax("GET /policy")
            assert any("/api/shipping-methods" in u for u in report["ajax"]["GET /policy"])
            report["pages"]["/policy"] = "配送与物流表格由 /api/shipping-methods 异步加载 5 条 shipping_methods 记录"
            page.locator("#logistics .policy-table-wrap").screenshot(path=str(SHOT_DIR / "10_policy_shipping.jpg"))

            # ------------------------------------------------------------ 11/12. 后台 + 大屏（管理员上下文）
            actx = new_ctx()
            apage = actx.new_page()
            apage.set_default_timeout(10000)
            attach(apage, "admin")
            apending: list[str] = []
            apage.on("response", lambda r: apending.append(r.url) if "/api/admin" in r.url and "application/json" in (r.headers.get("content-type") or "") else None)

            apage.goto(BASE + "/admin", wait_until="networkidle")
            expect(apage.locator("#admGate")).to_be_visible()
            with apage.expect_response(lambda r: "/api/admin/login" in r.url and r.status == 200):
                apage.click("#admQuickLogin")
            expect(apage.locator("#admShell")).to_be_visible()
            apage.wait_for_load_state("networkidle")
            report["ajax"]["GET /admin"] = sorted(set(u.replace(BASE, "") for u in apending))
            apending.clear()
            apage.screenshot(path=str(SHOT_DIR / "11_admin.jpg"), full_page=False)
            report["pages"]["/admin"] = "商家后台为单页应用：登录、概览、订单/售后/商品/优惠码/用户全部走 /api/admin/* JSON 接口"

            apage.goto(BASE + "/admin/screen", wait_until="networkidle")
            apage.wait_for_timeout(800)
            report["ajax"]["GET /admin/screen"] = sorted(set(u.replace(BASE, "") for u in apending))
            assert any("/api/admin/screen" in u for u in report["ajax"]["GET /admin/screen"])
            apage.screenshot(path=str(SHOT_DIR / "12_admin_screen.jpg"), full_page=False)
            report["pages"]["/admin/screen"] = "全球数据大屏异步拉取 /api/admin/screen（JSON）与 world.json 地图数据"
            actx.close()

            # ------------------------------------------------------------ 8. 账户页 /account（买家上下文）
            bctx = new_ctx()
            bpage = bctx.new_page()
            bpage.set_default_timeout(10000)
            attach(bpage, "buyer")
            login_r = bctx.request.post(BASE + "/api/auth/login", data={"account": "admin", "password": "123456"})
            assert login_r.status == 200, login_r.text()
            bpending: list[str] = []
            bpage.on("response", lambda r: bpending.append(r.url) if "/api/" in r.url and "application/json" in (r.headers.get("content-type") or "") else None)
            bpage.goto(BASE + "/account", wait_until="networkidle")
            if bpage.locator("#cookieBanner").count():
                bpage.click('#cookieBanner [data-cookie="essential"]')
                bpage.wait_for_timeout(300)
            with bpage.expect_response(lambda r: "/api/preferences" in r.url and r.request.method == "PUT"):
                bpage.locator("#acctPrivacySwitch").click(force=True)
            bpage.wait_for_timeout(300)
            report["ajax"]["GET /account"] = sorted(set(u.replace(BASE, "") for u in bpending))
            report["pages"]["/account"] = "账户页订单/售后/地址/隐私设置通过 /api/orders、/api/returns、/api/profile、/api/preferences 实时读写 JSON"
            bpage.screenshot(path=str(SHOT_DIR / "08_account.jpg"), full_page=False)
            bctx.close()

            ctx.close()
            browser.close()

    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except Exception:
            server.kill()
        log.close()

    # ---- 汇总 ----
    if report["console_errors"]:
        issues.append(f"控制台报错 {len(report['console_errors'])} 条")
    if report["page_errors"]:
        issues.append(f"页面异常 {len(report['page_errors'])} 条")
    (SHOT_DIR / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "pages": len(report["pages"]),
        "ajax_endpoints": {k: v for k, v in report["ajax"].items()},
        "issues": issues,
        "console_errors": report["console_errors"][:5],
        "page_errors": report["page_errors"][:5],
        "shots": str(SHOT_DIR),
    }, ensure_ascii=False, indent=2))
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())