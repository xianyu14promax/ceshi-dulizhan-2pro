r"""商家后台端到端浏览器测试（Playwright + Edge，独立测试库 + 独立端口）。

Run: .\.venv\Scripts\python.exe tests\e2e_admin_browser.py
可选环境变量 PF_SHOT_DIR：截图输出目录（默认 test-artifacts/admin_shots）。
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 5078
BASE = f"http://127.0.0.1:{PORT}"
SHOT_DIR = Path(os.environ.get("PF_SHOT_DIR") or (ROOT / "test-artifacts" / "admin_shots"))
BUYER_EMAIL = "e2e.buyer@example.com"
BUYER_PWD = "buyer123"
KEEP_EMAIL = "keep.user@example.com"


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
    log_path = os.path.join(tmp.name, "server.log")
    log = open(log_path, "w", encoding="utf-8")
    server = subprocess.Popen(
        [sys.executable, "app.py"], cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT
    )
    page_errors: list[str] = []
    console_errors: list[str] = []
    steps: list[str] = []

    def shot(page, name: str) -> None:
        page.screenshot(path=str(SHOT_DIR / name), full_page=False)

    try:
        wait_health()
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=EDGE, headless=True, args=["--no-sandbox"])
            viewport = {"width": 1440, "height": 900}
            ctx = browser.new_context(viewport=viewport, locale="zh-CN", accept_downloads=True)
            page = ctx.new_page()
            page.set_default_timeout(9000)

            def watch(pg):
                def _console(msg):
                    if msg.type == "error" and "Failed to load resource" not in msg.text:
                        console_errors.append(f"{pg.url}: {msg.text}")
                pg.on("console", _console)
                pg.on("pageerror", lambda exc: page_errors.append(f"{pg.url}: {exc}"))
            watch(page)

            # 买家上下文（另开一个浏览器上下文，模拟前台消费者）
            bctx = browser.new_context(viewport=viewport, locale="zh-CN")
            bpage = bctx.new_page()
            bpage.set_default_timeout(9000)
            watch(bpage)

            def toast(text: str, timeout: int = 9000):
                expect(page.locator("#toast")).to_contain_text(text, timeout=timeout)

            def goto_module(mod: str):
                page.click(f'#admNav a[data-module="{mod}"]')
                expect(page.locator(f'#panel-{mod}')).to_be_visible()
                page.wait_for_timeout(350)

            def refresh_module():
                page.click("#admRefresh")
                toast("数据已刷新")
                page.wait_for_timeout(450)

            # ============================================================ 门禁
            page.goto(BASE + "/admin", wait_until="networkidle")
            expect(page.locator("#admGate")).to_be_visible()
            expect(page.locator("#admShell")).to_be_hidden()
            gate_html = page.locator("#admGate").inner_text()
            assert "PostgreSQL" in gate_html and "本机浏览器" not in gate_html, gate_html
            shot(page, "01_admin_gate.png")

            # 普通买家账号：注册后尝试登录后台 → 明确提示无权限
            code_resp = bctx.request.post(BASE + "/api/auth/send-code", data={
                "email": BUYER_EMAIL, "purpose": "register",
            })
            assert code_resp.status == 200, code_resp.text()
            r = bctx.request.post(BASE + "/api/auth/register", data={
                "name": "E2E 买家", "email": BUYER_EMAIL, "password": BUYER_PWD,
                "code": code_resp.json().get("devCode", ""),
            })
            assert r.status == 201, r.text()
            page.fill("#admAccount", BUYER_EMAIL)
            page.fill("#admPwd", BUYER_PWD)
            page.click("#admLoginBtn")
            expect(page.locator("#admLoginErr")).to_contain_text("普通买家账号")
            expect(page.locator("#admGate")).to_be_visible()
            steps.append("admin gate: 未登录只显示门禁；普通买家账号被拒并提示无后台权限")

            # 一键填入管理员并登录
            with page.expect_response(lambda r: "/api/admin/login" in r.url and r.request.method == "POST" and r.status == 200):
                page.click("#admQuickLogin")
            expect(page.locator("#admShell")).to_be_visible()
            expect(page.locator("#admGate")).to_be_hidden()
            toast("管理员登录成功")
            expect(page.locator("#panel-dashboard")).to_be_visible()
            steps.append("admin login: admin/123456 登录成功，进入数据看板")

            # ============================================================ 看板（空）
            expect(page.locator("#dashStats .adm-stat")).to_have_count(6)
            expect(page.locator("#dashStats")).to_contain_text("0 笔 / $0.00")
            expect(page.locator("#dashTodo .adm-todo-item")).to_have_count(4)
            expect(page.locator("#dashTodo")).to_contain_text("待发货订单")
            expect(page.locator("#dashTodo")).to_contain_text("库存预警")
            shot(page, "02_dashboard_empty.png")

            # ============================================================ 生成演示数据
            page.click("#admSeedBtn")
            expect(page.locator("#admModalTitle")).to_have_text("生成演示数据")
            page.click("#admConfirmOk")
            toast("已生成演示数据：24 笔订单、3 条售后")
            expect(page.locator("#dashStats")).to_contain_text("1000")
            expect(page.locator("#dashStats")).to_contain_text("9.5%")
            expect(page.locator("#dashStats")).to_contain_text("2.40%")
            expect(page.locator("#dashStats")).to_contain_text("52.0%")
            expect(page.locator("#dashTrend .adm-trend-col")).to_have_count(7)
            expect(page.locator("#dashFunnel .adm-funnel-row")).to_have_count(4)
            expect(page.locator("#dashOrders tbody tr")).to_have_count(5)
            expect(page.locator("#navBadgeOrders")).to_have_text("8")
            expect(page.locator("#navBadgeReturns")).to_have_text("2")
            expect(page.locator('#dashTodo [data-todo="ship"] .adm-todo-num')).to_have_text("8")
            expect(page.locator('#dashTodo [data-todo="returns"] .adm-todo-num')).to_have_text("2")
            shot(page, "03_dashboard_seeded.png")
            steps.append("dashboard: 生成演示数据 → UV 1000 / 加购率 9.5% / 转化率 2.40% / 弃购率 52.0%，漏斗 4 层、趋势 7 天、角标 8/2，待办条 待发货 8 / 待审核售后 2")

            # 待办卡片点击直达对应列表并带上筛选
            page.click('#dashTodo [data-todo="ship"]')
            expect(page.locator("#panel-orders")).to_be_visible()
            expect(page.locator("#orderTabs .adm-tab.active")).to_contain_text("待发货")
            expect(page.locator("#orderTable tr[data-order-row]")).to_have_count(8)
            page.click('#orderTabs [data-order-tab="all"]')  # 还原，后续用例按「全部」查订单
            goto_module("dashboard")
            page.click('#dashTodo [data-todo="returns"]')
            expect(page.locator("#panel-returns")).to_be_visible()
            expect(page.locator("#returnTabs .adm-tab.active")).to_contain_text("待审核")
            expect(page.locator("#returnTable tr[data-return-row]")).to_have_count(2)
            page.click('#returnTabs [data-return-tab="all"]')  # 还原，后续用例按「全部」查售后
            goto_module("dashboard")
            page.click('#dashTodo [data-todo="low"]')
            expect(page.locator("#panel-products")).to_be_visible()
            expect(page.locator("#prodStatus")).to_have_value("low")
            page.select_option("#prodStatus", "all")  # 还原默认筛选
            steps.append("todo: 待办条 4 张卡片（待发货/待审核售后/库存预警/待付款）点击直达对应模块并自动带上筛选")

            # ============================================================ 商品管理
            goto_module("products")
            expect(page.locator("#prodTable tbody tr")).to_have_count(10)
            expect(page.locator("#prodPager")).to_contain_text("共 29 件商品")

            # 下架 18 → 前台详情加购区消失、加购接口拒绝 → 重新上架
            page.fill("#prodKeyword", "18")
            page.wait_for_timeout(300)
            row18 = page.locator('#prodTable tr[data-product-id="18"]')
            expect(row18).to_be_visible()
            row18.locator("[data-prod-toggle]").click()
            toast("已下架，前台不再展示")
            expect(row18.locator("[data-prod-toggle]")).to_contain_text("已下架")
            r = bctx.request.post(BASE + "/api/cart/items", data={"product_id": 18, "variant": "", "qty": 1})
            assert r.status == 400 and "已下架" in r.json().get("error", ""), r.text()
            bpage.goto(BASE + "/products/1", wait_until="networkidle")
            assert bpage.locator('#addons [data-product-id="18"], [data-addon-id="18"]').count() == 0
            row18.locator("[data-prod-toggle]").click()
            toast("上架，前台恢复可购买")
            expect(row18.locator("[data-prod-toggle]")).to_contain_text("上架中")

            # 热门推荐：商品 18 默认不上首页 → 编辑弹窗勾选「设为首页热门推荐」→ 买家首页热销区出现；取消后消失
            page.locator('[data-prod-edit="18"]').click()
            expect(page.locator("#admModalTitle")).to_contain_text("编辑商品 · #18")
            expect(page.locator("#pmFeatured")).not_to_be_checked()
            page.check("#pmFeatured")
            shot(page, "14_admin_product_edit.png")
            page.click("#pmSave")
            toast("商品已保存，前台已同步生效")
            bpage.goto(BASE + "/", wait_until="networkidle")
            expect(bpage.locator("#productGrid")).to_contain_text("喂食器量杯勺")
            page.locator('[data-prod-edit="18"]').click()
            expect(page.locator("#pmFeatured")).to_be_checked()
            page.uncheck("#pmFeatured")
            page.click("#pmSave")
            toast("商品已保存，前台已同步生效")
            bpage.goto(BASE + "/", wait_until="networkidle")
            expect(bpage.locator("#productGrid")).not_to_contain_text("喂食器量杯勺")
            page.fill("#prodKeyword", "")
            page.wait_for_timeout(300)

            # 编辑商品 1：改价 + 改名 + 改库存
            default_name = page.evaluate("""async () => {
                const r = await fetch('/api/admin/products');
                const d = await r.json();
                return d.list.find(p => p.id === 1).name;
            }""")
            page.click('[data-prod-edit="1"]')
            expect(page.locator("#admModalTitle")).to_contain_text("编辑商品 · #1")
            page.fill("#pmName", "PurrFeeder 智能喂食器 E2E")
            page.fill("#pmPrice", "99")
            page.fill("#pmOrigin", "129")
            page.fill("#pmStock", "50")
            page.click("#pmSave")
            toast("商品已保存，前台已同步生效")
            row1 = page.locator('#prodTable tr[data-product-id="1"]')
            expect(row1).to_contain_text("$99.00")
            expect(row1).to_contain_text("50")
            bpage.goto(BASE + "/products/1", wait_until="networkidle")
            expect(bpage.locator("#productDetail")).to_contain_text("PurrFeeder 智能喂食器 E2E")
            expect(bpage.locator("#priceNow")).to_have_text("$99.00")
            expect(bpage.locator("#stockText")).to_contain_text("库存充足")

            # 编辑商品 17：库存 0 → 前台售罄 / 加购被拒 → 快速补货 +50
            page.fill("#prodKeyword", "17")
            page.wait_for_timeout(300)
            page.locator('[data-prod-edit="17"]').click()
            page.fill("#pmStock", "0")
            page.click("#pmSave")
            toast("商品已保存，前台已同步生效")
            expect(page.locator('#prodTable tr[data-product-id="17"]')).to_contain_text("售罄")
            bpage.goto(BASE + "/products/17", wait_until="networkidle")
            expect(bpage.locator("#addCart")).to_be_disabled()
            expect(bpage.locator("#addCart")).to_have_text("已售罄")
            shot(bpage, "04_storefront_soldout.png")
            r = bctx.request.post(BASE + "/api/cart/items", data={"product_id": 17, "variant": "", "qty": 1})
            assert r.status == 400 and "已售罄" in r.json().get("error", ""), r.text()
            page.click('[data-prod-restock="17"]')
            toast("补货 50 件")
            expect(page.locator('#prodTable tr[data-product-id="17"]')).to_contain_text("50")
            page.fill("#prodKeyword", "")
            page.wait_for_timeout(300)
            page.click("#prodRestockBtn")
            toast("恢复为默认库存")
            page.wait_for_timeout(500)
            # 恢复商品 1 为默认名称 / 89 / 109 / 120
            page.click('[data-prod-edit="1"]')
            page.fill("#pmName", default_name)
            page.fill("#pmPrice", "89")
            page.fill("#pmOrigin", "109")
            page.fill("#pmStock", "120")
            page.click("#pmSave")
            toast("商品已保存，前台已同步生效")
            expect(page.locator('#prodTable tr[data-product-id="1"]')).to_contain_text("$89.00")
            shot(page, "05_admin_products.png")
            steps.append("products: 改价/改名/库存与前台详情实时同步；设为/取消首页热门推荐后首页热销区同步；下架后前台加购区消失且加购被拒；售罄按钮禁用；+50 与默认补货生效")

            # ============================================================ 订单（真实前台下单 → 轮询自动出现）
            goto_module("orders")
            expect(page.locator("#orderTabs .adm-tab").nth(0)).to_contain_text("24")
            # 每页 10 条 + 表尾分页条：显示总数、当前区间与页码，不再一屏堆 24 行
            expect(page.locator("#orderTable tbody tr")).to_have_count(10)
            expect(page.locator("#orderSummary")).to_contain_text("共 24 笔订单")
            expect(page.locator("#orderSummary")).to_contain_text("第 1–10 条")
            expect(page.locator("#orderPager")).to_contain_text("第 1 / 3 页")
            # 零计数 Tab 置灰不可点；售后 Tab 独立分组并有口径说明
            expect(page.locator('#orderTabs [data-order-tab="unpaid"]')).to_be_disabled()
            expect(page.locator('#orderTabs [data-order-tab="aftersale"]')).to_have_attribute("title", re.compile("独立标记"))
            # 表头与买家列口径一致；商品逐条单行展示；金额右对齐
            expect(page.locator("#orderTable thead")).to_contain_text("收货人 / 买家邮箱")
            expect(page.locator("#orderTable thead")).to_contain_text("物流单号 / 物流公司")
            expect(page.locator("#orderTable tbody .adm-ord-item").first).to_be_visible()
            expect(page.locator("#orderTable tbody td.is-num").first).to_have_css("text-align", "right")
            # 第 1 页首行是最近下单（按下单时间倒序），且单号格式与物流公司一致
            first_row_text = page.locator("#orderTable tbody tr").first.inner_text()
            assert "SF" not in first_row_text or "顺丰国际" in first_row_text, first_row_text
            page.click('#orderPager [data-order-page="next"]')
            expect(page.locator("#orderSummary")).to_contain_text("第 11–20 条")
            expect(page.locator("#orderPager")).to_contain_text("第 2 / 3 页")
            page.click('#orderPager [data-order-page="prev"]')
            expect(page.locator("#orderSummary")).to_contain_text("第 1–10 条")

            r = bctx.request.post(BASE + "/api/cart/items", data={"product_id": 1, "variant": "深青绿 · 3L", "qty": 1})
            assert r.status == 200, r.text()
            r = bctx.request.post(BASE + "/api/cart/items", data={"product_id": 16, "variant": "加价购", "qty": 1})
            assert r.status == 200, r.text()
            r = bctx.request.post(BASE + "/api/cart/coupon", data={"code": "PURR10"})
            assert r.status == 200, r.text()
            assert abs(r.json()["cart"]["total"] - 106.20) < 0.01, r.text()
            r = bctx.request.post(BASE + "/api/orders", data={
                "fName": "E2E 买家", "fPhone": "+1 555 010 8888", "fEmail": BUYER_EMAIL,
                "fCountry": "美国", "fState": "CA", "fCity": "San Jose", "fZip": "95112",
                "fAddr": "88 E2E Street", "payment_method": "paypal",
            })
            assert r.status == 201, r.text()
            order_no = r.json()["order"]["order_no"]
            assert order_no.startswith("PF"), order_no
            pre = bctx.request.post(BASE + "/api/pay/prepay", data={"orderNo": order_no, "channel": "paypal"})
            assert pre.status == 200, pre.text()
            p = pre.json()
            pay = bctx.request.post(BASE + "/api/pay/notify", data={
                "prepay_id": p["prepayId"], "order_no": p["orderNo"], "amount": p["amount"],
                "channel": p["channel"], "timestamp": p["timestamp"], "sign": p["sign"],
                "trade_no": p["tradeNo"],
            })
            assert pay.status == 200, pay.text()
            assert pay.json()["firstPaid"] is True, pay.text()
            # 不点刷新，等 8 秒轮询自动出现
            row = page.locator(f'#orderTable tr[data-order-row="{order_no}"]')
            expect(row).to_have_count(1, timeout=13000)
            expect(row).to_contain_text("已下单")
            expect(row).to_contain_text("$106.20")
            steps.append("orders: 前台真实下单 $106.20（PURR10 9 折）→ 后台订单页不刷新 8 秒轮询自动出现")

            # 发货
            row.locator("[data-order-ship]").click()
            expect(page.locator("#admModalTitle")).to_contain_text("订单发货")
            expect(page.locator("#admModalBody")).to_contain_text("E2E 买家")
            expect(page.locator("#admModalBody")).to_contain_text("$106.20")
            page.fill("#shipNo", "PF-E2E-0001")
            page.select_option("#shipCarrier", "DHL")
            page.click("#shipOk")
            toast("订单已发货，物流单号 PF-E2E-0001")
            expect(row).to_contain_text("已发货")
            expect(row).to_contain_text("PF-E2E-0001")
            # 买家账户页同步物流
            bpage.goto(BASE + "/account", wait_until="networkidle")
            expect(bpage.locator("#ordersList")).to_contain_text(order_no)
            expect(bpage.locator("#ordersList")).to_contain_text("PF-E2E-0001")
            expect(bpage.locator("#ordersList")).to_contain_text("DHL")
            shot(bpage, "13_storefront_account_shipped.png")

            # 修改单号 → 不重复写日志
            row.locator("[data-order-ship-edit]").click()
            page.fill("#shipNo", "PF-E2E-0002")
            page.select_option("#shipCarrier", "FedEx")
            page.click("#shipOk")
            toast("物流单号已更新")
            row.locator("[data-order-detail]").click()
            expect(page.locator("#admModalTitle")).to_contain_text("订单详情")
            expect(page.locator("#admModalBody .adm-tl-item")).to_have_count(3)
            expect(page.locator("#admModalBody")).to_contain_text("PF-E2E-0002")
            shot(page, "06_admin_order_detail.png")
            page.click("#detailClose")

            # 推进 运输中 → 已签收
            row.locator('[data-order-advance][data-target="2"]').click()
            toast("已更新为「运输中」")
            expect(row).to_contain_text("运输中")
            row.locator('[data-order-advance][data-target="3"]').click()
            # 确认签收不可回退：先弹二次确认，再写入已签收
            expect(page.locator("#admModalTitle")).to_contain_text("确认签收订单")
            expect(page.locator("#admConfirmOk")).to_have_text("确认签收")
            page.wait_for_timeout(350)  # 等弹窗入场动画结束再截图
            shot(page, "06b_admin_order_sign_confirm.png")
            page.click("#admConfirmOk")
            toast("已更新为「已签收」")
            expect(row).to_contain_text("已签收")
            # 操作列不再出现含混的「已完成」灰字，只保留可点按钮，且详情按钮统一叫「查看详情」
            expect(row.locator(".adm-done-text")).to_have_count(0)
            expect(row.locator("[data-order-detail]")).to_have_text("查看详情")
            page.wait_for_timeout(300)  # 等列表重渲染稳定后再点详情，避免点到轮询重绘前的旧节点
            row.locator("[data-order-detail]").click()
            expect(page.locator("#admModalTitle")).to_contain_text("订单详情")
            expect(page.locator("#admModalBody")).to_contain_text(order_no)
            expect(page.locator("#admModalBody .adm-tl-item")).to_have_count(5, timeout=8000)
            page.click("#detailClose")
            bpage.goto(BASE + "/account", wait_until="networkidle")
            expect(bpage.locator("#ordersList")).to_contain_text("已签收")
            expect(bpage.locator("#ordersList")).to_contain_text("PF-E2E-0002")
            expect(bpage.locator("#ordersList")).to_contain_text("FedEx")

            # 导出 CSV
            with page.expect_download() as dl_info:
                page.click("#orderExportBtn")
            dl = dl_info.value
            assert re.search(r"PurrFeeder_订单_.*\.csv$", dl.suggested_filename), dl.suggested_filename
            dl.save_as(str(SHOT_DIR / "orders_export.csv"))
            toast("已导出 25 笔订单（CSV）")
            shot(page, "07_admin_orders.png")
            steps.append("orders: 发货(DHL/PF-E2E-0001) → 改单号(不重复写日志) → 运输中 → 已签收；前台账户页同步；CSV 导出 25 笔")

            # ============================================================ 售后：驳回 → 重新申请 → 通过 → 退款
            bpage.goto(BASE + "/account", wait_until="networkidle")
            bpage.select_option("#returnOrder", order_no)
            bpage.select_option("#returnType", "换货")
            bpage.fill("#returnReason", "E2E 申请换货，想换个颜色试试")
            with bpage.expect_response(lambda r: "/api/returns" in r.url and r.request.method == "POST" and r.status == 201):
                bpage.click("#returnSubmit")
            expect(bpage.locator("#returnsList")).to_contain_text("待审核")
            return_no_1 = bpage.locator("#returnsList .return-item").first.locator("b").inner_text().strip()
            assert return_no_1.startswith("RT"), return_no_1

            goto_module("returns")
            refresh_module()
            expect(page.locator("#returnTabs .adm-tab").nth(1)).to_contain_text("3")  # 待审核：2 演示 + 1 新
            rrow = page.locator(f'#returnTable tr[data-return-row="{return_no_1}"]')
            expect(rrow).to_be_visible()
            expect(rrow).to_contain_text("待审核")
            rrow.locator("[data-return-reject]").click()
            expect(page.locator("#admModalTitle")).to_contain_text("驳回售后申请")
            page.fill("#returnNote", "E2E 驳回：配件外观完好，不支持换色")
            page.click("#returnConfirm")
            toast("已驳回售后申请")
            expect(rrow).to_contain_text("已驳回")
            bpage.reload(wait_until="networkidle")
            expect(bpage.locator("#returnsList")).to_contain_text("已驳回")
            expect(bpage.locator("#returnsList")).to_contain_text("E2E 驳回：配件外观完好，不支持换色")
            expect(bpage.locator("#ordersList")).to_contain_text("售后：已驳回")
            steps.append("returns: 买家提交售后 → 后台驳回（必填备注）→ 前台账户页显示已驳回与审核备注")

            # 重新申请 → 通过（默认备注）
            bpage.select_option("#returnOrder", order_no)
            bpage.select_option("#returnType", "退货")
            bpage.fill("#returnReason", "E2E 再申请退货，机器不适合家里猫咪")
            with bpage.expect_response(lambda r: "/api/returns" in r.url and r.request.method == "POST" and r.status == 201):
                bpage.click("#returnSubmit")
            bpage.wait_for_timeout(400)
            return_no_2 = bpage.locator("#returnsList .return-item").first.locator("b").inner_text().strip()
            assert return_no_2 != return_no_1, (return_no_1, return_no_2)

            refresh_module()
            rrow2 = page.locator(f'#returnTable tr[data-return-row="{return_no_2}"]')
            expect(rrow2).to_be_visible()
            rrow2.locator("[data-return-approve]").click()
            expect(page.locator("#admModalTitle")).to_contain_text("通过售后申请")
            note_val = page.locator("#returnNote").input_value()
            assert "5–7 个工作日" in note_val and "$106.20" in note_val, note_val
            page.click("#returnConfirm")
            toast("已通过售后申请")
            expect(rrow2).to_contain_text("已通过（退款处理中）")
            shot(page, "08_admin_returns.png")
            bpage.reload(wait_until="networkidle")
            expect(bpage.locator("#returnsList")).to_contain_text("已通过（退款处理中）")
            expect(bpage.locator("#returnsList")).to_contain_text("5–7 个工作日")
            expect(bpage.locator("#ordersList")).to_contain_text("售后：已通过（退款处理中）")

            # 确认退款完成
            rrow2.locator("[data-return-refund]").click()
            expect(page.locator("#admModalTitle")).to_have_text("确认退款完成")
            page.click("#admConfirmOk")
            toast("已标记退款完成，关联订单同步为「已退款」")
            expect(rrow2).to_contain_text("已退款")
            bpage.reload(wait_until="networkidle")
            expect(bpage.locator("#returnsList")).to_contain_text("已退款")
            expect(bpage.locator("#ordersList")).to_contain_text("已退款")
            shot(bpage, "09_storefront_account_refunded.png")

            goto_module("orders")
            page.click('#orderTabs [data-order-tab="aftersale"]')
            expect(page.locator("#orderTable tbody tr")).to_have_count(4)  # 3 演示 + 1 已退款
            row = page.locator(f'#orderTable tr[data-order-row="{order_no}"]')
            expect(row).to_contain_text("已退款")
            # 已退款状态由状态徽标表达，操作列只保留「查看详情」，不再重复写一遍灰字
            expect(row.locator(".adm-done-text")).to_have_count(0)
            expect(row.locator("[data-order-detail]")).to_have_text("查看详情")
            row.locator("[data-order-detail]").click()
            expect(page.locator("#admModalBody")).to_contain_text("已退款")
            expect(page.locator("#admModalBody")).to_contain_text("已驳回")
            expect(page.locator("#admModalBody")).to_contain_text("已退款")
            page.click("#detailClose")
            steps.append("returns: 驳回后可重新申请 → 通过（默认备注含实付金额）→ 确认退款 → 订单/前台同步已退款，履约状态保留已签收")

            # ============================================================ 优惠码
            goto_module("coupons")
            expect(page.locator("#couponTable tbody tr")).to_have_count(2)
            expect(page.locator("#couponTable")).to_contain_text("PURR10")
            page.click("#couponNewBtn")
            page.fill("#cmCode", "vip 50")
            page.fill("#cmValue", "50")
            page.fill("#cmMin", "100")
            page.fill("#cmMax", "2")
            page.fill("#cmExpire", "2099-12-31")
            page.click("#cmSave")
            toast("优惠码「VIP50」已创建")
            vip_row = page.locator('#couponTable tr[data-coupon-code="VIP50"]')
            expect(vip_row).to_be_visible()
            expect(vip_row).to_contain_text("打 5 折（优惠 50%）")
            expect(vip_row).to_contain_text("满 $100.00 可用")
            expect(vip_row).to_contain_text("0 / 2")
            expect(vip_row).to_contain_text("2099-12-31")

            # 重复编码
            page.click("#couponNewBtn")
            page.fill("#cmCode", "VIP50")
            page.fill("#cmValue", "10")
            page.click("#cmSave")
            expect(page.locator("#cmErr")).to_contain_text("已存在")
            page.click("#cmCancel")

            # 停用 → 前台提示已停用 → 启用
            vip_row.locator("[data-coupon-toggle]").click()
            toast("已停用")
            expect(vip_row).to_contain_text("已停用")
            r = bctx.request.post(BASE + "/api/cart/items", data={"product_id": 1, "variant": "深青绿 · 3L", "qty": 1})
            r = bctx.request.post(BASE + "/api/cart/coupon", data={"code": "VIP50"})
            assert r.status == 400 and "停用" in r.json().get("error", ""), r.text()
            vip_row.locator("[data-coupon-toggle]").click()
            toast("已启用")
            # 门槛不足 → 加购到 100 以上可用
            r = bctx.request.post(BASE + "/api/cart/coupon", data={"code": "VIP50"})
            assert r.status == 400 and "还差" in r.json().get("error", ""), r.text()
            r = bctx.request.post(BASE + "/api/cart/items", data={"product_id": 16, "variant": "加价购", "qty": 1})
            r = bctx.request.post(BASE + "/api/cart/coupon", data={"code": "VIP50"})
            assert r.status == 200, r.text()
            cart_total = r.json()["cart"]["total"]
            assert abs(cart_total - 59.0) < 0.01, r.text()  # (89+29)*50% = 59
            # 编辑：改名 / 改立减
            vip_row.locator("[data-coupon-edit]").click()
            expect(page.locator("#admModalTitle")).to_contain_text("编辑优惠码 - VIP50")
            page.fill("#cmValue", "30")
            page.uncheck("#cmEnabled")
            page.click("#cmSave")
            toast("优惠码「VIP50」已保存")
            expect(page.locator("#couponTable")).to_contain_text("打 7 折（优惠 30%）")
            # 删除
            page.locator('#couponTable tr[data-coupon-code="VIP50"] [data-coupon-delete]').click()
            expect(page.locator("#admModalTitle")).to_contain_text("删除优惠码「VIP50」")
            page.click("#admConfirmOk")
            toast("优惠码「VIP50」已删除")
            expect(page.locator("#couponTable tbody tr")).to_have_count(2)
            r = bctx.request.post(BASE + "/api/cart/coupon", data={"code": "VIP50"})
            assert r.status == 400 and "无效" in r.json().get("error", ""), r.text()
            shot(page, "10_admin_coupons.png")
            steps.append("coupons: 新建 VIP50（去空格转大写）→ 重复编码拦截 → 停用/启用联动前台 → 门槛提示 → 编辑 → 删除后前台无效")

            # ============================================================ 用户与订阅
            goto_module("users")
            expect(page.locator("#userTable")).to_contain_text(BUYER_EMAIL)
            urow = page.locator(f'#userTable tr[data-user-email="{BUYER_EMAIL}"]')
            expect(urow).to_contain_text("1")  # 1 笔订单
            expect(urow).to_contain_text("$0.00")  # 已退款订单不计入累计实付

            # 重置密码
            urow.locator("[data-user-reset]").click()
            expect(page.locator("#admModalTitle")).to_contain_text("重置密码")
            page.fill("#rpNew", "newpwd456")
            page.fill("#rpNew2", "newpwd456")
            page.click("#rpSave")
            toast("密码已重置")
            r = bctx.request.post(BASE + "/api/auth/logout", data={})
            r_old = bctx.request.post(BASE + "/api/auth/login", data={"account": BUYER_EMAIL, "password": BUYER_PWD})
            assert r_old.status == 401, r_old.text()
            r_new = bctx.request.post(BASE + "/api/auth/login", data={"account": BUYER_EMAIL, "password": "newpwd456"})
            assert r_new.status == 200, r_new.text()

            # 禁用账号 → 无法登录（403）→ 启用后恢复
            urow.locator("[data-user-toggle]").click()
            expect(page.locator("#admModalTitle")).to_have_text("禁用账号")
            page.click("#admConfirmOk")
            toast("账号已禁用，该用户将无法登录")
            expect(urow).to_contain_text("已禁用")
            r = bctx.request.post(BASE + "/api/auth/logout", data={})
            r_dis = bctx.request.post(BASE + "/api/auth/login", data={"account": BUYER_EMAIL, "password": "newpwd456"})
            assert r_dis.status == 403 and "禁用" in r_dis.json().get("error", ""), r_dis.text()
            urow.locator("[data-user-toggle]").click()
            expect(page.locator("#admModalTitle")).to_have_text("启用账号")
            page.click("#admConfirmOk")
            toast("账号已启用，可正常登录")
            expect(urow).to_contain_text("正常")
            r_ok = bctx.request.post(BASE + "/api/auth/login", data={"account": BUYER_EMAIL, "password": "newpwd456"})
            assert r_ok.status == 200, r_ok.text()

            # 订阅：手动添加 / 重复 / 复制 / 移除
            page.fill("#subEmailInput", "not-an-email")
            page.click("#subAddBtn")
            toast("请输入有效的邮箱地址")
            page.fill("#subEmailInput", "keep.sub@example.com")
            page.click("#subAddBtn")
            toast("已添加订阅邮箱：keep.sub@example.com")
            expect(page.locator("#subTable")).to_contain_text("keep.sub@example.com")
            page.fill("#subEmailInput", "keep.sub@example.com")
            page.click("#subAddBtn")
            toast("已在订阅名单中")
            page.fill("#subEmailInput", "")
            page.click("#subCopyBtn")
            page.wait_for_timeout(600)
            if page.locator("#copyFallback").count() > 0:
                assert "keep.sub@example.com" in page.locator("#copyFallback").input_value()
                page.click("#copyClose")
            else:
                toast("已复制")
            srow = page.locator('#subTable tr[data-sub-email="keep.sub@example.com"]')
            expect(srow).to_contain_text("订阅中")
            srow.locator("[data-sub-remove]").click()
            toast("已将该邮箱标记为退订")
            expect(srow).to_contain_text("已退订")
            # 再加回一个，留给「重置业务数据」验证订阅保留
            page.fill("#subEmailInput", "keep.sub@example.com")
            page.click("#subAddBtn")
            toast("已添加订阅邮箱：keep.sub@example.com")

            # 删除买家账号：历史订单保留
            urow.locator("[data-user-delete]").click()
            expect(page.locator("#admModalTitle")).to_have_text("删除账号")
            page.click("#admConfirmOk")
            toast("账号已删除（历史订单保留）")
            expect(page.locator("#userTable")).not_to_contain_text(BUYER_EMAIL)
            shot(page, "11_admin_users.png")
            goto_module("orders")
            page.click('#orderTabs [data-order-tab="all"]')
            page.fill("#orderKeyword", order_no)
            page.wait_for_timeout(600)
            expect(page.locator(f'#orderTable tr[data-order-row="{order_no}"]')).to_be_visible()
            page.fill("#orderKeyword", "")
            page.wait_for_timeout(600)
            steps.append("users: 累计订单/实付展示、重置密码（旧失效新可用）、禁用后登录被拒/启用恢复、订阅添加/去重/复制/退订、删除账号保留历史订单")

            # 再注册一个保留账号，验证重置业务数据后仍存在
            code_resp = bctx.request.post(BASE + "/api/auth/send-code", data={
                "email": KEEP_EMAIL, "purpose": "register",
            })
            assert code_resp.status == 200, code_resp.text()
            r = bctx.request.post(BASE + "/api/auth/register", data={
                "name": "保留用户", "email": KEEP_EMAIL, "password": "keep12345",
                "code": code_resp.json().get("devCode", ""),
            })
            assert r.status == 201, r.text()
            goto_module("users")
            expect(page.locator("#userTable")).to_contain_text(KEEP_EMAIL)

            # ============================================================ 重置业务数据
            page.click("#admDemoMore > summary")  # 先展开「演示工具」下拉菜单
            page.click("#admResetBtn")
            expect(page.locator("#admModalTitle")).to_have_text("重置业务数据")
            expect(page.locator("#admModalBody")).to_contain_text("保留注册用户账号")
            page.click("#admConfirmOk")
            toast("业务数据已重置为初始状态")
            expect(page.locator("#admShell")).to_be_visible()
            expect(page.locator("#panel-dashboard")).to_be_visible()
            expect(page.locator("#dashStats")).to_contain_text("0 笔 / $0.00")
            expect(page.locator("#navBadgeOrders")).to_be_hidden()
            expect(page.locator("#navBadgeReturns")).to_be_hidden()
            shot(page, "12_dashboard_after_reset.png")

            goto_module("users")
            expect(page.locator("#userTable")).to_contain_text(KEEP_EMAIL)
            expect(page.locator("#userTable")).not_to_contain_text(BUYER_EMAIL)
            expect(page.locator("#subTable")).to_contain_text("keep.sub@example.com")
            expect(page.locator('#subTable tr[data-sub-email="keep.sub@example.com"]')).to_contain_text("订阅中")
            goto_module("coupons")
            expect(page.locator("#couponTable tbody tr")).to_have_count(2)
            goto_module("products")
            expect(page.locator('#prodTable tr[data-product-id="1"]')).to_contain_text("$89.00")
            expect(page.locator('#prodTable tr[data-product-id="1"]')).to_contain_text("120")
            page.fill("#prodKeyword", "18")
            page.wait_for_timeout(300)
            expect(page.locator('#prodTable tr[data-product-id="18"] [data-prod-toggle]')).to_contain_text("上架中")
            page.fill("#prodKeyword", "")
            page.wait_for_timeout(300)
            refresh_module()
            expect(page.locator("#admShell")).to_be_visible()  # 管理员登录态保留
            steps.append("reset: 重置业务数据清空订单/售后/事件并恢复商品与优惠码，同时保留账号、订阅与管理员登录状态")

            # ============================================================ 退出后台
            page.click("#admLogout")
            toast("已退出后台")
            expect(page.locator("#admGate")).to_be_visible()
            expect(page.locator("#admShell")).to_be_hidden()
            steps.append("logout: 退出后台回到门禁")

            bctx.close()
            browser.close()

        if page_errors or console_errors:
            print("JS PAGE ERRORS:", page_errors)
            print("JS CONSOLE ERRORS:", console_errors)
            return 1
        print("ADMIN E2E OK")
        for s in steps:
            print(" -", s)
        return 0
    except Exception:
        print("ADMIN E2E FAILED")
        print("server log tail:")
        log.flush()
        tail = Path(log_path).read_text(encoding="utf-8", errors="replace").splitlines()[-25:]
        print("\n".join(tail))
        if page_errors:
            print("JS PAGE ERRORS:", page_errors)
        if console_errors:
            print("JS CONSOLE ERRORS:", console_errors)
        raise
    finally:
        try:
            server.terminate()
            server.wait(timeout=5)
        except Exception:
            server.kill()
        log.close()
        try:
            tmp.cleanup()
        except OSError:
            pass  # Windows 上子进程释放 server.log 句柄可能慢半拍，临时目录清理失败不影响测试结论


if __name__ == "__main__":
    raise SystemExit(main())