r"""只读查询脚本：课堂演示时一键打印核心表，证明数据真实落在 PostgreSQL。

用法（在工程根目录，便携 PostgreSQL 已启动）：
    .\.venv\Scripts\python.exe tools\show_db.py
只执行 SELECT，不修改任何数据。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main() -> int:
    dsn = (
        os.environ.get("DATABASE_URL")
        or os.environ.get("PURRFEEDER_DATABASE_URL")
        or "postgresql://postgres@127.0.0.1:55432/purrfeeder"
    )
    with psycopg.connect(dsn, row_factory=dict_row, connect_timeout=8) as conn:
        def q(sql, params=()):
            return conn.execute(sql, params).fetchall()

        tables = ["users", "products", "product_images", "product_variants", "categories",
                  "reviews", "banners", "verification_codes", "orders", "order_items",
                  "coupons", "carts", "cart_items", "returns", "subscriptions", "events"]
        print("== 数据库连接 ==")
        print(dsn)
        print("\n== 各表行数 ==")
        for t in tables:
            n = conn.execute(f"SELECT COUNT(*) AS n FROM {t}").fetchone()["n"]
            print(f"  {t:<20} {n}")

        print("\n== users（密码哈希截断显示，绝无明文） ==")
        for r in q("SELECT id, username, email, is_admin, status, password_hash FROM users ORDER BY id"):
            print(f"  #{r['id']:<3} {r['username']:<16} {r['email']:<26} admin={r['is_admin']} status={r['status']} hash={r['password_hash'][:22]}…")

        print("\n== products（商品 1、2、3、16、17、24） ==")
        for r in q(
            "SELECT id, name, category, price, origin_price, stock, sales, on_shelf, is_featured, hot_sort "
            "FROM products WHERE id IN (1,2,3,16,17,24) ORDER BY id"
        ):
            print(f"  #{r['id']:<3} {r['name']:<22} cat={r['category']:<9} ${r['price']:<6} 库存={r['stock']:<4} 销量={r['sales']:<5} 上架={r['on_shelf']} 热门={r['is_featured']} 排序={r['hot_sort']}")

        print("\n== product_images（每个商品图片数） ==")
        for r in q(
            "SELECT p.id AS product_id, COUNT(pi.id) AS n, "
            "(SELECT url FROM product_images x WHERE x.product_id = p.id ORDER BY x.sort_order, x.id LIMIT 1) AS first_img "
            "FROM products p LEFT JOIN product_images pi ON pi.product_id = p.id "
            "GROUP BY p.id ORDER BY p.id LIMIT 8"
        ):
            print(f"  商品 #{r['product_id']:<3} {r['n']} 张（首图 {r['first_img']}）")

        print("\n== categories ==")
        for r in q(
            "SELECT c.slug, c.name, c.name_en, c.sort_order, (SELECT COUNT(*) FROM products p WHERE p.category = c.slug) AS n "
            "FROM categories c ORDER BY c.sort_order, c.slug"
        ):
            print(f"  {r['slug']:<16} {r['name']:<8} {r['name_en']:<18} 排序={r['sort_order']} 商品数={r['n']}")

        print("\n== banners ==")
        for r in q("SELECT id, image, link_url, sort_order, enabled, replace(title, E'\\n', ' / ') AS title FROM banners ORDER BY sort_order, id"):
            print(f"  #{r['id']} enabled={r['enabled']} sort={r['sort_order']} image={r['image']} link={r['link_url']} title={r['title']}")

        print("\n== reviews（按状态统计） ==")
        for r in q("SELECT status, COUNT(*) AS n, SUM(CASE WHEN is_featured = 1 THEN 1 ELSE 0 END) AS featured FROM reviews GROUP BY status ORDER BY status"):
            print(f"  status={r['status']:<8} 共 {r['n']} 条，其中精选 {r['featured']} 条")

        print("\n== orders（最近 5 单） ==")
        rows = q(
            "SELECT order_no, email, name, payment_method, pay_status, pay_channel, prepay_id, status, total, paid_at "
            "FROM orders ORDER BY id DESC LIMIT 5"
        )
        if not rows:
            print("  （当前无订单）")
        for r in rows:
            print(f"  {r['order_no']} {r['email']} 支付={r['payment_method']}/{r['pay_status']}/{r['pay_channel'] or '-'} 预支付={r['prepay_id'] or '-'} 状态={r['status']} 实付=${float(r['total']):.2f} paid_at={r['paid_at'] or '-'}")

        print("\n== coupons ==")
        for r in q("SELECT code, type, value, min_subtotal, used_count, max_uses, active FROM coupons ORDER BY code"):
            print(f"  {r['code']:<10} {r['type']:<8} value={r['value']} 门槛={r['min_subtotal']} 已用={r['used_count']} 上限={r['max_uses']} 启用={r['active']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())