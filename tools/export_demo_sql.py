"""导出可以直接交给老师的数据库脚本：database/purrfeeder_init.sql

做法：
  1. 新建临时库 purrfeeder_demo，用应用自己的 create_app() 建表 + 写入基础种子数据；
  2. 对行数不足 5 条的表补足演示/测试数据（外键、金额、状态与页面逻辑保持一致）；
  3. 用 pg_dump --inserts 导出「建表 + 索引 + 全部测试数据」到一个 .sql 文件；
  4. 把 .sql 还原到另一个全新库 purrfeeder_sqlcheck，逐表统计行数（要求每表 ≥ 5 条），
     并用 Flask 测试客户端冒烟访问页面与 AJAX 接口，最后清理两个临时库。

Run: .\\.venv\\Scripts\\python.exe tools\\export_demo_sql.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import psycopg
from werkzeug.security import generate_password_hash

from tools.local_pg import HOST, PORT, USER, _exe, ensure_local_postgres

DEMO_DB = "purrfeeder_demo"
CHECK_DB = "purrfeeder_sqlcheck"
OUT_FILE = ROOT / "database" / "purrfeeder_init.sql"
MIN_ROWS = 5


def db_url(name: str) -> str:
    return f"postgresql://{USER}@{HOST}:{PORT}/{name}"


def recreate_db(admin, name: str) -> None:
    admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    admin.execute(f'CREATE DATABASE "{name}"')




def top_up_demo_data(conn: psycopg.Connection) -> None:
    """为不足 5 条的表补充演示测试数据（幂等：只在需要时插入）。"""
    conn.autocommit = False

    def count(table: str) -> int:
        return conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]

    # 1) categories：补充 2 个分类（共 5）
    if count("categories") < MIN_ROWS:
        for slug, name, name_en, order in [
            ("cat-health", "宠物保健", "Pet Health", 4),
            ("cat-toys", "宠物玩具", "Pet Toys", 5),
        ]:
            conn.execute(
                "INSERT INTO categories(slug, name, name_en, sort_order) VALUES (%s,%s,%s,%s) ON CONFLICT (slug) DO NOTHING",
                (slug, name, name_en, order),
            )

    # 2) banners：复用现有主图，再补 4 条未启用的活动素材（共 5）
    banner_img = conn.execute("SELECT image FROM banners ORDER BY id LIMIT 1").fetchone()
    img = banner_img[0] if banner_img else "images/home-hero.jpg"
    extra_banners = [
        ("双十二囤粮季", "主粮 + 配件满减，多宠家庭一次备齐", "December Stock-up Sale", "Save more on food and accessories for multi-pet homes", 2),
        ("新客首单立减", "注册即领新人优惠券", "New Member Offer", "Sign up to claim your first-order coupon", 3),
        ("海外仓直发", "北美海外仓 2–3 个工作日送达", "Ships from Our Overseas Warehouse", "Arrives in 2–3 business days", 4),
        ("旧机换新计划", "老用户以旧换新享额外补贴", "Trade-in Program", "Extra credit for returning users", 5),
    ]
    if count("banners") < MIN_ROWS:
        for title, sub, title_en, sub_en, order in extra_banners[: MIN_ROWS - count("banners")]:
            conn.execute(
                """INSERT INTO banners(title, subtitle, title_en, subtitle_en, image, link_url, sort_order, enabled)
                   VALUES (%s,%s,%s,%s,%s,'/products',%s,0)""",
                (title, sub, title_en, sub_en, img, order),
            )

    # 3) coupons：补充 3 张未启用/过期优惠券（共 5）
    if count("coupons") < MIN_ROWS:
        extra_coupons = [
            ("WELCOME15", "percent", 15, "新人首单 85 折", 50, 0, 0, "2026-12-31"),
            ("FEST30", "fixed", 30, "年终大促满 $200 减 $30", 200, 0, 0, "2026-12-31"),
            ("OLDBIRD5", "fixed", 5, "历史活动券（已停用）", 0, 0, 0, "2026-06-30"),
        ]
        for code, typ, val, label, min_sub, active, max_uses, expires in extra_coupons[: MIN_ROWS - count("coupons")]:
            conn.execute(
                """INSERT INTO coupons(code, type, value, label, min_subtotal, active, max_uses, used_count, expires_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,0,%s) ON CONFLICT (code) DO NOTHING""",
                (code, typ, val, label, min_sub, active, max_uses, expires),
            )

    # 4) users：补 4 个演示买家（共 5，含 admin）
    buyers = [
        ("buyer_lin", "林小雨", "buyer.lin@demo.purrfeeder.local"),
        ("buyer_chen", "陈一鸣", "buyer.chen@demo.purrfeeder.local"),
        ("buyer_wang", "王可可", "buyer.wang@demo.purrfeeder.local"),
        ("buyer_zhao", "赵大宝", "buyer.zhao@demo.purrfeeder.local"),
    ]
    if count("users") < MIN_ROWS:
        pw_hash = generate_password_hash("123456")
        for username, name, email in buyers[: MIN_ROWS - count("users")]:
            conn.execute(
                """INSERT INTO users(username, name, email, password_hash, is_admin, status)
                   VALUES (%s,%s,%s,%s,0,'active') ON CONFLICT (username) DO NOTHING""",
                (username, name, email, pw_hash),
            )

    users = conn.execute("SELECT id, username, name, email FROM users ORDER BY id").fetchall()
    user_ids = [u[0] for u in users]
    buyers_only = [u for u in users if u[1].startswith("buyer_")]

    # 5) user_prefs：每个用户一条偏好（≥5）
    if count("user_prefs") < MIN_ROWS:
        for uid, *_ in users:
            conn.execute(
                """INSERT INTO user_prefs(user_id, privacy_mode, pay_pref, cookie_choice, lang)
                   VALUES (%s, 1, 'paypal', 'all', 'zh') ON CONFLICT (user_id) DO NOTHING""",
                (uid,),
            )

    # 6) addresses：每个用户一条收货地址（≥5，user_id 唯一）
    addr_samples = [
        ("林小雨", "+1 555 010 1001", "buyer.lin@demo.purrfeeder.local", "美国", "CA", "San Jose", "95112", "128 Spring St, Apt 4"),
        ("陈一鸣", "+1 555 010 1002", "buyer.chen@demo.purrfeeder.local", "美国", "NY", "New York", "10001", "55 West 21st St"),
        ("王可可", "+1 555 010 1003", "buyer.wang@demo.purrfeeder.local", "加拿大", "ON", "Toronto", "M5V 2T6", "301 King St W"),
        ("赵大宝", "+1 555 010 1004", "buyer.zhao@demo.purrfeeder.local", "美国", "TX", "Austin", "73301", "900 Congress Ave"),
        ("系统管理员", "+1 555 010 1000", "admin@purrfeeder.com", "美国", "CA", "San Francisco", "94105", "1 Market St"),
    ]
    if count("addresses") < MIN_ROWS:
        for idx, uid in enumerate(user_ids[:MIN_ROWS]):
            name, phone, email, country, state, city, zipc, addr = addr_samples[idx % len(addr_samples)]
            conn.execute(
                """INSERT INTO addresses(user_id, name, phone, email, country, state, city, zip, address)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (user_id) DO NOTHING""",
                (uid, name, phone, email, country, state, city, zipc, addr),
            )

    # 7) subscriptions：邮件订阅（≥5）
    if count("subscriptions") < MIN_ROWS:
        emails = [b[2] for b in buyers] + ["newsletter.fan@example.com"]
        for email in emails[: MIN_ROWS - count("subscriptions")]:
            conn.execute(
                "INSERT INTO subscriptions(email, user_id, active) VALUES (%s, NULL, 1) ON CONFLICT (email) DO NOTHING",
                (email,),
            )

    # 8) carts + 9) cart_items：4 个买家购物车 + 1 个游客购物车，每车 1 件商品
    if count("carts") < MIN_ROWS:
        for uid in user_ids:
            conn.execute("INSERT INTO carts(user_id) VALUES (%s) ON CONFLICT (user_id) DO NOTHING", (uid,))
        conn.execute("INSERT INTO carts(session_key) VALUES ('demo-guest-cart-session') ON CONFLICT (session_key) DO NOTHING")
    carts = conn.execute("SELECT id FROM carts ORDER BY id LIMIT 5").fetchall()
    if count("cart_items") < MIN_ROWS:
        samples = [(1, "深青绿 · 3L", 1), (2, "", 2), (3, "", 1), (4, "", 1), (1, "象牙白 · 3L", 1)]
        for idx, (cid,) in enumerate(carts):
            pid, variant, qty = samples[idx % len(samples)]
            exists = conn.execute(
                "SELECT 1 FROM product_variants WHERE product_id=%s AND (label=%s OR label='') LIMIT 1", (pid, variant)
            ).fetchone()
            if pid != 1 and not exists:
                pid = 1
            conn.execute(
                """INSERT INTO cart_items(cart_id, product_id, variant, qty) VALUES (%s,%s,%s,%s)
                   ON CONFLICT (cart_id, product_id, variant) DO NOTHING""",
                (cid, pid, variant, qty),
            )

    # 10) orders + 11) order_items：6 笔演示订单（覆盖 已下单/已发货/运输中/已签收/已取消 与三种支付渠道）
    order_statuses = [
        ("PF20261220-001", "paid", "已签收", 3, "wechat", "微信支付", "DHL", "PFTRK20261220001", "2026-12-20 09:15:00"),
        ("PF20261221-001", "paid", "已发货", 1, "alipay", "支付宝支付", "UPS", "PFTRK20261221001", "2026-12-21 14:30:00"),
        ("PF20261222-001", "paid", "已下单", 0, "paypal", "PayPal", "", "", "2026-12-22 11:05:00"),
        ("PF20261223-001", "paid", "运输中", 2, "wechat", "微信支付", "FedEx", "PFTRK20261223001", "2026-12-23 16:40:00"),
        ("PF20261224-001", "unpaid", "已取消", 0, "alipay", "支付宝支付", "", "", "2026-12-24 10:20:00"),
        ("PF20261226-001", "paid", "已发货", 1, "wechat", "微信支付", "USPS", "PFTRK20261226001", "2026-12-26 08:50:00"),
    ]
    if count("orders") < MIN_ROWS:
        prod = conn.execute("SELECT id, name, price, img FROM products WHERE id = 1").fetchone()
        p_name, p_price, p_img = (prod[1], float(prod[2]), prod[3]) if prod else ("PurrFeeder 智能喂食器 标准款", 89.0, "images/pf-main.jpg")
        need = len(order_statuses)  # 6 笔全部写入，保证后续售后表也能补满 5 条
        for idx, (ono, pay, status, sidx, channel, pay_name, carrier, track, created) in enumerate(order_statuses[:need]):
            user = buyers_only[idx % len(buyers_only)] if buyers_only else None
            conn.execute(
                """INSERT INTO orders(order_no, user_id, session_key, email, name, phone, country, state, city, zip, address,
                       payment_method, payment_name, subtotal, discount, shipping, total, status, status_index,
                       tracking_no, shipping_carrier, status_logs_json, pay_status, pay_channel, paid_at, created_at)
                   VALUES (%s,%s,'',%s,%s,'+1 555 010 2000','美国','CA','San Jose','95112','128 Spring St',%s,%s,%s,0,0,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    ono, user[0] if user else None, user[3] if user else "guest@example.com", user[2] if user else "演示买家",
                    channel, pay_name, p_price, p_price, status, sidx, track, carrier,
                    json.dumps([{"status": status, "time": created}], ensure_ascii=False),
                    pay, channel, created if pay == "paid" else "", created,
                ),
            )
            oid = conn.execute("SELECT id FROM orders WHERE order_no=%s", (ono,)).fetchone()[0]
            conn.execute(
                "INSERT INTO order_items(order_id, product_id, name, variant, price, qty, img) VALUES (%s,1,%s,'深青绿 · 3L',%s,1,%s)",
                (oid, p_name, p_price, p_img),
            )

    # 12) returns：补充到 5 条（退货/换货/保修）
    if count("returns") < MIN_ROWS:
        paid_orders = conn.execute(
            "SELECT id, user_id FROM orders WHERE pay_status='paid' ORDER BY id LIMIT 6"
        ).fetchall()
        existing = conn.execute("SELECT order_id, return_no FROM returns").fetchall()
        used_order_ids = {r[0] for r in existing}
        seq = 1
        for oid, uid in paid_orders:
            if count("returns") >= MIN_ROWS:
                break
            if oid in used_order_ids:
                continue
            rtype, status, reason = [("退货", "待审核", "尺寸不合适，申请退货"), ("换货", "已通过", "配件有划痕，申请换货"), ("保修", "已退款", "使用一个月后不出粮，协商退款"), ("退货", "已驳回", "超出 30 天无理由退货期限"), ("换货", "待审核", "颜色与下单不一致，申请换货")][(seq - 1) % 5]
            conn.execute(
                """INSERT INTO returns(return_no, user_id, order_id, type, reason, status)
                   VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (return_no) DO NOTHING""",
                (f"RT20261225-{seq:03d}", uid, oid, rtype, reason, status),
            )
            seq += 1

    # 13) verification_codes：5 条已使用/已过期的验证码样例
    if count("verification_codes") < MIN_ROWS:
        now_ms = int(time.time() * 1000)
        samples = [
            ("buyer.lin@demo.purrfeeder.local", "email", "register", "482913", 1),
            ("buyer.chen@demo.purrfeeder.local", "email", "register", "735106", 1),
            ("buyer.wang@demo.purrfeeder.local", "email", "reset", "902451", 1),
            ("buyer.zhao@demo.purrfeeder.local", "email", "login", "114820", 1),
            ("+1 555 010 1001", "sms", "login", "668204", 1),
        ]
        for target, channel, purpose, code, used in samples[: MIN_ROWS - count("verification_codes")]:
            conn.execute(
                """INSERT INTO verification_codes(target, channel, purpose, code, used, attempts, expires_at)
                   VALUES (%s,%s,%s,%s,%s,0,%s)""",
                (target, channel, purpose, code, used, now_ms - 3600_000),
            )

    # 14) events：行为埋点样例（按天分布，便于后台漏斗/趋势演示）
    if count("events") < MIN_ROWS:
        samples = [
            ("page_view", {"path": "/"}),
            ("page_view", {"path": "/products"}),
            ("view_item", {"product_id": 1}),
            ("add_to_cart", {"product_id": 1, "qty": 1}),
            ("begin_checkout", {"items": 1, "value": 89.0}),
            ("page_view", {"path": "/support"}),
            ("search", {"q": "喂食器"}),
        ]
        for idx, (ev, payload) in enumerate(samples[: MIN_ROWS - count("events")]):
            conn.execute(
                "INSERT INTO events(event, payload, created_at) VALUES (%s,%s,%s)",
                (ev, json.dumps(payload, ensure_ascii=False), f"2026-12-25 10:0{idx}:00"),
            )

    conn.commit()


def main() -> int:
    ensure_local_postgres()
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    admin = psycopg.connect(db_url("postgres"), autocommit=True)
    recreate_db(admin, DEMO_DB)
    recreate_db(admin, CHECK_DB)

    os.environ["DATABASE_URL"] = db_url(DEMO_DB)
    os.environ.pop("PURRFEEDER_DATABASE_URL", None)
    os.environ.pop("PURRFEEDER_DATABASE", None)
    from purrfeeder import create_app  # noqa: E402

    create_app()  # 建表 + 基础种子数据
    with psycopg.connect(db_url(DEMO_DB)) as conn:
        top_up_demo_data(conn)

    header = (
        "-- ============================================================\n"
        "-- PurrFeeder 智能宠物喂食器独立站 · 数据库初始化脚本（PostgreSQL）\n"
        "-- 内容：全部数据表的建表语句、主键/外键/唯一约束、索引，以及每张表不少于 5 条的测试数据\n"
        "-- 用法：在 PostgreSQL 新建空库后执行  psql -d <库名> -f purrfeeder_init.sql\n"
        "-- 说明：products / product_variants / reviews / faqs / shipping_methods 等为站点基础数据，\n"
        "--       其余为用户、订单、售后、埋点等演示测试数据。\n"
        "-- ============================================================\n\n"
    )
    with open(OUT_FILE, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(header)
        fh.flush()
        subprocess.run(
            [_exe("pg_dump"), "-h", HOST, "-p", str(PORT), "-U", USER, "-d", DEMO_DB,
             "--no-owner", "--no-privileges", "--inserts", "--encoding=UTF8"],
            stdout=fh, check=True,
        )

    # 校验：把 .sql 还原到全新库，逐表统计
    res = subprocess.run(
        [_exe("psql"), "-h", HOST, "-p", str(PORT), "-U", USER, "-d", CHECK_DB,
         "-v", "ON_ERROR_STOP=1", "-q", "-f", str(OUT_FILE)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if res.returncode != 0:
        print(res.stderr)
        return 1

    counts = {}
    with psycopg.connect(db_url(CHECK_DB)) as conn:
        tables = [r[0] for r in conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY table_name"
        ).fetchall()]
        for t in tables:
            counts[t] = conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]

    # 还原后的库直接拿给 Flask 冒烟（页面 + AJAX 接口）
    os.environ["DATABASE_URL"] = db_url(CHECK_DB)
    from purrfeeder import create_app as create_app_check  # noqa: E402

    app = create_app_check()
    client = app.test_client()
    smoke = {}
    for url in ["/", "/about", "/products", "/products/1", "/support", "/policy",
                "/api/home/hot-products", "/api/home/reviews", "/api/about",
                "/api/products/1/reviews", "/api/faqs?cat=returns", "/api/shipping-methods"]:
        r = client.get(url)
        smoke[url] = r.status_code
    bad = {k: v for k, v in smoke.items() if v != 200}
    short = {k: v for k, v in counts.items() if v < MIN_ROWS}
    summary = {"file": str(OUT_FILE), "tables": counts, "short_tables": short, "smoke": smoke, "bad": bad}
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    # 清理临时库
    for name in (DEMO_DB, CHECK_DB):
        admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    admin.close()
    return 1 if (short or bad) else 0


if __name__ == "__main__":
    raise SystemExit(main())