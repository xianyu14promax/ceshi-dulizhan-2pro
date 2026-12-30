r"""把旧的演示订单买家数据换成 24 位互不重复的买家（姓名 / 邮箱 / 电话 / 城市 / 邮编 / 街道）。

背景：旧版 seed_demo_data 让 6 位买家循环出现 4 次，地址统一是「100~123 Demo Street, San Jose」，
订单列表一眼看过去全是重复的买家与地址。新版 seed 已改为 24 位不同买家（见 purrfeeder.admin_api.DEMO_BUYERS），
本脚本用于把数据库里已经生成的旧演示订单同步成新数据；只改动「旧演示买家邮箱 + Demo Street 地址 + 游客单」
的 24 笔订单，不会碰真实下单或其他订单。

用法（工程根目录，便携 PostgreSQL 已启动）：
    .\.venv\Scripts\python.exe tools\diversify_demo_buyers.py            # 仅预览
    .\.venv\Scripts\python.exe tools\diversify_demo_buyers.py --apply    # 写入数据库
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from purrfeeder.admin_api import DEMO_BUYERS  # noqa: E402

OLD_DEMO_EMAILS = (
    "wang.mei@example.com",
    "li.lei@example.com",
    "zhang.yu@example.com",
    "chen.h@example.com",
    "zhao.lin@example.com",
    "zhou.k@example.com",
)


def main() -> int:
    apply = "--apply" in sys.argv
    dsn = (
        os.environ.get("DATABASE_URL")
        or os.environ.get("PURRFEEDER_DATABASE_URL")
        or "postgresql://postgres@127.0.0.1:55432/purrfeeder"
    )
    with psycopg.connect(dsn, row_factory=dict_row, connect_timeout=8) as conn:
        rows = conn.execute(
            """SELECT id, order_no, name, email, phone, state, city, zip, address
               FROM orders
               WHERE user_id IS NULL
                 AND email = ANY(%s)
                 AND address LIKE '%% Demo Street'
               ORDER BY id""",
            (list(OLD_DEMO_EMAILS),),
        ).fetchall()
        if not rows:
            print("没有需要更新的旧演示订单（买家已是不重复的数据）。")
            return 0

        updates = []
        for i, r in enumerate(rows):
            name, email, phone, state, city, zip_code, street = DEMO_BUYERS[i % len(DEMO_BUYERS)]
            updates.append((r, (name, email, phone, state, city, zip_code, street)))

        print(f"发现 {len(updates)} 笔旧演示订单，将按新买家名单更新：")
        for r, (name, email, phone, state, city, zip_code, street) in updates:
            print(f"  {r['order_no']}  {r['name']} <{r['email']}> {r['city']} {r['address']}")
            print(f"      →  {name} <{email}> {phone} · {state} {city} {zip_code} {street}")

        if not apply:
            print("\n当前为预览模式，未写入数据库；加 --apply 执行更新。")
            return 0

        for r, (name, email, phone, state, city, zip_code, street) in updates:
            conn.execute(
                """UPDATE orders
                   SET name = %s, email = %s, phone = %s, state = %s, city = %s, zip = %s, address = %s
                   WHERE id = %s""",
                (name, email, phone, state, city, zip_code, street, r["id"]),
            )
        conn.commit()
        print(f"\n已更新 {len(updates)} 笔演示订单的买家信息并提交。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())