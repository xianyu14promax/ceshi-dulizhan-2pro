"""英文前台 + PayPal 收银台真实浏览器 E2E（独立测试库 purrfeeder_i18n_test）。"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 5099
BASE = f"http://127.0.0.1:{PORT}"
TEST_DB = "purrfeeder_i18n_test"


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
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from tests.pg_support import reset_database
    from tools.local_pg import ensure_local_postgres

    ensure_local_postgres()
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
    try:
        wait_health()
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=EDGE, headless=True, args=["--no-sandbox"])
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="en-US")
            page = ctx.new_page()
            page.on("pageerror", lambda exc: page_errors.append(f"{page.url}: {exc}"))

            # 1. /products?lang=en → 进入商品 1
            page.goto(BASE + "/products?lang=en", wait_until="networkidle")
            expect(page.locator('article[data-product-id="1"] a.card-title')).to_be_visible()
            page.locator('article[data-product-id="1"] a.card-title').click()
            page.wait_for_url(re.compile(r".*/products/1(\?.*)?$"))
            page.wait_for_load_state("networkidle")

            # 2. 选颜色 + 尺寸后加购
            colors = page.locator(".opt-color")
            sizes = page.locator(".opt-size")
            expect(colors.first).to_be_visible()
            expect(sizes.first).to_be_visible()
            colors.last.click()
            sizes.last.click()
            with page.expect_response(lambda r: "/api/cart/items" in r.url and r.request.method == "POST" and r.status == 200):
                page.click("#addCart")

            # 3. 直连测试数据库验证 variant 仍是合法中文 label
            with psycopg.connect(db_url, row_factory=dict_row) as conn:
                row = conn.execute(
                    """SELECT ci.variant FROM cart_items ci
                       JOIN carts c ON c.id = ci.cart_id
                       WHERE ci.product_id = 1 ORDER BY ci.id DESC LIMIT 1"""
                ).fetchone()
                labels = {
                    r["label"] for r in conn.execute(
                        "SELECT label FROM product_variants WHERE product_id = 1"
                    ).fetchall()
                }
            assert row is not None, "cart_items 中没有商品 1"
            variant = row["variant"]
            assert variant in labels, f"variant {variant!r} 不在合法中文 label 集合 {labels}"

            # 4. /cart?lang=en 填地址选 PayPal 去结算
            page.goto(BASE + "/cart?lang=en", wait_until="networkidle")
            page.fill("#fName", "Test Buyer")
            page.fill("#fPhone", "+1 555 010 2233")
            page.fill("#fEmail", "e2e@example.com")
            assert page.locator("#fCountry option").first.get_attribute("value") == "美国"
            page.select_option("#fCountry", index=0)
            page.fill("#fState", "CA")
            page.fill("#fCity", "San Jose")
            page.fill("#fZip", "95112")
            page.fill("#fAddr", "123 Cat Street")
            page.click('[data-pay="paypal"]')
            with page.expect_response(lambda r: "/api/orders" in r.url and r.request.method == "POST" and r.status == 201):
                page.click("#checkoutBtn")
            page.wait_for_url(re.compile(r".*/cashier\?order_no=.*"))

            # 5. 收银台显示 PayPal，点支付确认直到成功框可见
            expect(page.locator("#cashierCard")).to_have_attribute("data-channel", "paypal")
            expect(page.locator("#cashierPage")).to_contain_text("PayPal")
            expect(page.locator("#cashierPayBtn")).to_be_enabled()
            page.click("#cashierPayBtn")
            expect(page.locator("#cashierPaidBox")).to_be_visible(timeout=15000)

            assert not page_errors, page_errors
            browser.close()
        print("I18N CASHIER E2E OK", {"variant": variant})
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