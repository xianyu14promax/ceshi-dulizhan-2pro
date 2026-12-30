r"""修复历史演示订单「物流单号前缀与物流公司不一致」的问题（如 SF… 单号却填了 UPS / FedEx / DHL）。

只处理 tracking_no 不符合所选承运商格式的订单：按承运商重新生成同格式单号（顺丰 SF…、DHL 10 位数字、
FedEx 12 位数字、UPS 1Z…、菜鸟直邮 LP…）。不会修改物流公司字段，也不会动没有单号的订单。

用法（工程根目录，便携 PostgreSQL 已启动）：
    .\.venv\Scripts\python.exe tools\repair_logistics.py            # 仅预览将要修改的订单
    .\.venv\Scripts\python.exe tools\repair_logistics.py --apply    # 写入数据库
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from purrfeeder.admin_api import (  # noqa: E402
    CARRIER_TRACKING_PATTERNS,
    carrier_mismatch,
    demo_tracking_no,
    detect_carrier,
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
            "SELECT id, order_no, shipping_carrier, tracking_no FROM orders "
            "WHERE COALESCE(tracking_no, '') <> '' ORDER BY id"
        ).fetchall()
        fixes = []
        for r in rows:
            carrier = (r["shipping_carrier"] or "").strip()
            tracking = (r["tracking_no"] or "").strip()
            pat = CARRIER_TRACKING_PATTERNS.get(carrier)
            if pat is None or pat.match(tracking.upper()):
                continue
            new_no = demo_tracking_no(carrier, r["id"])
            # 万一生成的号码也被占用，就往后顺延种子
            for bump in range(1, 50):
                taken = conn.execute(
                    "SELECT 1 FROM orders WHERE tracking_no = %s AND id <> %s", (new_no, r["id"])
                ).fetchone()
                if not taken:
                    break
                new_no = demo_tracking_no(carrier, r["id"] + bump)
            fixes.append((r, new_no))

        if not fixes:
            print("没有需要修复的物流单号：所有订单的单号格式都与物流公司一致。")
            return 0

        print(f"发现 {len(fixes)} 笔单号与物流公司不一致的订单：")
        for r, new_no in fixes:
            wrong_as = detect_carrier(r["tracking_no"])
            reason = f"单号格式属于「{wrong_as}」" if wrong_as else "单号格式与物流公司不符"
            print(f"  {r['order_no']}  物流={r['shipping_carrier']:<6} {r['tracking_no']} → {new_no}  （{reason}）")

        if not apply:
            print("\n当前为预览模式，未写入数据库；加 --apply 执行修复。")
            return 0

        for r, new_no in fixes:
            assert carrier_mismatch(new_no, r["shipping_carrier"]) is None, (new_no, r["shipping_carrier"])
            conn.execute("UPDATE orders SET tracking_no = %s WHERE id = %s", (new_no, r["id"]))
        conn.commit()
        print(f"\n已修复 {len(fixes)} 笔订单的物流单号并提交。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
