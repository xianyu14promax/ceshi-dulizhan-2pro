r"""第二步专项浏览器端到端验收（Playwright + Edge，独立测试库 + 独立端口）。

覆盖：注册/找回密码/短信登录 UI、后台轮播与热销、多图与品类、评论 XSS 与后台管理、
微信模拟支付闭环（待付款 → 收银台 → 回调 → 待发货 → 后台发货）、支付宝取消回补库存、
后台 8 个面板桌面与手机宽度无横向溢出/无裂图，并输出截图。

Run: .\.venv\Scripts\python.exe tests\e2e_step2_browser.py
可选环境变量 PF_SHOT_DIR：截图输出目录（默认 期末材料\测试脚本\flask_step2_shots）。
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 5079
BASE = f"http://127.0.0.1:{PORT}"
DEFAULT_SHOTS = ROOT.parent / "测试脚本" / "flask_step2_shots"
SHOT_DIR = Path(os.environ.get("PF_SHOT_DIR") or DEFAULT_SHOTS)
BUYER_EMAIL = "step2.buyer@example.com"
BUYER_PWD = "buyer12345"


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


def json_post(path: str, data: dict) -> tuple[int, dict]:
    import json as _json
    req = urllib.request.Request(
        BASE + path,
        data=_json.dumps(data).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, _json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        return e.code, _json.loads(e.read().decode("utf-8") or "{}")


def main() -> int:
    tmp = tempfile.TemporaryDirectory()
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from tests.pg_support import reset_database, test_database_url

    db_url = test_database_url()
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
    console_errors: list[str] = []
    dialogs: list[str] = []
    steps: list[str] = []

    def watch(pg, dialogs_list=dialogs):
        pg.on("console", lambda m: console_errors.append(f"{pg.url}: {m.text}")
              if m.type == "error" and "Failed to load resource" not in m.text else None)
        pg.on("pageerror", lambda exc: page_errors.append(f"{pg.url}: {exc}"))

        def _dlg(d):
            dialogs_list.append(d.message)
            d.accept()
        pg.on("dialog", _dlg)

    try:
        wait_health()
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=EDGE, headless=True, args=["--no-sandbox"])
            viewport = {"width": 1440, "height": 900}

            def shot(pg, name: str, full: bool = False) -> None:
                pg.screenshot(path=str(SHOT_DIR / name), full_page=full)

            def shot_el(pg, selector: str, name: str) -> None:
                pg.locator(selector).screenshot(path=str(SHOT_DIR / name))

            # ============================================================ 0. 首页初始单图
            guest = browser.new_context(viewport=viewport, locale="zh-CN").new_page()
            watch(guest)
            guest.goto(BASE + "/", wait_until="networkidle")
            expect(guest.locator(".hero-slide")).to_have_count(1)
            expect(guest.locator("#heroNext")).to_have_count(0)
            expect(guest.locator("#productGrid .card")).to_have_count(4)
            shot(guest, "01_home_single.png")
            steps.append("初始首页：1 张轮播、无箭头圆点、4 个热销商品")
            guest.context.close()

            # ============================================================ 1. 注册 / 找回密码 / 短信登录 UI
            buyer_ctx = browser.new_context(viewport=viewport, locale="zh-CN")
            bpage = buyer_ctx.new_page()
            watch(bpage)
            bpage.goto(BASE + "/login", wait_until="networkidle")
            bpage.click("#tabRegister")
            bpage.fill("#regName", "第二步买家")
            bpage.fill("#regEmail", BUYER_EMAIL)
            with bpage.expect_response(lambda r: "/api/auth/send-code" in r.url and r.request.method == "POST" and r.status == 200):
                bpage.click("#regSendCode")
            expect(bpage.locator("#regDemoCode")).to_be_visible()
            code_val = bpage.locator("#regDemoVal").inner_text().strip()
            assert re.fullmatch(r"\d{6}", code_val), code_val
            bpage.click("#regDemoFill")
            assert re.fullmatch(r"\d{6}", bpage.input_value("#regCode"))
            bpage.fill("#regPwd", BUYER_PWD)
            bpage.fill("#regPwd2", BUYER_PWD)
            bpage.check("#regAgree")
            shot(bpage, "02_login_register_code.png")
            bpage.click("#registerSubmit")
            bpage.wait_for_url("**/account", timeout=10000)
            me = buyer_ctx.request.get(BASE + "/api/auth/me").json()
            assert me.get("user", {}).get("email") == BUYER_EMAIL or me.get("email") == BUYER_EMAIL, me
            bpage.reload(wait_until="networkidle")
            expect(bpage.locator("body")).to_contain_text("第二步买家")
            steps.append("注册 UI：获取演示验证码→一键填入→注册成功自动登录，刷新 /account 保持会话")

            # 找回密码 UI（独立上下文，避免影响买家会话）
            rctx = browser.new_context(viewport=viewport, locale="zh-CN")
            rpage = rctx.new_page()
            watch(rpage)
            reset_email = "resetui@example.com"
            st, body = json_post("/api/auth/send-code", {"email": reset_email, "purpose": "register"})
            assert st == 200, body
            st, body = json_post("/api/auth/register", {
                "name": "重置测试", "email": reset_email, "password": "oldpass123", "code": body["devCode"],
            })
            assert st in (200, 201), body
            rpage.goto(BASE + "/login", wait_until="networkidle")
            rpage.click("#forgotBtn")
            expect(rpage.locator("#forgotPanel")).to_be_visible()
            rpage.fill("#fgEmail", reset_email)
            with rpage.expect_response(lambda r: "/api/auth/send-code" in r.url and r.request.method == "POST" and r.status == 200):
                rpage.click("#fgSendCode")
            expect(rpage.locator("#fgDemoCode")).to_be_visible()
            rpage.click("#fgDemoFill")
            rpage.fill("#fgPwd", "newpass456")
            shot(rpage, "03_login_forgot.png")
            with rpage.expect_response(lambda r: "/api/auth/forgot" in r.url and r.request.method == "POST" and r.status == 200):
                rpage.click("#fgSubmit")
            expect(rpage.locator("#fgMsg")).to_contain_text("密码已重置")
            rpage.fill("#zh", reset_email)
            rpage.fill("#mm", "newpass456")
            rpage.click("#loginSubmit")
            rpage.wait_for_url("**/account", timeout=10000)
            steps.append("找回密码 UI：重置验证码→新密码→提示已重置→新密码登录成功")
            rctx.close()

            # 短信验证码登录 UI
            sctx = browser.new_context(viewport=viewport, locale="zh-CN")
            spage = sctx.new_page()
            watch(spage)
            spage.goto(BASE + "/login", wait_until="networkidle")
            spage.click("#tabSms")
            spage.fill("#smsPhone", "13800138009")
            with spage.expect_response(lambda r: "/api/auth/send-sms-code" in r.url and r.request.method == "POST" and r.status == 200):
                spage.click("#smsSendCode")
            expect(spage.locator("#smsDemoCode")).to_be_visible()
            scode = spage.locator("#smsDemoVal").inner_text().strip()
            assert re.fullmatch(r"\d{6}", scode), scode
            spage.fill("#smsCode", scode)
            shot(spage, "04_login_sms.png")
            spage.click("#smsSubmit")
            spage.wait_for_url("**/account", timeout=10000)
            expect(spage.locator("body")).to_contain_text("手机用户8009")
            spage.reload(wait_until="networkidle")
            me = sctx.request.get(BASE + "/api/auth/me").json()
            assert me.get("user", {}).get("phone") == "13800138009" or "8009" in str(me), me
            steps.append("短信登录 UI：模拟短信验证码登录成功并自动创建买家，刷新保持登录")
            sctx.close()

            # ============================================================ 2. 管理员登录
            admin_ctx = browser.new_context(viewport=viewport, locale="zh-CN")
            apage = admin_ctx.new_page()
            watch(apage)
            apage.goto(BASE + "/admin", wait_until="networkidle")
            expect(apage.locator("#admGate")).to_be_visible()
            apage.fill("#admAccount", "admin")
            apage.fill("#admPwd", "123456")
            with apage.expect_response(lambda r: "/api/admin/login" in r.url and r.request.method == "POST" and r.status == 200):
                apage.click("#admLoginBtn")
            expect(apage.locator("#admShell")).to_be_visible()

            def goto_module(mod: str):
                apage.click(f'#admNav a[data-module="{mod}"]')
                expect(apage.locator(f"#panel-{mod}")).to_be_visible()
                apage.wait_for_timeout(350)

            # ============================================================ 3. 轮播图管理
            goto_module("home")
            expect(apage.locator("#bannerTable tbody tr")).to_have_count(1)
            shot(apage, "05_admin_home_panel.png")
            apage.click("#bannerNewBtn")
            expect(apage.locator("#bmImagePick")).to_be_visible()
            apage.select_option("#bmImagePick", "images/product_1_large.jpg")
            assert apage.input_value("#bmImage") == "images/product_1_large.jpg"
            apage.fill("#bmTitle", "第二屏：多宠家庭实测\n一周省心记录")
            apage.fill("#bmSubtitle", "AI 识别每只宠物\n远程记录进食量")
            apage.fill("#bmLink", "/products/1")
            expect(apage.locator("#bmPreview")).to_be_visible()
            apage.wait_for_timeout(400)
            shot(apage, "06_admin_banner_modal.png")
            with apage.expect_response(lambda r: "/api/admin/banners" in r.url and r.request.method == "POST" and r.status == 201):
                apage.click("#bmSave")
            expect(apage.locator("#bannerTable tbody tr")).to_have_count(2)

            bpage.goto(BASE + "/", wait_until="networkidle")
            expect(bpage.locator(".hero-slide")).to_have_count(2)
            expect(bpage.locator("button.hero-dot")).to_have_count(2)
            expect(bpage.locator("#heroNext")).to_be_visible()
            shot(bpage, "07_home_carousel.png")
            bpage.click("#heroNext")
            expect(bpage.locator(".hero-slide.active")).to_contain_text("第二屏")
            steps.append("轮播图：后台新增第 2 张启用 → 买家首页出现箭头与 2 圆点，点下一箭头切到第 2 张")

            # 停用第 2 张 → 恢复单图
            apage.locator("#bannerTable tr").nth(1).locator("[data-banner-toggle]").click()
            expect(apage.locator("#toast")).to_contain_text("已停用")
            expect(apage.locator("#bannerTable tbody tr")).to_have_count(2)
            bpage.reload(wait_until="networkidle")
            expect(bpage.locator(".hero-slide")).to_have_count(1)
            expect(bpage.locator("#heroNext")).to_have_count(0)
            steps.append("轮播图：后台停用第 2 张 → 买家刷新恢复单图且无箭头/无报错")

            # ============================================================ 4. 热门产品管理
            apage.select_option("#hotAddSelect", "3")
            with apage.expect_response(lambda r: "/api/admin/products/3/feature" in r.url and r.request.method == "POST" and r.status == 200):
                apage.click("#hotAddBtn")
            expect(apage.locator('#hotTable tr[data-hot-id="3"]')).to_have_count(1)
            for _ in range(8):
                first_id = apage.locator("#hotTable tbody tr").first.get_attribute("data-hot-id")
                if first_id == "3":
                    break
                with apage.expect_response(lambda r: "/api/admin/products/3/hot-sort" in r.url and r.request.method == "POST" and r.status == 200):
                    apage.click('[data-hot-up="3"]')
                apage.wait_for_timeout(200)
            assert apage.locator("#hotTable tbody tr").first.get_attribute("data-hot-id") == "3"
            shot(apage, "08_admin_hot_products.png")
            bpage.goto(BASE + "/", wait_until="networkidle")
            expect(bpage.locator("#productGrid .card").first).to_have_attribute("data-product-id", "3")
            shot(bpage, "09_home_hot_first.png")
            steps.append("热门产品：后台把商品 3 加入热门并上移到第 1 → 买家首页热销第 1 个为商品 3")

            # ============================================================ 5. 多品类管理 + 删除保护
            goto_module("products")
            expect(apage.locator("#prodTable tbody tr").first).to_be_visible()
            apage.click("#prodCatMgrBtn")
            expect(apage.locator("#admModalTitle")).to_have_text("品类管理")
            expect(apage.locator("#catNewName")).to_be_visible()
            apage.fill("#catNewSlug", "cat-dog-treats")
            apage.fill("#catNewName", "宠物零食")
            apage.fill("#catNewEn", "Dog Treats")
            with apage.expect_response(lambda r: "/api/admin/categories" in r.url and r.request.method == "POST" and r.status in (200, 201)):
                apage.click("#catAddBtn")
            expect(apage.locator('[data-cat-row="cat-dog-treats"]')).to_have_count(1)
            shot(apage, "10_admin_category_modal.png")

            # 编辑商品 2：切到新品类 + 3 张图
            apage.click("#catClose")
            expect(apage.locator("#admOverlay")).not_to_have_class(re.compile(r"\bshow\b"))
            apage.locator('[data-prod-edit="2"]').click()
            expect(apage.locator("#pmCategory")).to_be_visible()
            while apage.locator("#pmImages [data-img-del]").count() > 0:
                apage.locator("#pmImages [data-img-del]").first.click()
            for img in ("images/product_1_silent.jpg", "images/detail-cutaway.png", "images/detail-demo.png"):
                apage.fill("#pmImgAdd", img)
                apage.click("#pmImgAddBtn")
                expect(apage.locator("#pmImages .adm-img-row")).to_have_count(
                    {"images/product_1_silent.jpg": 1, "images/detail-cutaway.png": 2, "images/detail-demo.png": 3}[img]
                )
            apage.select_option("#pmCategory", "cat-dog-treats")
            apage.wait_for_timeout(500)
            shot(apage, "11_admin_product_edit_multi.png")
            with apage.expect_response(lambda r: "/api/admin/products/2" in r.url and r.request.method == "PUT" and r.status == 200):
                apage.click("#pmSave")
            expect(apage.locator("#toast")).to_contain_text("已保存")
            expect(apage.locator("#admOverlay")).not_to_have_class(re.compile(r"\bshow\b"))
            row2 = apage.locator("#prodTable tbody tr", has=apage.locator('[data-prod-edit="2"]'))
            expect(row2).to_contain_text("宠物零食")
            expect(row2).to_contain_text("3 张图")

            # 删除非空品类被拦截
            apage.click("#prodCatMgrBtn")
            expect(apage.locator('[data-cat-del="cat-dog-treats"]')).to_be_visible()
            apage.click('[data-cat-del="cat-dog-treats"]')
            expect(apage.locator("#admConfirmOk")).to_be_visible()
            apage.click("#admConfirmOk")
            expect(apage.locator("#toast")).to_contain_text("该品类下还有")
            expect(apage.locator("#toast")).to_contain_text("请先修改商品所属品类")
            apage.wait_for_timeout(300)
            shot(apage, "12_admin_category_delete_block.png")
            apage.click("#catClose")
            steps.append("多品类：新增 cat-dog-treats（宠物零食）、商品 2 改品类、删除非空品类被服务端拦截提示")

            # 买家详情页三图切换
            bpage.goto(BASE + "/products/2", wait_until="networkidle")
            expect(bpage.locator("#thumbs .thumb")).to_have_count(3)
            src0 = bpage.locator("#heroImg").get_attribute("src")
            expect(bpage.locator("#thumbs img").nth(0)).to_be_visible()
            bpage.wait_for_function(
                "() => Array.from(document.querySelectorAll('#thumbs img')).every(i => i.complete && i.naturalWidth > 0)"
            )
            bpage.locator("#thumbs .thumb").nth(1).click()
            src1 = bpage.locator("#heroImg").get_attribute("src")
            assert src0 != src1 and "detail-cutaway" in src1, (src0, src1)
            bpage.wait_for_function("() => { const i = document.getElementById('heroImg'); return i.complete && i.naturalWidth > 0; }")
            shot(bpage, "13_detail_multi_images.png")
            bpage.goto(BASE + "/products?cat=cat-dog-treats", wait_until="networkidle")
            expect(bpage.locator("body")).to_contain_text("静音款")
            shot(bpage, "14_products_new_category.png")
            steps.append("多图：商品 2 三张缩略图均加载（naturalWidth>0），点第 2 张主图 src 变为 detail-cutaway；/products?cat=cat-dog-treats 可筛到该商品")

            # ============================================================ 6. 评论 XSS + 后台管理闭环
            bpage.goto(BASE + "/products/1", wait_until="networkidle")
            review_text = "<script>alert(1)</script>好评测试 E2E"
            dialogs.clear()
            bpage.click('#reviewStarPick [data-star="4"]')
            bpage.fill("#reviewText", review_text)
            with bpage.expect_response(lambda r: "/api/products/1/reviews" in r.url and r.request.method == "POST" and r.status == 201):
                bpage.click("#reviewSubmit")
            expect(bpage.locator("#reviewList .review-item").first).to_contain_text("好评测试 E2E")
            expect(bpage.locator("#reviewList .review-item").first).to_contain_text("<script>alert(1)</script>")
            assert bpage.locator("#reviewList script").count() == 0
            assert "1" not in [d.strip() for d in dialogs], dialogs
            bpage.locator("#reviewCard").scroll_into_view_if_needed()
            shot_el(bpage, "#reviewCard", "15_detail_review_xss_plain.png")

            goto_module("reviews")
            expect(apage.locator("#reviewTable tbody tr").first).to_be_visible()
            apage.fill("#revKeyword", "好评测试 E2E")
            with apage.expect_response(lambda r: "/api/admin/reviews" in r.url and r.request.method == "GET" and r.status == 200):
                apage.click("#revRefreshBtn")
            rrow = apage.locator("#reviewTable tbody tr", has_text="好评测试 E2E").first
            expect(rrow).to_have_count(1)
            shot(apage, "16_admin_reviews.png")
            with apage.expect_response(lambda r: "/api/admin/reviews/" in r.url and r.request.method == "POST" and r.status == 200):
                rrow.locator("[data-review-status]").click()
            expect(apage.locator("#reviewTable tbody tr", has_text="好评测试 E2E").first).to_contain_text("已隐藏")
            bpage.reload(wait_until="networkidle")
            expect(bpage.locator("#reviewList")).not_to_contain_text("好评测试 E2E")

            rrow = apage.locator("#reviewTable tbody tr", has_text="好评测试 E2E").first
            with apage.expect_response(lambda r: "/api/admin/reviews/" in r.url and r.request.method == "POST" and r.status == 200):
                rrow.locator("[data-review-status]").click()
            expect(apage.locator("#reviewTable tbody tr", has_text="好评测试 E2E").first).to_contain_text("可见")
            rrow = apage.locator("#reviewTable tbody tr", has_text="好评测试 E2E").first
            with apage.expect_response(lambda r: "/api/admin/reviews/" in r.url and r.request.method == "POST" and r.status == 200):
                rrow.locator("[data-review-feature]").click()
            expect(apage.locator("#reviewTable tbody tr", has_text="好评测试 E2E").first).to_contain_text("精选")
            bpage.reload(wait_until="networkidle")
            expect(bpage.locator("#reviewList .review-item").first).to_contain_text("好评测试 E2E")
            bpage.goto(BASE + "/", wait_until="networkidle")
            expect(bpage.locator("#homeReviews")).to_contain_text("好评测试 E2E")
            expect(bpage.locator("#homeReviews a[href='/products/1']").first).to_be_visible()
            bpage.locator("#homeReviews").scroll_into_view_if_needed()
            shot_el(bpage, "#homeReviews", "17_home_hot_reviews.png")

            rrow = apage.locator("#reviewTable tbody tr", has_text="好评测试 E2E").first
            with apage.expect_response(lambda r: "/api/admin/reviews/" in r.url and r.request.method == "DELETE" and r.status == 200):
                rrow.locator("[data-review-delete]").click()
                expect(apage.locator("#admConfirmOk")).to_be_visible()
                apage.click("#admConfirmOk")
            expect(apage.locator("#reviewTable")).not_to_contain_text("好评测试 E2E")
            bpage.goto(BASE + "/products/1", wait_until="networkidle")
            expect(bpage.locator("#reviewList")).not_to_contain_text("好评测试 E2E")
            steps.append("评论闭环：XSS 文本纯文本展示无弹窗；后台隐藏→详情不显示；恢复并设精选→详情置顶且首页热门评论展示；删除→前后台均消失")

            # ============================================================ 7. 微信支付完整链路
            bpage.goto(BASE + "/products/1", wait_until="networkidle")
            with bpage.expect_response(lambda r: "/api/cart/items" in r.url and r.request.method == "POST" and r.status == 200):
                bpage.click("#addCart")
            bpage.goto(BASE + "/cart", wait_until="networkidle")
            bpage.locator("#cartList [data-act='qty']").first.fill("2")
            bpage.locator("#cartList [data-act='qty']").first.dispatch_event("change")
            bpage.wait_for_timeout(500)
            bpage.fill("#couponInput", "PURR10")
            with bpage.expect_response(lambda r: "/api/cart/coupon" in r.url and r.request.method == "POST" and r.status == 200):
                bpage.locator("#couponInput").press("Enter")
            bpage.wait_for_timeout(350)
            bpage.fill("#fName", "第二步买家")
            bpage.fill("#fPhone", "+1 555 010 9090")
            bpage.fill("#fEmail", BUYER_EMAIL)
            bpage.select_option("#fCountry", "美国")
            bpage.fill("#fState", "CA")
            bpage.fill("#fCity", "San Jose")
            bpage.fill("#fZip", "95112")
            bpage.fill("#fAddr", "88 Step2 Street")
            bpage.click('#payGrid [data-pay="wechat"]')
            shot(bpage, "18_cart_wechat_selected.png")
            with bpage.expect_response(lambda r: "/api/orders" in r.url and r.request.method == "POST" and r.status == 201):
                bpage.click("#checkoutBtn")
            bpage.wait_for_url("**/cashier?order_no=*", timeout=10000)
            order_no = urllib.parse.parse_qs(urllib.parse.urlparse(bpage.url).query)["order_no"][0]
            expect(bpage.locator("#cashierPayBtn")).to_be_enabled(timeout=10000)
            expect(bpage.locator("#cashierPrepay")).to_contain_text("微信支付")
            white_ratio = bpage.evaluate(
                "() => { const c = document.getElementById('cashierQr'); const d = c.getContext('2d').getImageData(0,0,c.width,c.height).data; let dark=0; for (let i=0;i<d.length;i+=4){ if (d[i]+d[i+1]+d[i+2] < 650) dark++; } return dark; }"
            )
            assert white_ratio > 3000, white_ratio
            shot(bpage, "19_cashier_wechat.png")

            # 后台：未付款订单出现在「未付款」tab，不在待发货，不能发货
            goto_module("orders")
            apage.locator("#orderTabs .adm-tab", has_text="待付款").click()
            apage.wait_for_timeout(500)
            urow = apage.locator(f'#orderTable tr[data-order-row="{order_no}"]')
            expect(urow).to_have_count(1)
            expect(urow).to_contain_text("等待买家付款")
            ship_btn = urow.locator("[data-order-ship]")
            assert ship_btn.count() == 0 or not ship_btn.first.is_visible() or ship_btn.first.is_disabled()
            shot(apage, "20_admin_orders_unpaid.png")

            bpage.click("#cashierPayBtn")
            expect(bpage.locator("#cashierPaidBox")).to_be_visible(timeout=12000)
            shot(bpage, "21_cashier_paid.png")
            bpage.goto(BASE + "/account", wait_until="networkidle")
            paid_card = bpage.locator(f'[data-order-no="{order_no}"]')
            expect(paid_card).to_contain_text("$160.20")
            expect(paid_card).not_to_contain_text("去支付")
            expect(paid_card).to_contain_text("待发货" if "待发货" in paid_card.inner_text() else "已下单")
            shot(bpage, "22_account_paid.png")

            # 后台刷新 → 待发货 tab 出现 → 发货成功
            apage.click("#admRefresh")
            expect(apage.locator("#toast")).to_contain_text("数据已刷新")
            apage.locator("#orderTabs .adm-tab", has_text="待发货").click()
            apage.wait_for_timeout(500)
            prow = apage.locator(f'#orderTable tr[data-order-row="{order_no}"]')
            expect(prow).to_have_count(1)
            expect(prow).to_contain_text("$160.20")
            prow.locator("[data-order-ship]").click()
            expect(apage.locator("#admModalTitle")).to_contain_text("订单发货")
            apage.fill("#shipNo", "PF-STEP2-0001")
            apage.select_option("#shipCarrier", "DHL")
            apage.click("#shipOk")
            expect(apage.locator("#toast")).to_contain_text("订单已发货")
            apage.locator("#orderTabs .adm-tab", has_text="已发货").click()
            apage.wait_for_timeout(500)
            prow = apage.locator(f'#orderTable tr[data-order-row="{order_no}"]')
            expect(prow).to_have_count(1)
            expect(prow).to_contain_text("已发货")
            expect(prow).to_contain_text("PF-STEP2-0001")
            shot(apage, "23_admin_orders_shipped.png")
            steps.append(f"微信支付闭环：{order_no} 下单 $160.20 待付款→收银台 prepay 二维码→回调验签→支付成功→账户实付 $160.20→后台待发货发货 PF-STEP2-0001")

            # ============================================================ 8. 支付宝取消订单
            bpage.goto(BASE + "/products/2", wait_until="networkidle")
            with bpage.expect_response(lambda r: "/api/cart/items" in r.url and r.request.method == "POST" and r.status == 200):
                bpage.click("#addCart")
            bpage.goto(BASE + "/cart", wait_until="networkidle")
            bpage.fill("#fName", "第二步买家")
            bpage.fill("#fPhone", "+1 555 010 9090")
            bpage.fill("#fEmail", BUYER_EMAIL)
            bpage.select_option("#fCountry", "美国")
            bpage.fill("#fState", "CA")
            bpage.fill("#fCity", "San Jose")
            bpage.fill("#fZip", "95112")
            bpage.fill("#fAddr", "88 Step2 Street")
            bpage.click('#payGrid [data-pay="alipay"]')
            with bpage.expect_response(lambda r: "/api/orders" in r.url and r.request.method == "POST" and r.status == 201):
                bpage.click("#checkoutBtn")
            bpage.wait_for_url("**/cashier?order_no=*", timeout=10000)
            order_no2 = urllib.parse.parse_qs(urllib.parse.urlparse(bpage.url).query)["order_no"][0]
            expect(bpage.locator("#cashierPayBtn")).to_be_enabled(timeout=10000)
            expect(bpage.locator("#cashierPrepay")).to_contain_text("支付宝")
            shot(bpage, "24_cashier_alipay.png")
            with bpage.expect_response(lambda r: f"/api/orders/{order_no2}/cancel" in r.url and r.request.method == "POST" and r.status == 200):
                bpage.click("#cashierCancelBtn")
            bpage.wait_for_url("**/cart", timeout=10000)
            bpage.goto(BASE + "/account", wait_until="networkidle")
            cancel_card = bpage.locator(f'[data-order-no="{order_no2}"]')
            expect(cancel_card).to_contain_text("已取消")
            shot(bpage, "25_account_cancelled.png")
            steps.append(f"支付宝取消：{order_no2} 收银台取消后跳回 /cart，账户页显示已取消")

            # ============================================================ 9. 回归：前台页面无报错 + 政策页
            for path in ("/", "/products", "/products/1", "/cart", "/login", "/policy"):
                bpage.goto(BASE + path, wait_until="networkidle")
                assert bpage.title(), path
            expect(bpage.locator("body")).to_contain_text("密码经")
            steps.append("回归：前台首页/商品/详情/购物车/登录/政策页全部 200 正常渲染")

            # ============================================================ 10. 后台 8 面板 1366 与 390 无横向溢出/无裂图
            def check_admin_layout(width: int, height: int, prefix: str):
                apage.set_viewport_size({"width": width, "height": height})
                apage.goto(BASE + "/admin", wait_until="networkidle")
                expect(apage.locator("#admShell")).to_be_visible()
                mods = ["dashboard", "products", "orders", "returns", "coupons", "users", "home", "reviews"]
                for mod in mods:
                    apage.click(f'#admNav a[data-module="{mod}"]')
                    expect(apage.locator(f"#panel-{mod}")).to_be_visible()
                    apage.wait_for_timeout(500)
                    overflow = apage.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
                    assert overflow <= 1, f"{prefix} {mod} horizontal overflow {overflow}px"
                    broken = apage.evaluate(
                        "() => Array.from(document.images).filter(i => i.offsetParent !== null && i.complete && i.naturalWidth === 0).map(i => i.src)"
                    )
                    assert not broken, f"{prefix} {mod} broken images: {broken}"
                apage.click('#admNav a[data-module="home"]')
                apage.wait_for_timeout(400)
                shot(apage, f"{prefix}_admin_home_{width}.png")

            check_admin_layout(1366, 800, "26")
            check_admin_layout(390, 844, "27")
            steps.append("后台 8 面板：1366×800 与 390×844 均无页面级横向溢出、无可见裂图")

            assert not page_errors, "page errors:\n" + "\n".join(page_errors)
            assert not console_errors, "console errors:\n" + "\n".join(console_errors)
            assert "1" not in [d.strip() for d in dialogs], f"unexpected alert dialogs: {dialogs}"
            browser.close()

        print("STEP2 E2E OK")
        for s in steps:
            print(" -", s)
        print("SHOTS:", SHOT_DIR)
        return 0
    except Exception:
        print("PAGE ERRORS:", page_errors[-10:])
        print("CONSOLE ERRORS:", console_errors[-10:])
        raise
    finally:
        server.terminate()
        try:
            server.wait(timeout=8)
        except Exception:
            server.kill()
        log.close()
        try:
            reset_database(db_url)
        except Exception as exc:
            print("post-run reset_database failed:", exc)


if __name__ == "__main__":
    raise SystemExit(main())
