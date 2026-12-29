"""商家管理后台 API（/api/admin/*）。

所有接口返回 JSON；未登录返回 401，登录但不是管理员返回 403。
数据全部落在 PostgreSQL（products / orders / returns / coupons / users / subscriptions / events）。
"""
from __future__ import annotations

import json
import math
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from .db import DEFAULT_BANNER, ensure_default_banner, ensure_demo_multi_images, get_db
from .login_guard import (
    clear_login_failures,
    login_retry_after,
    record_login_failure,
)
from .seed_data import (
    CATEGORIES,
    COUPONS,
    PRODUCT_1_VARIANTS,
    PRODUCT_IMAGES,
    build_products,
    build_reviews,
)
from .services import STEP_NAMES, img_url, money, order_public

BASE_DIR = Path(__file__).resolve().parent.parent
IMAGES_DIR = BASE_DIR / "static" / "images"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}

bp = Blueprint("admin_api", __name__, url_prefix="/api/admin")

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
CODE_RE = re.compile(r"^[A-Z0-9]{3,20}$")
CARRIERS = ["顺丰国际", "DHL", "FedEx", "UPS", "菜鸟直邮"]
AFTER_SALE_MAP = {"待审核": "待审核", "已通过": "已通过", "已退款": "已退款", "已驳回": "售后已驳回"}


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------

def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _payload() -> dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _err(message: str, status: int = 400, code: str | None = None):
    body = {"ok": False, "error": message}
    if code:
        body["code"] = code
    return jsonify(body), status


def _public_admin(user) -> dict:
    return {
        "id": user["id"],
        "username": user["username"],
        "name": user["name"],
        "email": user["email"],
        "role": "admin",
        "isAdmin": True,
    }


def _admin_or_error():
    """Return (admin_row, error_response). Error is 401/403 JSON."""
    uid = session.get("user_id")
    if not uid:
        return None, _err("请先登录管理员账号", 401, "login")
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    if not user:
        session.pop("user_id", None)
        session.pop("admin_role", None)
        return None, _err("登录已失效，请重新登录管理员账号", 401, "login")
    if (user.get("status") or "active") != "active":
        session.pop("user_id", None)
        session.pop("admin_role", None)
        return None, _err("该账号已被禁用，无法访问商家后台", 403, "disabled")
    if not user["is_admin"]:
        return None, _err("该账号为普通买家账号，无商家后台权限，请使用管理员账号登录", 403, "buyer")
    return user, None


def _logs_of(row) -> list:
    try:
        logs = json.loads(row.get("status_logs_json") or "[]")
    except (TypeError, ValueError):
        logs = []
    if not isinstance(logs, list) or not logs:
        logs = [{"status": "已下单", "time": row.get("created_at") or ""}]
    return logs


# ---------------------------------------------------------------------------
# 登录 / 登出 / 身份
# ---------------------------------------------------------------------------

@bp.post("/login")
def admin_login():
    data = _payload()
    account = str(data.get("account") or "").strip()
    password = str(data.get("password") or "")
    if not account or not password:
        return _err("请输入管理员账号和密码")
    retry_after = login_retry_after("admin", account, request.remote_addr)
    if retry_after > 0:
        return jsonify({"ok": False, "error": "尝试次数过多，请 5 分钟后再试", "retryAfter": retry_after}), 429
    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE username = ? OR lower(email) = lower(?)", (account, account)
    ).fetchone()
    if not user or not check_password_hash(user["password_hash"], password):
        record_login_failure("admin", account, request.remote_addr)
        return _err("管理员账号或密码错误", 401)
    if not user["is_admin"]:
        return _err("该账号为普通买家账号，无商家后台权限，请使用管理员账号登录", 403, "buyer")
    if (user.get("status") or "active") != "active":
        return _err("该账号已被禁用，无法登录商家后台", 403, "disabled")
    clear_login_failures("admin", account, request.remote_addr)
    session["user_id"] = user["id"]
    session["admin_role"] = "admin"
    session.permanent = True
    return jsonify({"ok": True, "user": _public_admin(user)})


@bp.post("/logout")
def admin_logout():
    session.pop("user_id", None)
    session.pop("admin_role", None)
    return jsonify({"ok": True})


@bp.get("/me")
def admin_me():
    user, err = _admin_or_error()
    if err:
        return err
    return jsonify({"ok": True, "user": _public_admin(user)})


# ---------------------------------------------------------------------------
# 看板统计
# ---------------------------------------------------------------------------

def _parse_event_payload(raw) -> dict:
    try:
        data = json.loads(raw or "{}")
    except (TypeError, ValueError):
        data = {}
    return data if isinstance(data, dict) else {}


def _vid_of(payload: dict, row_id: int) -> str:
    vid = payload.get("vid") or payload.get("visitor_id") or payload.get("visitorId")
    return str(vid) if vid else f"anon:{row_id}"


def _is_effective_paid(order: dict) -> bool:
    """有效支付订单：已支付（pay_status='paid'）且未取消、未退款。"""
    pay_status = order.get("pay_status") or "paid"
    status = order.get("status") or ""
    return pay_status == "paid" and status not in ("已取消", "已退款")


def compute_stats(conn) -> dict:
    orders = conn.execute(
        "SELECT order_no, total, status, status_index, created_at, pay_status, visitor_id FROM orders"
    ).fetchall()
    effective_paid = [o for o in orders if _is_effective_paid(o)]
    effective_nos = {str(o["order_no"]) for o in effective_paid}
    order_count = len(effective_paid)
    revenue = money(sum(float(o["total"] or 0) for o in effective_paid))

    events = conn.execute("SELECT id, event, payload FROM events").fetchall()
    all_vids, visit_vids, cart_vids, checkout_vids = set(), set(), set(), set()
    purchase_event_vids = set()
    for row in events:
        payload = _parse_event_payload(row["payload"])
        vid = _vid_of(payload, row["id"])
        ev = row["event"]
        all_vids.add(vid)
        if ev in ("page_view", "detail_view", "hero_cta_click", "cta_click"):
            visit_vids.add(vid)
        elif ev in ("add_to_cart", "detail_add_cart", "detail_addon_add", "buy_now_click"):
            cart_vids.add(vid)
        elif ev == "begin_checkout":
            checkout_vids.add(vid)
        elif ev == "purchase":
            # 只认有效支付订单对应的 purchase 事件，未付款/已取消/已退款订单即使有旧事件也不计入
            order_no = str(payload.get("order_no") or "").strip()
            if order_no and order_no in effective_nos:
                purchase_event_vids.add(vid)

    # 完成有效支付的独立访客：优先取有效支付订单关联的 purchase 事件与订单 visitor_id；
    # 并并入访客集合，数学上保证分子永远是分母的子集，支付转化率不会超过 100%。
    paid_vids = set(purchase_event_vids)
    for o in effective_paid:
        vid = str(o.get("visitor_id") or "").strip() or f"order:{o['order_no']}"
        paid_vids.add(vid)
    all_vids |= paid_vids

    # 待发货（已下单）统计只算有效支付订单；待付款/已取消/已退款不进入待发货
    pending_orders = sum(
        1 for o in effective_paid
        if int(o["status_index"] or 0) == 0
    )
    pending_returns = conn.execute(
        "SELECT COUNT(*) AS n FROM returns WHERE status = '待审核'"
    ).fetchone()["n"]
    subscriber_count = conn.execute(
        "SELECT COUNT(DISTINCT lower(email)) AS n FROM subscriptions WHERE active = 1"
    ).fetchone()["n"]

    visitors = len(all_vids)
    paid_visitors = len(paid_vids)
    add_cart_rate = (len(cart_vids) / visitors * 100.0) if visitors else 0.0
    conversion_rate = (paid_visitors / visitors * 100.0) if visitors else 0.0
    conversion_rate = max(0.0, min(100.0, conversion_rate))
    cart_abandon_rate = (1 - paid_visitors / len(checkout_vids)) * 100.0 if checkout_vids else 0.0
    cart_abandon_rate = max(0.0, min(100.0, cart_abandon_rate))
    add_cart_rate = max(0.0, min(100.0, add_cart_rate))

    today = date.today()
    trend = []
    trend_index = {}
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        key = d.isoformat()
        item = {"date": key, "label": f"{d.month}/{d.day}", "orders": 0, "total": 0.0}
        trend.append(item)
        trend_index[key] = item
    for o in effective_paid:
        day = (o["created_at"] or "")[:10]
        if day in trend_index:
            trend_index[day]["orders"] += 1
            trend_index[day]["total"] += float(o["total"] or 0)
    for item in trend:
        item["total"] = money(item["total"])

    funnel = [
        {"key": "visit", "name": "访问", "users": len(visit_vids)},
        {"key": "cart", "name": "加购", "users": len(cart_vids)},
        {"key": "checkout", "name": "发起结算", "users": len(checkout_vids)},
        {"key": "purchase", "name": "支付成功", "users": paid_visitors},
    ]
    return {
        "visitors": visitors,
        "visitUsers": len(visit_vids),
        "cartUsers": len(cart_vids),
        "checkoutUsers": len(checkout_vids),
        "purchaseUsers": paid_visitors,
        "addCartRate": round(add_cart_rate, 2),
        "conversionRate": round(conversion_rate, 2),
        "cartAbandonRate": round(cart_abandon_rate, 2),
        "orderCount": order_count,
        "revenue": revenue,
        "pendingOrders": pending_orders,
        "pendingReturns": int(pending_returns),
        "subscriberCount": int(subscriber_count),
        "hasCheckout": len(checkout_vids) > 0,
        "purchaseOrders": order_count,
        "funnel": funnel,
        "trend7d": trend,
        "eventsCount": len(events),
    }


# ---------------------------------------------------------------------------
# 订单
# ---------------------------------------------------------------------------

def _admin_order(conn, row) -> dict:
    o = order_public(conn, row)
    items = [
        {
            "id": it["id"],
            "productId": it["product_id"],
            "name": it["name"],
            "variant": it.get("variant") or "",
            "price": money(it["price"]),
            "qty": int(it["qty"]),
            "img": img_url(it.get("img")),
        }
        for it in o["items"]
    ]
    raw_after = o.get("after_sale_status") or ""
    return {
        "id": o["order_no"],
        "dbId": o["id"],
        "date": (o.get("created_at") or "")[:16],
        "createdAt": o.get("created_at") or "",
        "email": o["email"],
        "ownerEmail": o["email"],
        "address": {
            "fName": o["name"], "fPhone": o["phone"], "fEmail": o["email"],
            "fCountry": o["country"], "fState": o["state"], "fCity": o["city"],
            "fZip": o["zip"], "fAddr": o["address"],
        },
        "items": items,
        "coupon": o.get("coupon_code") or "",
        "discount": money(o["discount"]),
        "subtotal": money(o["subtotal"]),
        "total": money(o["total"]),
        "payName": o["payment_name"],
        "payMethod": o["payment_method"],
        "status": o["status"],
        "fulfillmentStatus": o["fulfillment_status"],
        "statusIndex": int(o["status_index"]),
        "refunded": bool(o.get("refunded")),
        "unpaid": bool(o.get("unpaid")),
        "cancelled": bool(o.get("cancelled")),
        "payStatus": o.get("pay_status") or "paid",
        "payChannel": o.get("pay_channel") or "",
        "payChannelName": o.get("pay_channel_name") or "",
        "paidAt": o.get("paid_at") or "",
        "prepayId": o.get("prepay_id") or "",
        "trackingNo": o.get("tracking_no") or "",
        "shippingCarrier": o.get("shipping_carrier") or "",
        "statusLogs": o["status_logs"],
        "afterSaleStatus": AFTER_SALE_MAP.get(raw_after, ""),
        "afterSaleRawStatus": raw_after,
        "afterSaleReturnNo": o.get("after_sale_return_no") or "",
        "afterSaleNote": o.get("after_sale_note") or "",
    }


def _all_admin_orders(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
    return [_admin_order(conn, r) for r in rows]


def _order_counts(all_orders: list[dict]) -> dict:
    counts = {"all": len(all_orders)}
    for i in range(4):
        # 0=待发货（已下单）… 3=已签收：都只统计已支付且未退款的订单
        counts[str(i)] = sum(
            1 for o in all_orders
            if not o["refunded"] and o.get("payStatus", "paid") == "paid" and int(o["statusIndex"]) == i
        )
    counts["unpaid"] = sum(1 for o in all_orders if o.get("unpaid"))
    counts["aftersale"] = sum(
        1 for o in all_orders if o["afterSaleStatus"] and o["afterSaleStatus"] != "售后已驳回"
    )
    return counts


def _filter_orders(all_orders: list[dict], status: str, keyword: str) -> list[dict]:
    st = str(status or "all")
    kw = (keyword or "").strip().lower()
    out = []
    for o in all_orders:
        if st in ("0", "1", "2", "3"):
            if (o["refunded"] or o.get("payStatus", "paid") != "paid"
                    or int(o["statusIndex"]) != int(st)):
                continue
        elif st == "unpaid":
            if not o.get("unpaid"):
                continue
        elif st == "aftersale":
            if not o["afterSaleStatus"] or o["afterSaleStatus"] == "售后已驳回":
                continue
        if kw:
            hay = " ".join([o["id"], o["email"], o["address"]["fName"]]).lower()
            if kw not in hay:
                continue
        out.append(o)
    return out


@bp.get("/overview")
def admin_overview():
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    stats = compute_stats(conn)
    all_orders = _all_admin_orders(conn)
    return jsonify({
        "ok": True,
        "stats": stats,
        "latestOrders": all_orders[:5],
        "counts": _order_counts(all_orders),
    })


@bp.get("/orders")
def admin_orders():
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    all_orders = _all_admin_orders(conn)
    counts = _order_counts(all_orders)
    status = request.args.get("status", "all")
    keyword = request.args.get("keyword", "")
    items = _filter_orders(all_orders, status, keyword)
    try:
        limit = int(request.args.get("limit", 0))
    except (TypeError, ValueError):
        limit = 0
    if limit > 0:
        items = items[:limit]
    return jsonify({"ok": True, "list": items, "counts": counts, "total": counts["all"]})


@bp.get("/orders/<order_no>")
def admin_order_detail(order_no: str):
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    row = conn.execute("SELECT * FROM orders WHERE order_no = ?", (order_no,)).fetchone()
    if not row:
        return _err("未找到该订单", 404)
    order = _admin_order(conn, row)
    ret_rows = conn.execute(
        """SELECT r.*, o.order_no, o.email AS order_email FROM returns r
           JOIN orders o ON o.id = r.order_id WHERE r.order_id = ? ORDER BY r.id DESC""",
        (row["id"],),
    ).fetchall()
    order["returns"] = [_admin_return(r) for r in ret_rows]
    return jsonify({"ok": True, "order": order})


@bp.post("/orders/<order_no>/ship")
def admin_order_ship(order_no: str):
    user, err = _admin_or_error()
    if err:
        return err
    data = _payload()
    tracking = str(data.get("trackingNo") or data.get("tracking_no") or "").strip()
    carrier = str(data.get("carrier") or data.get("shippingCarrier") or "").strip()
    if not tracking:
        return _err("请填写物流单号")
    if len(tracking) > 60:
        return _err("物流单号不能超过 60 个字符")
    if len(carrier) > 40:
        return _err("物流公司名称过长")
    conn = get_db()
    row = conn.execute("SELECT * FROM orders WHERE order_no = ?", (order_no,)).fetchone()
    if not row:
        return _err("未找到该订单", 404)
    if (row.get("status") or "") == "已退款":
        return _err("已退款订单不可再发货或修改物流单号")
    if (row.get("status") or "") == "已取消":
        return _err("订单已取消，不能发货")
    if (row.get("pay_status") or "paid") != "paid":
        return _err("买家尚未付款，不能发货", 400, "unpaid")
    idx = int(row.get("status_index") or 0)
    if idx == 0:
        logs = _logs_of(row)
        logs.append({"status": "已发货", "time": _now()})
        conn.execute(
            """UPDATE orders SET status = '已发货', status_index = 1, tracking_no = ?,
                      shipping_carrier = ?, status_logs_json = ? WHERE id = ?""",
            (tracking, carrier, json.dumps(logs, ensure_ascii=False), row["id"]),
        )
        message = "订单已发货"
    elif idx in (1, 2):
        conn.execute(
            "UPDATE orders SET tracking_no = ?, shipping_carrier = ? WHERE id = ?",
            (tracking, carrier, row["id"]),
        )
        message = "物流单号已更新"
    else:
        return _err("订单已签收，不可修改物流单号")
    conn.commit()
    row = conn.execute("SELECT * FROM orders WHERE id = ?", (row["id"],)).fetchone()
    return jsonify({"ok": True, "message": message, "order": _admin_order(conn, row)})


@bp.post("/orders/<order_no>/status")
def admin_order_status(order_no: str):
    user, err = _admin_or_error()
    if err:
        return err
    data = _payload()
    try:
        target = int(data.get("statusIndex"))
    except (TypeError, ValueError):
        return _err("状态参数无效")
    conn = get_db()
    row = conn.execute("SELECT * FROM orders WHERE order_no = ?", (order_no,)).fetchone()
    if not row:
        return _err("未找到该订单", 404)
    if (row.get("status") or "") == "已退款":
        return _err("已退款订单不可变更履约状态")
    if (row.get("status") or "") == "已取消":
        return _err("已取消订单不可变更履约状态")
    if (row.get("pay_status") or "paid") != "paid":
        return _err("买家尚未付款，订单不可变更履约状态")
    idx = int(row.get("status_index") or 0)
    if target not in (2, 3) or target != idx + 1:
        return _err("订单状态只能按 已下单 → 已发货 → 运输中 → 已签收 逐级推进")
    name = STEP_NAMES[target]
    logs = _logs_of(row)
    logs.append({"status": name, "time": _now()})
    conn.execute(
        "UPDATE orders SET status = ?, status_index = ?, status_logs_json = ? WHERE id = ?",
        (name, target, json.dumps(logs, ensure_ascii=False), row["id"]),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM orders WHERE id = ?", (row["id"],)).fetchone()
    return jsonify({"ok": True, "order": _admin_order(conn, row)})


# ---------------------------------------------------------------------------
# 售后
# ---------------------------------------------------------------------------

def _admin_return(r) -> dict:
    return {
        "id": r["return_no"],
        "returnNo": r["return_no"],
        "dbId": r["id"],
        "orderId": r["order_no"],
        "type": r["type"],
        "reason": r["reason"],
        "status": r["status"],
        "date": (r.get("created_at") or "")[:16],
        "createdAt": r.get("created_at") or "",
        "email": r.get("order_email") or "",
        "ownerEmail": r.get("order_email") or "",
        "reviewNote": r.get("review_note") or "",
        "reviewedAt": r.get("reviewed_at") or "",
        "refundedAt": r.get("refunded_at") or "",
    }


def _all_admin_returns(conn) -> list[dict]:
    rows = conn.execute(
        """SELECT r.*, o.order_no, o.email AS order_email FROM returns r
           JOIN orders o ON o.id = r.order_id ORDER BY r.id DESC"""
    ).fetchall()
    return [_admin_return(r) for r in rows]


def _return_counts(all_returns: list[dict]) -> dict:
    counts = {"all": len(all_returns)}
    for key in ("待审核", "已通过", "已退款", "已驳回"):
        counts[key] = sum(1 for r in all_returns if r["status"] == key)
    return counts


@bp.get("/returns")
def admin_returns():
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    all_returns = _all_admin_returns(conn)
    counts = _return_counts(all_returns)
    status = request.args.get("status", "all")
    items = all_returns if status in ("all", "", None) else [r for r in all_returns if r["status"] == status]
    return jsonify({"ok": True, "list": items, "counts": counts, "total": counts["all"]})


@bp.post("/returns/<return_no>/review")
def admin_review_return(return_no: str):
    user, err = _admin_or_error()
    if err:
        return err
    data = _payload()
    approved = bool(data.get("approved"))
    note = str(data.get("note") or "").strip()
    conn = get_db()
    row = conn.execute("SELECT * FROM returns WHERE return_no = ?", (return_no,)).fetchone()
    if not row:
        return _err("未找到该售后申请", 404)
    if row["status"] != "待审核":
        return _err("仅「待审核」的售后申请可以审核", 409)
    if not approved and len(note) < 2:
        return _err("驳回时请填写驳回原因（至少 2 个字）")
    if approved and not note:
        order = conn.execute("SELECT total FROM orders WHERE id = ?", (row["order_id"],)).fetchone()
        amt = money(order["total"]) if order else 0.0
        note = f"审核通过，将在 5–7 个工作日内按原支付方式退回 ${amt:.2f}（演示）"
    status = "已通过" if approved else "已驳回"
    conn.execute(
        "UPDATE returns SET status = ?, review_note = ?, reviewed_at = ? WHERE id = ?",
        (status, note[:500], _now(), row["id"]),
    )
    conn.commit()
    row = conn.execute(
        """SELECT r.*, o.order_no, o.email AS order_email FROM returns r
           JOIN orders o ON o.id = r.order_id WHERE r.id = ?""",
        (row["id"],),
    ).fetchone()
    return jsonify({"ok": True, "return": _admin_return(row), "message": "已通过售后申请" if approved else "已驳回售后申请"})


@bp.post("/returns/<return_no>/refund")
def admin_refund_return(return_no: str):
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    row = conn.execute("SELECT * FROM returns WHERE return_no = ?", (return_no,)).fetchone()
    if not row:
        return _err("未找到该售后申请", 404)
    if row["status"] != "已通过":
        return _err("仅「已通过」的售后申请可以确认退款完成", 409)
    now = _now()
    # 幂等保护：只有本次把状态从「已通过」改成「已退款」成功，才回补库存；重复点击不会重复加库存
    cur = conn.execute(
        "UPDATE returns SET status = '已退款', refunded_at = ? WHERE id = ? AND status = '已通过'",
        (now, row["id"]),
    )
    if cur.rowcount != 1:
        conn.rollback()
        return _err("仅「已通过」的售后申请可以确认退款完成", 409)
    order_row = conn.execute(
        "SELECT * FROM orders WHERE id = ?", (row["order_id"],)
    ).fetchone()
    if (
        not order_row
        or (order_row.get("pay_status") or "paid") != "paid"
        or (order_row.get("status") or "") in ("已取消", "已退款")
    ):
        conn.rollback()
        return _err("关联订单尚未支付或已取消/退款，无法退款回补库存", 409)
    items = conn.execute(
        "SELECT product_id, variant, qty FROM order_items WHERE order_id = ?",
        (row["order_id"],),
    ).fetchall()
    for it in items:
        qty = int(it["qty"] or 0)
        if qty <= 0:
            continue
        conn.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (qty, it["product_id"]))
        if int(it["product_id"]) == 1 and it["variant"]:
            conn.execute(
                "UPDATE product_variants SET stock = stock + ? WHERE product_id = 1 AND label = ?",
                (qty, it["variant"]),
            )
    conn.execute("UPDATE orders SET status = '已退款', pay_status = 'refunded' WHERE id = ?", (row["order_id"],))
    conn.commit()
    row = conn.execute(
        """SELECT r.*, o.order_no, o.email AS order_email FROM returns r
           JOIN orders o ON o.id = r.order_id WHERE r.id = ?""",
        (row["id"],),
    ).fetchone()
    return jsonify({"ok": True, "return": _admin_return(row), "message": "已标记退款完成，关联订单同步为已退款"})


# ---------------------------------------------------------------------------
# 商品
# ---------------------------------------------------------------------------

def _product_image_urls(conn, row) -> list[str]:
    urls = [row["img"]]
    for r in conn.execute(
        "SELECT url FROM product_images WHERE product_id = ? ORDER BY sort_order ASC, id ASC",
        (row["id"],),
    ).fetchall():
        if r["url"] and r["url"] not in urls:
            urls.append(r["url"])
    return urls


def _admin_product(row, images: list[str] | None = None) -> dict:
    if images is None:
        images = [row["img"]]
    return {
        "id": row["id"],
        "name": row["name"],
        "cat": row["category"],
        "price": money(row["price"]),
        "originPrice": money(row["origin_price"]) if row.get("origin_price") is not None else None,
        "stock": int(row["stock"] or 0),
        "onShelf": bool(row.get("on_shelf", 1)),
        "img": img_url(row["img"]),
        "imgRaw": row["img"],
        "images": [{"url": u, "imgUrl": img_url(u)} for u in images],
        "description": row.get("description") or "",
        "tag": row.get("tag") or "",
        "badge": row.get("badge") or "",
        "hotSort": int(row.get("hot_sort") or 0),
        "sales": int(row.get("sales") or 0),
        "isFeatured": bool(row.get("is_featured") or 0),
    }


def _default_product_snapshot() -> dict:
    return {p["id"]: p for p in build_products()}


def _default_variant_stock() -> dict:
    return {v[2]: int(v[5]) for v in PRODUCT_1_VARIANTS}


@bp.get("/products")
def admin_products():
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    rows = conn.execute("SELECT * FROM products ORDER BY id ASC").fetchall()
    imgs_map: dict[int, list[str]] = {}
    for r in rows:
        imgs_map[r["id"]] = [r["img"]]
    for ir in conn.execute("SELECT product_id, url FROM product_images ORDER BY sort_order ASC, id ASC").fetchall():
        lst = imgs_map.setdefault(ir["product_id"], [])
        if ir["url"] and ir["url"] not in lst:
            lst.append(ir["url"])
    cats = [{"slug": c["slug"], "name": c["name"], "nameEn": c["name_en"], "sortOrder": int(c["sort_order"] or 0)} for c in conn.execute("SELECT * FROM categories ORDER BY sort_order ASC, slug ASC").fetchall()]
    return jsonify({"ok": True, "list": [_admin_product(r, imgs_map.get(r["id"], [r["img"]])) for r in rows], "categories": cats})


@bp.put("/products/<int:product_id>")
def admin_save_product(product_id: int):
    user, err = _admin_or_error()
    if err:
        return err
    data = _payload()
    conn = get_db()
    row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if not row:
        return _err("未找到该商品", 404)
    name = str(data.get("name") if data.get("name") is not None else row["name"]).strip()
    if not name:
        return _err("商品名称不能为空")
    if len(name) > 120:
        return _err("商品名称不能超过 120 个字")
    try:
        price = float(data.get("price"))
    except (TypeError, ValueError):
        return _err("售价必须为大于 0 的数字")
    if not math.isfinite(price) or price <= 0:
        return _err("售价必须为大于 0 的数字")
    price = round(price, 2)
    origin_raw = data.get("originPrice")
    origin = None
    if origin_raw not in (None, "", "null"):
        try:
            origin = float(origin_raw)
        except (TypeError, ValueError):
            return _err("划线原价需为大于 0 的数字，或留空")
        if not math.isfinite(origin) or origin <= 0:
            return _err("划线原价需为大于 0 的数字，或留空")
        origin = round(origin, 2)
        if origin < price:
            return _err("划线原价需大于或等于售价")
    try:
        stock_f = float(data.get("stock"))
    except (TypeError, ValueError):
        return _err("库存数量必须为不小于 0 的整数")
    if not math.isfinite(stock_f) or stock_f < 0 or int(stock_f) != stock_f:
        return _err("库存数量必须为不小于 0 的整数")
    stock = int(stock_f)
    if stock > 999999:
        return _err("库存数量过大")
    category = str(data.get("category") if data.get("category") is not None else row["category"]).strip()
    if category != row["category"]:
        if not conn.execute("SELECT 1 FROM categories WHERE slug = ?", (category,)).fetchone():
            return _err("所选品类不存在，请刷新后重试")
    description = str(data.get("description") if data.get("description") is not None else (row.get("description") or "")).strip()
    if len(description) > 2000:
        return _err("商品描述不能超过 2000 字")
    tag = str(data.get("tag") if data.get("tag") is not None else (row.get("tag") or "")).strip()
    badge = str(data.get("badge") if data.get("badge") is not None else (row.get("badge") or "")).strip()
    if len(tag) > 60 or len(badge) > 60:
        return _err("标签/角标不能超过 60 个字")

    images = None
    if "images" in data:
        raw_images = data.get("images")
        if not isinstance(raw_images, list):
            return _err("商品图片列表格式不正确")
        images = []
        for item in raw_images:
            url = item.get("url") if isinstance(item, dict) else item
            url = str(url or "").strip()
            if url and url not in images:
                images.append(url)
        if not images:
            return _err("至少保留一张商品图片")
        if len(images) > 12:
            return _err("单个商品最多保存 12 张图片")

    on_raw = data.get("onShelf", row.get("on_shelf", 1))
    on_shelf = 1 if on_raw in (True, 1, "1", "true", "on") else 0
    prev_featured = 1 if int(row.get("is_featured") or 0) else 0
    if "isFeatured" in data:
        feat_raw = data.get("isFeatured")
        is_featured = 1 if feat_raw in (True, 1, "1", "true", "on") else 0
    else:
        is_featured = prev_featured
    hot_sort = int(row.get("hot_sort") or 0)
    if "hotSort" in data:
        try:
            hot_sort = int(data.get("hotSort") or 0)
        except (TypeError, ValueError):
            return _err("热销排序号必须为整数")
    if is_featured and not prev_featured:
        n_feat = conn.execute(
            "SELECT COUNT(*) AS n FROM products WHERE is_featured = 1 AND id != ?", (product_id,)
        ).fetchone()["n"]
        if n_feat >= 8:
            return _err("首页最多展示 8 个热销商品，请先在「轮播与热销」中移除其他商品")
        if "hotSort" not in data or not hot_sort:
            max_sort = conn.execute(
                "SELECT COALESCE(MAX(hot_sort), 0) AS m FROM products WHERE is_featured = 1 AND id != ?",
                (product_id,),
            ).fetchone()["m"]
            hot_sort = int(max_sort) + 1
    if not is_featured:
        hot_sort = 0

    new_img = images[0] if images else None
    try:
        with conn:
            conn.execute(
                """UPDATE products SET name = ?, price = ?, origin_price = ?, stock = ?, on_shelf = ?,
                          is_featured = ?, category = ?, description = ?, tag = ?, badge = ?,
                          hot_sort = ?, img = COALESCE(?, img) WHERE id = ?""",
                (name, price, origin, stock, on_shelf, is_featured, category, description, tag,
                 badge, hot_sort, new_img, product_id),
            )
            if product_id == 1:
                conn.execute("UPDATE product_variants SET stock = ? WHERE product_id = 1", (stock,))
            if images is not None:
                conn.execute("DELETE FROM product_images WHERE product_id = ?", (product_id,))
                for idx, url in enumerate(images, start=1):
                    conn.execute(
                        "INSERT INTO product_images(product_id, url, alt, sort_order) VALUES (?, ?, ?, ?)",
                        (product_id, url, name, idx),
                    )
    except Exception:
        conn.rollback()
        raise
    row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    return jsonify({"ok": True, "product": _admin_product(row, _product_image_urls(conn, row))})


@bp.post("/products/<int:product_id>/toggle")
def admin_toggle_product(product_id: int):
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if not row:
        return _err("未找到该商品", 404)
    new_val = 0 if int(row.get("on_shelf", 1) or 0) == 1 else 1
    conn.execute("UPDATE products SET on_shelf = ? WHERE id = ?", (new_val, product_id))
    conn.commit()
    row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    return jsonify({"ok": True, "product": _admin_product(row)})


@bp.post("/products/restock")
def admin_restock_products():
    user, err = _admin_or_error()
    if err:
        return err
    data = _payload()
    raw_ids = data.get("ids")
    if not isinstance(raw_ids, list) or not raw_ids:
        return _err("缺少需要补货的商品 ID")
    ids = []
    for v in raw_ids:
        try:
            pid = int(v)
        except (TypeError, ValueError):
            continue
        if pid not in ids:
            ids.append(pid)
    if not ids:
        return _err("缺少需要补货的商品 ID")
    mode = str(data.get("mode") or "add")
    try:
        amount = int(data.get("amount") or 50)
    except (TypeError, ValueError):
        amount = 50
    if amount <= 0:
        amount = 50
    defaults = _default_product_snapshot()
    variant_defaults = _default_variant_stock()
    conn = get_db()
    updated = 0
    for pid in ids:
        row = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
        if not row:
            continue
        if mode == "default":
            new_stock = int(defaults.get(pid, row["stock"])["stock"])
            conn.execute("UPDATE products SET stock = ? WHERE id = ?", (new_stock, pid))
            if pid == 1:
                for label, vstock in variant_defaults.items():
                    conn.execute(
                        "UPDATE product_variants SET stock = ? WHERE product_id = 1 AND label = ?",
                        (vstock, label),
                    )
            updated += 1
        else:
            new_stock = int(row["stock"] or 0) + amount
            conn.execute("UPDATE products SET stock = ? WHERE id = ?", (new_stock, pid))
            if pid == 1:
                conn.execute(
                    "UPDATE product_variants SET stock = stock + ? WHERE product_id = 1", (amount,)
                )
            updated += 1
    conn.commit()
    return jsonify({"ok": True, "updated": updated, "mode": mode, "amount": None if mode == "default" else amount})


# ---------------------------------------------------------------------------
# 优惠码
# ---------------------------------------------------------------------------

def _zhe_text(value) -> str:
    zhe = round((100 - float(value or 0)) / 10.0, 2)
    return ("%g" % zhe) + " 折"


def _coupon_label(code: str, ctype: str, value: float) -> str:
    if ctype == "percent":
        return f"{code}（{_zhe_text(value)}）"
    return f"{code}（立减 ${float(value):.0f}）"


def _admin_coupon(row) -> dict:
    return {
        "code": row["code"],
        "type": row["type"],
        "value": float(row["value"] or 0),
        "label": row.get("label") or "",
        "minSubtotal": money(row.get("min_subtotal") or 0),
        "maxUses": int(row.get("max_uses") or 0),
        "usedCount": int(row.get("used_count") or 0),
        "enabled": bool(row.get("active")),
        "expiresAt": row.get("expires_at") or "",
    }


def _validate_coupon(conn, data: dict, orig_code: str | None = None):
    """Return (values_dict, error_response)."""
    code = re.sub(r"\s+", "", str(data.get("code") or "").upper())
    if not CODE_RE.fullmatch(code):
        return None, _err("优惠码编码仅允许 3–20 位字母或数字")
    ctype = str(data.get("type") or "").strip()
    if ctype not in ("percent", "fixed"):
        return None, _err("优惠类型无效")
    try:
        value = float(data.get("value"))
    except (TypeError, ValueError):
        return None, _err("优惠数值必须大于 0")
    if not math.isfinite(value) or value <= 0:
        return None, _err("优惠数值必须大于 0")
    value = round(value, 2)
    if ctype == "percent" and (value < 1 or value > 99):
        return None, _err("折扣百分比需在 1–99 之间（填 10 表示 9 折 / 优惠 10%）")
    try:
        min_sub = float(data.get("minSubtotal") or 0)
    except (TypeError, ValueError):
        return None, _err("最低消费门槛不能为负数")
    if not math.isfinite(min_sub) or min_sub < 0:
        return None, _err("最低消费门槛不能为负数")
    min_sub = round(min_sub, 2)
    try:
        max_raw = float(data.get("maxUses") or 0)
    except (TypeError, ValueError):
        return None, _err("最大使用次数需为不小于 0 的整数")
    if not math.isfinite(max_raw) or max_raw < 0 or int(max_raw) != max_raw:
        return None, _err("最大使用次数需为不小于 0 的整数")
    max_uses = int(max_raw)
    expires_at = str(data.get("expiresAt") or "").strip()
    if expires_at:
        try:
            datetime.strptime(expires_at, "%Y-%m-%d")
        except ValueError:
            return None, _err("有效期格式应为 YYYY-MM-DD，或留空")
    enabled = 1 if data.get("enabled", True) else 0
    exists = conn.execute("SELECT code FROM coupons WHERE code = ?", (code,)).fetchone()
    if orig_code is None:
        if exists:
            return None, _err(f"优惠码编码「{code}」已存在，请换一个", 409)
    else:
        if code != orig_code and exists:
            return None, _err(f"优惠码编码「{code}」已存在，请换一个", 409)
    return {
        "code": code, "type": ctype, "value": value, "min_subtotal": min_sub,
        "max_uses": max_uses, "active": enabled, "expires_at": expires_at,
        "label": _coupon_label(code, ctype, value),
    }, None


@bp.get("/coupons")
def admin_coupons():
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    rows = conn.execute("SELECT * FROM coupons ORDER BY code ASC").fetchall()
    return jsonify({"ok": True, "list": [_admin_coupon(r) for r in rows]})


@bp.post("/coupons")
def admin_coupon_create():
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    vals, verr = _validate_coupon(conn, _payload())
    if verr:
        return verr
    conn.execute(
        """INSERT INTO coupons(code, type, value, label, min_subtotal, active, max_uses, used_count, expires_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)""",
        (vals["code"], vals["type"], vals["value"], vals["label"], vals["min_subtotal"],
         vals["active"], vals["max_uses"], vals["expires_at"]),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM coupons WHERE code = ?", (vals["code"],)).fetchone()
    return jsonify({"ok": True, "coupon": _admin_coupon(row)}), 201


@bp.put("/coupons/<string:orig_code>")
def admin_coupon_update(orig_code: str):
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    orig = conn.execute("SELECT * FROM coupons WHERE code = ?", (orig_code,)).fetchone()
    if not orig:
        return _err("未找到该优惠码", 404)
    vals, verr = _validate_coupon(conn, _payload(), orig_code=orig_code)
    if verr:
        return verr
    conn.execute(
        """UPDATE coupons SET code = ?, type = ?, value = ?, label = ?, min_subtotal = ?,
                  active = ?, max_uses = ?, expires_at = ? WHERE code = ?""",
        (vals["code"], vals["type"], vals["value"], vals["label"], vals["min_subtotal"],
         vals["active"], vals["max_uses"], vals["expires_at"], orig_code),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM coupons WHERE code = ?", (vals["code"],)).fetchone()
    return jsonify({"ok": True, "coupon": _admin_coupon(row)})


@bp.post("/coupons/<string:code>/toggle")
def admin_coupon_toggle(code: str):
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    row = conn.execute("SELECT * FROM coupons WHERE code = ?", (code,)).fetchone()
    if not row:
        return _err("未找到该优惠码", 404)
    new_val = 0 if row["active"] else 1
    conn.execute("UPDATE coupons SET active = ? WHERE code = ?", (new_val, code))
    conn.commit()
    row = conn.execute("SELECT * FROM coupons WHERE code = ?", (code,)).fetchone()
    return jsonify({"ok": True, "coupon": _admin_coupon(row)})


@bp.delete("/coupons/<string:code>")
def admin_coupon_delete(code: str):
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    row = conn.execute("SELECT * FROM coupons WHERE code = ?", (code,)).fetchone()
    if not row:
        return _err("未找到该优惠码", 404)
    conn.execute("DELETE FROM coupons WHERE code = ?", (code,))
    conn.commit()
    return jsonify({"ok": True, "deleted": code})


# ---------------------------------------------------------------------------
# 用户与订阅
# ---------------------------------------------------------------------------

def _sub_item(row) -> dict:
    return {
        "email": row["email"],
        "active": bool(row["active"]),
        "ts": (row.get("created_at") or "")[:16],
        "createdAt": row.get("created_at") or "",
    }


def _admin_users_payload(conn) -> dict:
    users = conn.execute(
        "SELECT * FROM users WHERE is_admin = 0 ORDER BY id ASC"
    ).fetchall()
    orders = conn.execute("SELECT user_id, email, total, status FROM orders").fetchall()
    out = []
    for u in users:
        em = (u["email"] or "").lower()
        mine = [
            o for o in orders
            if (o["user_id"] is not None and o["user_id"] == u["id"])
            or (o["email"] or "").lower() == em
        ]
        spent = sum(float(o["total"] or 0) for o in mine if (o["status"] or "") != "已退款")
        out.append({
            "id": u["id"],
            "name": u["name"],
            "email": u["email"],
            "username": u["username"],
            "role": "buyer",
            "status": u.get("status") or "active",
            "createdAt": (u.get("created_at") or "")[:16],
            "orderCount": len(mine),
            "totalSpent": money(spent),
        })
    subs = [
        _sub_item(r) for r in conn.execute(
            "SELECT * FROM subscriptions ORDER BY active DESC, id ASC"
        ).fetchall()
    ]
    return {"ok": True, "list": out, "subscribers": subs}


@bp.get("/users")
def admin_users():
    user, err = _admin_or_error()
    if err:
        return err
    return jsonify(_admin_users_payload(get_db()))


def _find_buyer(conn, uid=None, email=None):
    if uid is not None:
        return conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    return conn.execute(
        "SELECT * FROM users WHERE lower(email) = lower(?)", (email or "",)
    ).fetchone()


def _reset_password_impl(uid=None, email=None):
    data = _payload()
    password = str(data.get("password") or "")
    if len(password) < 6:
        return _err("新密码至少 6 位")
    conn = get_db()
    user = _find_buyer(conn, uid=uid, email=email)
    if not user:
        return _err("未找到该账号", 404)
    if user["is_admin"]:
        return _err("管理员账号不可通过该入口重置密码", 400)
    conn.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (generate_password_hash(password), user["id"]),
    )
    conn.commit()
    return jsonify({"ok": True, "email": user["email"], "message": "密码已重置"})


@bp.post("/users/password")
def admin_reset_password_by_email():
    user, err = _admin_or_error()
    if err:
        return err
    return _reset_password_impl(email=str(_payload().get("email") or "").strip())


@bp.post("/users/<int:uid>/password")
def admin_reset_password_by_id(uid: int):
    user, err = _admin_or_error()
    if err:
        return err
    return _reset_password_impl(uid=uid)


def _delete_user_impl(uid=None, email=None):
    conn = get_db()
    user = _find_buyer(conn, uid=uid, email=email)
    if not user:
        return _err("未找到该账号", 404)
    if user["is_admin"]:
        return _err("管理员账号不可删除", 400)
    conn.execute("DELETE FROM users WHERE id = ?", (user["id"],))
    conn.commit()
    return jsonify({"ok": True, "email": user["email"], "message": "账号已删除（历史订单保留）"})


@bp.delete("/users/<int:uid>")
def admin_delete_user_by_id(uid: int):
    user, err = _admin_or_error()
    if err:
        return err
    return _delete_user_impl(uid=uid)


@bp.delete("/users/<string:email>")
def admin_delete_user_by_email(email: str):
    user, err = _admin_or_error()
    if err:
        return err
    return _delete_user_impl(email=email)


def _set_user_status_impl(uid=None, email=None):
    data = _payload()
    status = str(data.get("status") or "").strip().lower()
    if status not in ("active", "disabled"):
        return _err("状态只能为 active 或 disabled")
    conn = get_db()
    user = _find_buyer(conn, uid=uid, email=email)
    if not user:
        return _err("未找到该账号", 404)
    if user["is_admin"]:
        return _err("管理员账号不可禁用或删除", 400)
    conn.execute("UPDATE users SET status = ? WHERE id = ?", (status, user["id"]))
    conn.commit()
    return jsonify({
        "ok": True,
        "id": user["id"],
        "email": user["email"],
        "status": status,
        "message": "账号已启用" if status == "active" else "账号已禁用，该用户将无法登录",
    })


@bp.post("/users/status")
def admin_user_status_by_email():
    user, err = _admin_or_error()
    if err:
        return err
    return _set_user_status_impl(email=str(_payload().get("email") or "").strip())


@bp.post("/users/<int:uid>/status")
def admin_user_status_by_id(uid: int):
    user, err = _admin_or_error()
    if err:
        return err
    return _set_user_status_impl(uid=uid)


@bp.get("/subscribers")
def admin_subscribers():
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    rows = conn.execute("SELECT * FROM subscriptions ORDER BY active DESC, id ASC").fetchall()
    return jsonify({"ok": True, "list": [_sub_item(r) for r in rows]})


@bp.post("/subscribers")
def admin_add_subscriber():
    user, err = _admin_or_error()
    if err:
        return err
    data = _payload()
    email = str(data.get("email") or "").strip().lower()
    if not EMAIL_RE.fullmatch(email):
        return _err("请输入有效的邮箱地址")
    conn = get_db()
    row = conn.execute("SELECT * FROM subscriptions WHERE email = ?", (email,)).fetchone()
    if row and row["active"]:
        return _err(f"邮箱 {email} 已在订阅名单中", 409)
    if row:
        conn.execute("UPDATE subscriptions SET active = 1 WHERE email = ?", (email,))
    else:
        conn.execute("INSERT INTO subscriptions(email, active) VALUES (?, 1)", (email,))
    conn.commit()
    row = conn.execute("SELECT * FROM subscriptions WHERE email = ?", (email,)).fetchone()
    return jsonify({"ok": True, "subscriber": _sub_item(row)}), 201


@bp.delete("/subscribers/<string:email>")
def admin_remove_subscriber(email: str):
    user, err = _admin_or_error()
    if err:
        return err
    email = (email or "").strip().lower()
    conn = get_db()
    row = conn.execute("SELECT * FROM subscriptions WHERE email = ?", (email,)).fetchone()
    if not row:
        return _err("未找到该订阅邮箱", 404)
    conn.execute("UPDATE subscriptions SET active = 0 WHERE email = ?", (email,))
    conn.commit()
    row = conn.execute("SELECT * FROM subscriptions WHERE email = ?", (email,)).fetchone()
    return jsonify({"ok": True, "subscriber": _sub_item(row)})


# ---------------------------------------------------------------------------
# 第二步：首页轮播图管理
# ---------------------------------------------------------------------------

def _image_options() -> list[str]:
    try:
        return sorted(
            p.name for p in IMAGES_DIR.iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_EXTS
        )
    except OSError:
        return []


def _valid_banner_link(url: str) -> bool:
    return url.startswith("/") and not url.startswith("//") or url.startswith("http://") or url.startswith("https://")


def _admin_banner(row) -> dict:
    return {
        "id": row["id"],
        "title": row.get("title") or "",
        "subtitle": row.get("subtitle") or "",
        "image": row.get("image") or "",
        "imgUrl": img_url(row.get("image") or ""),
        "linkUrl": row.get("link_url") or "",
        "sortOrder": int(row.get("sort_order") or 0),
        "enabled": bool(row.get("enabled", 1)),
        "createdAt": row.get("created_at") or "",
    }


def _banner_list(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM banners ORDER BY sort_order ASC, id ASC").fetchall()
    return [_admin_banner(r) for r in rows]


@bp.get("/banners")
def admin_banners():
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    return jsonify({"ok": True, "list": _banner_list(conn), "imageOptions": _image_options()})


def _validate_banner(data: dict, conn, existing=None):
    def pick(key, col, default=""):
        if key in data and data[key] is not None:
            return data[key]
        if existing is not None:
            return existing[col]
        return default

    title = str(pick("title", "title", "")).strip()
    subtitle = str(pick("subtitle", "subtitle", "")).strip()
    image = str(pick("image", "image", "")).strip()
    if "linkUrl" in data:
        link_url = str(data.get("linkUrl") or "").strip()
    elif "link_url" in data:
        link_url = str(data.get("link_url") or "").strip()
    elif existing is not None:
        link_url = str(existing.get("link_url") or "/products").strip()
    else:
        link_url = "/products"
    if not image:
        return None, _err("请填写轮播图图片地址")
    if len(image) > 300:
        return None, _err("图片地址不能超过 300 个字符")
    if len(title) > 120:
        return None, _err("标题不能超过 120 个字")
    if len(subtitle) > 200:
        return None, _err("副标题不能超过 200 个字")
    if not link_url:
        link_url = "/products"
    if len(link_url) > 500:
        return None, _err("跳转链接不能超过 500 个字符")
    if not _valid_banner_link(link_url):
        return None, _err("跳转链接仅支持站内路径（以 / 开头）或 http(s) 链接")
    sort_raw = data.get("sortOrder", data.get("sort_order")) if existing is not None else data.get("sortOrder", data.get("sort_order"))
    if sort_raw in (None, ""):
        if existing is not None:
            sort_order = int(existing.get("sort_order") or 0)
        else:
            max_sort = conn.execute("SELECT COALESCE(MAX(sort_order), 0) AS m FROM banners").fetchone()["m"]
            sort_order = int(max_sort) + 1
    else:
        try:
            sort_order = int(sort_raw)
        except (TypeError, ValueError):
            return None, _err("排序号必须为整数")
    if "enabled" in data:
        enabled = 1 if data.get("enabled") in (True, 1, "1", "true", "on") else 0
    elif existing is not None:
        enabled = 1 if existing.get("enabled", 1) else 0
    else:
        enabled = 1
    return {
        "title": title, "subtitle": subtitle, "image": image,
        "link_url": link_url, "sort_order": sort_order, "enabled": enabled,
    }, None


@bp.post("/banners")
def admin_banner_create():
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    vals, verr = _validate_banner(_payload(), conn)
    if verr:
        return verr
    row = conn.execute(
        """INSERT INTO banners(title, subtitle, image, link_url, sort_order, enabled)
           VALUES (?, ?, ?, ?, ?, ?) RETURNING *""",
        (vals["title"], vals["subtitle"], vals["image"], vals["link_url"], vals["sort_order"], vals["enabled"]),
    ).fetchone()
    conn.commit()
    return jsonify({"ok": True, "banner": _admin_banner(row)}), 201


@bp.put("/banners/<int:bid>")
def admin_banner_update(bid: int):
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    existing = conn.execute("SELECT * FROM banners WHERE id = ?", (bid,)).fetchone()
    if not existing:
        return _err("未找到该轮播图", 404)
    vals, verr = _validate_banner(_payload(), conn, existing)
    if verr:
        return verr
    row = conn.execute(
        """UPDATE banners SET title = ?, subtitle = ?, image = ?, link_url = ?, sort_order = ?, enabled = ?
           WHERE id = ? RETURNING *""",
        (vals["title"], vals["subtitle"], vals["image"], vals["link_url"], vals["sort_order"], vals["enabled"], bid),
    ).fetchone()
    conn.commit()
    return jsonify({"ok": True, "banner": _admin_banner(row)})


@bp.delete("/banners/<int:bid>")
def admin_banner_delete(bid: int):
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    row = conn.execute("SELECT id FROM banners WHERE id = ?", (bid,)).fetchone()
    if not row:
        return _err("未找到该轮播图", 404)
    conn.execute("DELETE FROM banners WHERE id = ?", (bid,))
    conn.commit()
    return jsonify({"ok": True, "deleted": bid, "list": _banner_list(conn)})


def _normalize_banner_sort(conn) -> None:
    rows = conn.execute("SELECT id FROM banners ORDER BY sort_order ASC, id ASC").fetchall()
    for idx, r in enumerate(rows, start=1):
        conn.execute("UPDATE banners SET sort_order = ? WHERE id = ?", (idx, r["id"]))


@bp.post("/banners/reorder")
def admin_banners_reorder():
    user, err = _admin_or_error()
    if err:
        return err
    data = request.get_json(silent=True)
    if isinstance(data, dict):
        raw_ids = data.get("ids") or data.get("order") or []
    elif isinstance(data, list):
        raw_ids = data
    else:
        raw_ids = []
    if not isinstance(raw_ids, list) or not raw_ids:
        return _err("缺少排好序的轮播图 id 数组")
    conn = get_db()
    existing_ids = {r["id"] for r in conn.execute("SELECT id FROM banners").fetchall()}
    ordered = []
    for v in raw_ids:
        try:
            bid = int(v)
        except (TypeError, ValueError):
            continue
        if bid in existing_ids and bid not in ordered:
            ordered.append(bid)
    with conn:
        for idx, bid in enumerate(ordered, start=1):
            conn.execute("UPDATE banners SET sort_order = ? WHERE id = ?", (idx, bid))
        _normalize_banner_sort(conn)
    return jsonify({"ok": True, "list": _banner_list(conn)})


# ---------------------------------------------------------------------------
# 第二步：热门产品（首页热销）管理
# ---------------------------------------------------------------------------

@bp.get("/hot-products")
def admin_hot_products():
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    featured_rows = conn.execute(
        "SELECT * FROM products WHERE is_featured = 1 ORDER BY hot_sort ASC, id = 1 DESC, sales DESC"
    ).fetchall()
    avail_rows = conn.execute(
        "SELECT * FROM products WHERE is_featured = 0 AND on_shelf = 1 ORDER BY sales DESC, id ASC"
    ).fetchall()
    return jsonify({
        "ok": True,
        "max": 8,
        "list": [_admin_product(r, _product_image_urls(conn, r)) for r in featured_rows],
        "available": [_admin_product(r, _product_image_urls(conn, r)) for r in avail_rows],
    })


@bp.post("/products/<int:product_id>/feature")
def admin_product_feature(product_id: int):
    user, err = _admin_or_error()
    if err:
        return err
    data = _payload()
    conn = get_db()
    row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if not row:
        return _err("未找到该商品", 404)
    if "featured" in data:
        want = data.get("featured") in (True, 1, "1", "true", "on")
    elif "isFeatured" in data:
        want = data.get("isFeatured") in (True, 1, "1", "true", "on")
    else:
        want = not bool(row.get("is_featured"))
    hot_sort = int(row.get("hot_sort") or 0)
    if want:
        if not row.get("is_featured"):
            n_feat = conn.execute(
                "SELECT COUNT(*) AS n FROM products WHERE is_featured = 1 AND id != ?", (product_id,)
            ).fetchone()["n"]
            if n_feat >= 8:
                return _err("首页最多展示 8 个热销商品，请先移除其他商品")
            if data.get("hotSort") not in (None, ""):
                try:
                    hot_sort = int(data.get("hotSort"))
                except (TypeError, ValueError):
                    return _err("热销排序号必须为整数")
            else:
                max_sort = conn.execute(
                    "SELECT COALESCE(MAX(hot_sort), 0) AS m FROM products WHERE is_featured = 1 AND id != ?",
                    (product_id,),
                ).fetchone()["m"]
                hot_sort = int(max_sort) + 1
        elif data.get("hotSort") not in (None, ""):
            try:
                hot_sort = int(data.get("hotSort"))
            except (TypeError, ValueError):
                return _err("热销排序号必须为整数")
        conn.execute("UPDATE products SET is_featured = 1, hot_sort = ? WHERE id = ?", (hot_sort, product_id))
    else:
        conn.execute("UPDATE products SET is_featured = 0, hot_sort = 0 WHERE id = ?", (product_id,))
    conn.commit()
    row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    return jsonify({"ok": True, "product": _admin_product(row, _product_image_urls(conn, row))})


def _featured_ordered(conn):
    return conn.execute(
        "SELECT * FROM products WHERE is_featured = 1 ORDER BY hot_sort ASC, id = 1 DESC, sales DESC"
    ).fetchall()


def _assign_hot_sort(conn, ids: list[int]) -> None:
    for idx, pid in enumerate(ids, start=1):
        conn.execute("UPDATE products SET hot_sort = ? WHERE id = ? AND is_featured = 1", (idx, pid))


@bp.post("/products/<int:product_id>/hot-sort")
def admin_product_hot_sort(product_id: int):
    user, err = _admin_or_error()
    if err:
        return err
    data = _payload()
    conn = get_db()
    row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if not row:
        return _err("未找到该商品", 404)
    if not row.get("is_featured"):
        return _err("该商品当前不在热销列表中")
    move = str(data.get("move") or "").strip().lower()
    if move in ("up", "down"):
        ordered = [r["id"] for r in _featured_ordered(conn)]
        idx = ordered.index(product_id)
        swap = idx - 1 if move == "up" else idx + 1
        if 0 <= swap < len(ordered):
            ordered[idx], ordered[swap] = ordered[swap], ordered[idx]
        with conn:
            _assign_hot_sort(conn, ordered)
    else:
        try:
            hot_sort = int(data.get("hotSort"))
        except (TypeError, ValueError):
            return _err("热销排序号必须为整数")
        if hot_sort < 0 or hot_sort > 9999:
            return _err("热销排序号需在 0–9999 之间")
        conn.execute("UPDATE products SET hot_sort = ? WHERE id = ?", (hot_sort, product_id))
        conn.commit()
    ordered_rows = _featured_ordered(conn)
    return jsonify({"ok": True, "list": [_admin_product(r, _product_image_urls(conn, r)) for r in ordered_rows]})


# ---------------------------------------------------------------------------
# 第二步：多品类管理
# ---------------------------------------------------------------------------

CATEGORY_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _admin_category(row) -> dict:
    return {
        "slug": row["slug"],
        "name": row["name"],
        "nameEn": row.get("name_en") or "",
        "sortOrder": int(row.get("sort_order") or 0),
        "productCount": int(row.get("product_count") or 0),
    }


def _category_list(conn) -> list[dict]:
    rows = conn.execute(
        """SELECT c.*, (SELECT COUNT(*) FROM products p WHERE p.category = c.slug) AS product_count
           FROM categories c ORDER BY c.sort_order ASC, c.slug ASC"""
    ).fetchall()
    return [_admin_category(r) for r in rows]


@bp.get("/categories")
def admin_categories():
    user, err = _admin_or_error()
    if err:
        return err
    return jsonify({"ok": True, "list": _category_list(get_db())})


@bp.post("/categories")
def admin_category_create():
    user, err = _admin_or_error()
    if err:
        return err
    data = _payload()
    conn = get_db()
    name = str(data.get("name") or "").strip()
    if not name:
        return _err("请填写品类名称")
    if len(name) > 60:
        return _err("品类名称不能超过 60 个字")
    name_en = str(data.get("nameEn") if data.get("nameEn") is not None else data.get("name_en") or "").strip()
    if len(name_en) > 80:
        return _err("英文名称不能超过 80 个字")
    slug = str(data.get("slug") or "").strip().lower()
    if not slug:
        base = re.sub(r"[^a-z0-9]+", "-", name_en.lower()).strip("-")
        if not base:
            base = "cat-" + str(int(datetime.now().timestamp()))
        slug = base
        n = 1
        while conn.execute("SELECT 1 FROM categories WHERE slug = ?", (slug,)).fetchone():
            n += 1
            slug = f"{base}-{n}"
    if len(slug) > 50 or not CATEGORY_SLUG_RE.fullmatch(slug):
        return _err("品类标识只能使用小写字母、数字与连字符（如 cat-dog-treats）")
    if conn.execute("SELECT 1 FROM categories WHERE slug = ?", (slug,)).fetchone():
        return _err(f"品类标识「{slug}」已存在，请换一个", 409)
    try:
        sort_order = int(data.get("sortOrder") if data.get("sortOrder") not in (None, "") else data.get("sort_order"))
    except (TypeError, ValueError):
        sort_order = int(conn.execute("SELECT COALESCE(MAX(sort_order), 0) AS m FROM categories").fetchone()["m"]) + 1
    if sort_order is None:
        sort_order = 0
    conn.execute(
        "INSERT INTO categories(slug, name, name_en, sort_order) VALUES (?, ?, ?, ?)",
        (slug, name, name_en or name, sort_order),
    )
    conn.commit()
    row = conn.execute(
        """SELECT c.*, (SELECT COUNT(*) FROM products p WHERE p.category = c.slug) AS product_count
           FROM categories c WHERE c.slug = ?""",
        (slug,),
    ).fetchone()
    return jsonify({"ok": True, "category": _admin_category(row), "list": _category_list(conn)}), 201


@bp.put("/categories/<string:slug>")
def admin_category_update(slug: str):
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    row = conn.execute("SELECT * FROM categories WHERE slug = ?", (slug,)).fetchone()
    if not row:
        return _err("未找到该品类", 404)
    data = _payload()
    name = str(data.get("name") if data.get("name") is not None else row["name"]).strip()
    if not name:
        return _err("请填写品类名称")
    if len(name) > 60:
        return _err("品类名称不能超过 60 个字")
    name_en = str(
        data.get("nameEn") if data.get("nameEn") is not None
        else (data.get("name_en") if data.get("name_en") is not None else (row.get("name_en") or ""))
    ).strip()
    sort_raw = data.get("sortOrder", data.get("sort_order"))
    if sort_raw in (None, ""):
        sort_order = int(row.get("sort_order") or 0)
    else:
        try:
            sort_order = int(sort_raw)
        except (TypeError, ValueError):
            return _err("排序号必须为整数")
    conn.execute(
        "UPDATE categories SET name = ?, name_en = ?, sort_order = ? WHERE slug = ?",
        (name, name_en or name, sort_order, slug),
    )
    conn.commit()
    row = conn.execute(
        """SELECT c.*, (SELECT COUNT(*) FROM products p WHERE p.category = c.slug) AS product_count
           FROM categories c WHERE c.slug = ?""",
        (slug,),
    ).fetchone()
    return jsonify({"ok": True, "category": _admin_category(row), "list": _category_list(conn)})


@bp.delete("/categories/<string:slug>")
def admin_category_delete(slug: str):
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    row = conn.execute("SELECT * FROM categories WHERE slug = ?", (slug,)).fetchone()
    if not row:
        return _err("未找到该品类", 404)
    count = conn.execute(
        "SELECT COUNT(*) AS n FROM products WHERE category = ?", (slug,)
    ).fetchone()["n"]
    if count > 0:
        return _err(f"该品类下还有 {count} 件商品，请先修改商品所属品类")
    conn.execute("DELETE FROM categories WHERE slug = ?", (slug,))
    conn.commit()
    return jsonify({"ok": True, "deleted": slug, "list": _category_list(conn)})


# ---------------------------------------------------------------------------
# 第二步：商品评论管理
# ---------------------------------------------------------------------------

def _admin_review(row) -> dict:
    return {
        "id": row["id"],
        "productId": row["product_id"],
        "productName": row.get("product_name") or "",
        "productImg": img_url(row.get("product_img") or ""),
        "author": row["author"],
        "avatar": row.get("avatar") or "",
        "location": row.get("location") or "",
        "rating": float(row.get("rating") or 0),
        "text": row["text"],
        "variantLabel": row.get("variant_label") or "",
        "isFeatured": bool(row.get("is_featured") or 0),
        "status": row.get("status") or "visible",
        "createdAt": row.get("created_at") or "",
    }


def _review_select(conn, rid: int):
    return conn.execute(
        """SELECT r.*, p.name AS product_name, p.img AS product_img
           FROM reviews r JOIN products p ON p.id = r.product_id WHERE r.id = ?""",
        (rid,),
    ).fetchone()


@bp.get("/reviews")
def admin_reviews():
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    where = ["1=1"]
    params: list = []
    product_id = (request.args.get("product_id") or "").strip()
    if product_id:
        try:
            pid = int(product_id)
        except ValueError:
            return _err("商品筛选参数无效")
        where.append("r.product_id = ?")
        params.append(pid)
    flag = (request.args.get("flag") or "all").strip().lower()
    if flag == "featured":
        where.append("r.is_featured = 1")
    elif flag == "visible":
        where.append("r.status = 'visible'")
    elif flag == "hidden":
        where.append("r.status = 'hidden'")
    keyword = (request.args.get("keyword") or "").strip()
    if keyword:
        like = f"%{keyword}%"
        where.append("(r.author ILIKE ? OR r.text ILIKE ? OR p.name ILIKE ?)")
        params.extend([like, like, like])
    rows = conn.execute(
        f"""SELECT r.*, p.name AS product_name, p.img AS product_img
            FROM reviews r JOIN products p ON p.id = r.product_id
            WHERE {' AND '.join(where)} ORDER BY r.id DESC""",
        params,
    ).fetchall()
    products = [
        {"id": r["id"], "name": r["name"]}
        for r in conn.execute("SELECT id, name FROM products ORDER BY id ASC").fetchall()
    ]
    counts = conn.execute(
        """SELECT COUNT(*) AS total,
                  SUM(CASE WHEN is_featured = 1 THEN 1 ELSE 0 END) AS featured,
                  SUM(CASE WHEN status = 'hidden' THEN 1 ELSE 0 END) AS hidden
           FROM reviews"""
    ).fetchone()
    return jsonify({
        "ok": True,
        "list": [_admin_review(r) for r in rows],
        "total": len(rows),
        "products": products,
        "counts": {
            "total": int(counts["total"] or 0),
            "featured": int(counts["featured"] or 0),
            "hidden": int(counts["hidden"] or 0),
        },
    })


@bp.post("/reviews/<int:rid>/feature")
def admin_review_feature(rid: int):
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    row = conn.execute("SELECT * FROM reviews WHERE id = ?", (rid,)).fetchone()
    if not row:
        return _err("未找到该评论", 404)
    data = _payload()
    if "isFeatured" in data or "featured" in data:
        raw = data.get("isFeatured", data.get("featured"))
        new_val = 1 if raw in (True, 1, "1", "true", "on") else 0
    else:
        new_val = 0 if int(row.get("is_featured") or 0) else 1
    conn.execute("UPDATE reviews SET is_featured = ? WHERE id = ?", (new_val, rid))
    conn.commit()
    return jsonify({"ok": True, "review": _admin_review(_review_select(conn, rid))})


@bp.post("/reviews/<int:rid>/status")
def admin_review_status(rid: int):
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    row = conn.execute("SELECT * FROM reviews WHERE id = ?", (rid,)).fetchone()
    if not row:
        return _err("未找到该评论", 404)
    status = str(_payload().get("status") or "").strip().lower()
    if status not in ("visible", "hidden"):
        status = "hidden" if (row.get("status") or "visible") == "visible" else "visible"
    conn.execute("UPDATE reviews SET status = ? WHERE id = ?", (status, rid))
    conn.commit()
    return jsonify({"ok": True, "review": _admin_review(_review_select(conn, rid))})


@bp.delete("/reviews/<int:rid>")
def admin_review_delete(rid: int):
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    row = conn.execute("SELECT id FROM reviews WHERE id = ?", (rid,)).fetchone()
    if not row:
        return _err("未找到该评论", 404)
    conn.execute("DELETE FROM reviews WHERE id = ?", (rid,))
    conn.commit()
    return jsonify({"ok": True, "deleted": rid})


# ---------------------------------------------------------------------------
# 演示工具：生成演示数据 / 重置业务数据
# ---------------------------------------------------------------------------

def _next_demo_order_no(conn, day_str: str, seq_box: dict) -> str:
    n = seq_box.get(day_str, 0) + 1
    while True:
        candidate = f"PF{day_str.replace('-', '')}-S{n:02d}"
        exists = conn.execute("SELECT 1 FROM orders WHERE order_no = ?", (candidate,)).fetchone()
        if not exists:
            seq_box[day_str] = n
            return candidate
        n += 1


def seed_demo_data(conn) -> dict:
    """Append a demo batch: 24 orders (all fulfilment stages), 3 returns, 1169 tracking events."""
    prices = {r["id"]: float(r["price"]) for r in conn.execute("SELECT id, price FROM products").fetchall()}
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM products").fetchall()}
    imgs = {r["id"]: r["img"] for r in conn.execute("SELECT id, img FROM products").fetchall()}
    p1, p16, p17, p24 = prices.get(1, 89.0), prices.get(16, 29.0), prices.get(17, 19.0), prices.get(24, 39.0)

    combos = [
        ([(1, 1), (16, 1)], ""),
        ([(1, 1)], ""),
        ([(1, 1), (16, 1)], "PURR10"),
        ([(1, 1), (16, 2)], ""),
        ([(1, 1)], "PURR10"),
        ([(16, 1), (17, 1), (24, 1)], ""),
        ([(1, 1), (16, 1)], ""),
        ([(24, 1), (17, 1)], ""),
        ([(1, 1), (16, 1)], "WELCOME"),
        ([(16, 2)], ""),
        ([(1, 1)], ""),
        ([(24, 2)], ""),
        ([(1, 1), (16, 1)], "PURR10"),
        ([(17, 2), (24, 1)], ""),
        ([(1, 1)], ""),
        ([(1, 1), (16, 1)], ""),
        ([(16, 1), (17, 1)], ""),
        ([(1, 1)], "PURR10"),
        ([(24, 1), (16, 1)], ""),
        ([(1, 1)], ""),
        ([(17, 1), (24, 2)], ""),
        ([(1, 1), (16, 1)], ""),
        ([(16, 3)], ""),
        ([(1, 1)], "WELCOME"),
    ]
    buyers = [
        ("王女士", "wang.mei@example.com"), ("李先生", "li.lei@example.com"),
        ("张女士", "zhang.yu@example.com"), ("陈先生", "chen.h@example.com"),
        ("赵女士", "zhao.lin@example.com"), ("周先生", "zhou.k@example.com"),
    ]
    # (status_index, days_ago, hour) for 24 orders: idx0=8, idx1=6, idx2=5, idx3=5
    plan = (
        [(0, 0, 9 + i) for i in range(8)]
        + [(1, 1, 10), (1, 1, 14), (1, 1, 18), (1, 2, 11), (1, 2, 15), (1, 2, 20)]
        + [(2, 2, 16), (2, 3, 9), (2, 3, 13), (2, 4, 10), (2, 4, 17)]
        + [(3, 3, 12), (3, 4, 15), (3, 5, 9), (3, 5, 19), (3, 6, 11)]
    )
    today = datetime.now()
    now = _now()
    seq_box: dict = {}
    inserted_orders = 0
    inserted_order_nos = []
    signed_order_rows = []
    for i, ((idx, days_ago, hour), (items_spec, coupon)) in enumerate(zip(plan, combos)):
        day = (today - timedelta(days=days_ago))
        day_str = day.strftime("%Y-%m-%d")
        if days_ago == 0:
            ts = (today - timedelta(minutes=3 * (8 - i))).strftime("%Y-%m-%d %H:%M:%S")
        else:
            ts = f"{day_str} {hour:02d}:{(i * 7) % 60:02d}:00"
        order_no = _next_demo_order_no(conn, day_str, seq_box)
        subtotal = round(sum(prices.get(pid, 0.0) * qty for pid, qty in items_spec), 2)
        discount = 0.0
        if coupon == "PURR10":
            discount = round(subtotal * 0.10, 2)
        elif coupon == "WELCOME" and subtotal > 0:
            discount = min(subtotal, 20.0)
        total = round(subtotal - discount, 2)
        name, email = buyers[i % len(buyers)]
        pay_m = ["paypal", "alipay", "wechat"][i % 3]
        pay_n = {"wechat": "微信支付", "alipay": "支付宝支付", "paypal": "PayPal"}[pay_m]
        tracking = ""
        carrier = ""
        logs = [{"status": "已下单", "time": ts}]
        base_dt = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
        if idx >= 1:
            tracking = "SF" + str(7000000000 + i * 137).zfill(10)
            carrier = CARRIERS[i % 4]
            logs.append({"status": "已发货", "time": (base_dt + timedelta(hours=5)).strftime("%Y-%m-%d %H:%M:%S")})
        if idx >= 2:
            logs.append({"status": "运输中", "time": (base_dt + timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")})
        if idx >= 3:
            logs.append({"status": "已签收", "time": (base_dt + timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")})
        status_name = STEP_NAMES[idx]
        demo_vid = f"v{i + 1:04d}"
        cur = conn.execute(
            """INSERT INTO orders
               (order_no, user_id, session_key, visitor_id, email, name, phone, country, state, city, zip, address,
                payment_method, payment_name, subtotal, discount, shipping, total, coupon_code,
                status, status_index, tracking_no, shipping_carrier, status_logs_json, created_at,
                pay_status, pay_channel, paid_at)
               VALUES (?, NULL, '', ?, ?, ?, ?, '美国', 'California', 'San Jose', '95112', ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?,
                       'paid', ?, ?)
               RETURNING id""",
            (
                order_no, demo_vid, email, name, f"+1 555 010 {(1000 + i * 7) % 10000:04d}",
                f"{100 + i} Demo Street", pay_m, pay_n, subtotal, discount, total,
                coupon, status_name, idx, tracking, carrier,
                json.dumps(logs, ensure_ascii=False), ts, pay_m, ts,
            ),
        )
        order_id = cur.fetchone()["id"]
        inserted_order_nos.append(order_no)
        for pid, qty in items_spec:
            conn.execute(
                """INSERT INTO order_items(order_id, product_id, name, variant, price, qty, img)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (order_id, pid, names.get(pid, "商品"), ("深青绿 · 3L" if pid == 1 else ""),
                 prices.get(pid, 0.0), qty, imgs.get(pid, "")),
            )
        inserted_orders += 1
        if idx == 3:
            signed_order_rows.append((order_id, order_no, name, email, i))

    # 3 returns on signed orders: 2 待审核 + 1 已通过
    inserted_returns = 0
    return_plan = [
        ("退货", "出粮口偶尔卡粮，想退货（演示数据）", "待审核", None),
        ("换货", "想换成 6L 大容量款（演示数据）", "待审核", None),
        ("保修", "出粮声音变大，申请质保检修（演示数据）", "已通过", None),
    ]
    for k, (rtype, reason, rstatus, _x) in enumerate(return_plan):
        if k >= len(signed_order_rows):
            break
        order_id, order_no, name, email, _i = signed_order_rows[k]
        day_str = order_no[2:10]
        rno = f"RT{day_str}-D{k + 1:02d}"
        suffix = 1
        while conn.execute("SELECT 1 FROM returns WHERE return_no = ?", (rno,)).fetchone():
            suffix += 1
            rno = f"RT{day_str}-D{k + 1:02d}{suffix}"
        note = ""
        reviewed_at = ""
        if rstatus == "已通过":
            order_row = conn.execute("SELECT total, created_at FROM orders WHERE id = ?", (order_id,)).fetchone()
            note = f"审核通过，将在 5–7 个工作日内按原支付方式退回 ${money(order_row['total']):.2f}（演示）"
            reviewed_at = _now()
        conn.execute(
            """INSERT INTO returns(return_no, user_id, order_id, type, reason, status, review_note, reviewed_at)
               VALUES (?, NULL, ?, ?, ?, ?, ?, ?)""",
            (rno, order_id, rtype, reason, rstatus, note, reviewed_at),
        )
        inserted_returns += 1

    # 1169 条埋点事件：1000 访客访问 + 95 加购 + 50 发起结算 + 24 支付成功
    events = []
    for i in range(1, 1001):
        events.append(("page_view", json.dumps({"vid": f"v{i:04d}", "path": "/"}, ensure_ascii=False)))
    for i in range(1, 96):
        events.append(("add_to_cart", json.dumps({"vid": f"v{i:04d}", "product_id": 1 if i % 2 else 16}, ensure_ascii=False)))
    for i in range(1, 51):
        events.append(("begin_checkout", json.dumps({"vid": f"v{i:04d}", "items": 2}, ensure_ascii=False)))
    for i in range(1, 25):
        demo_order_no = inserted_order_nos[i - 1] if i - 1 < len(inserted_order_nos) else ""
        events.append(("purchase", json.dumps({
            "vid": f"v{i:04d}", "order_no": demo_order_no, "value": 106.2, "payment_type": "demo",
        }, ensure_ascii=False)))
    conn.executemany(
        "INSERT INTO events(event, payload, created_at) VALUES (?, ?, ?)",
        [(ev, pl, now) for ev, pl in events],
    )
    conn.commit()
    return {"orders": inserted_orders, "returns": inserted_returns, "events": len(events)}


def reset_business_data(conn) -> None:
    """清空业务数据并恢复商品/优惠码/评论/轮播默认值；保留用户账号、订阅与管理员登录态。"""
    conn.execute(
        "TRUNCATE TABLE order_items, returns, orders, cart_items, carts, events, verification_codes RESTART IDENTITY"
    )
    default_variants = _default_variant_stock()
    seed_products = build_products()
    seed_categories = list(CATEGORIES)
    seed_slugs = [c[0] for c in seed_categories]

    # 1) 商品恢复初始值（含分类、图片、描述、标签、上下架、热门标记）
    for p in seed_products:
        conn.execute(
            """UPDATE products SET category = ?, name = ?, price = ?, origin_price = ?, img = ?,
                      description = ?, tag = ?, badge = ?, stock = ?, sales = ?,
                      description_en = ?, tag_en = ?, badge_en = ?,
                      newest = ?, on_shelf = 1, hot_sort = 0, is_featured = ?, is_addon = ? WHERE id = ?""",
            (p["category"], p["name"], p["price"], p["origin_price"], p["img"],
             p["description"], p["tag"], p["badge"], p["stock"], p["sales"],
             p.get("description_en", ""), p.get("tag_en", ""), p.get("badge_en", ""),
             p["newest"], p["is_featured"], p["is_addon"], p["id"]),
        )
        if p["id"] == 1:
            for _color, _size, label, _sku, vprice, vstock, _is_default in PRODUCT_1_VARIANTS:
                conn.execute(
                    """UPDATE product_variants SET price = ?, stock = ?
                       WHERE product_id = 1 AND label = ?""",
                    (vprice, default_variants.get(label, vstock), label),
                )
        else:
            conn.execute(
                "UPDATE product_variants SET stock = ? WHERE product_id = ?", (p["stock"], p["id"])
            )

    # 2) 品类恢复初始 3 个，删除演示中新增的空品类（此时商品已改回初始分类）
    for slug, name, name_en, sort_order in seed_categories:
        conn.execute(
            """INSERT INTO categories(slug, name, name_en, sort_order) VALUES (?, ?, ?, ?)
               ON CONFLICT(slug) DO UPDATE SET name = excluded.name, name_en = excluded.name_en,
                                               sort_order = excluded.sort_order""",
            (slug, name, name_en, sort_order),
        )
    for row in conn.execute("SELECT slug FROM categories").fetchall():
        if row["slug"] not in seed_slugs:
            conn.execute("DELETE FROM categories WHERE slug = ?", (row["slug"],))

    # 3) 商品多图恢复初始种子（商品 1 三张演示图 + 其余商品主图，再补两张演示细节图）
    conn.execute("DELETE FROM product_images")
    for pid, url, alt, sort_order in PRODUCT_IMAGES:
        conn.execute(
            "INSERT INTO product_images(product_id, url, alt, sort_order) VALUES (?, ?, ?, ?)",
            (pid, url, alt, sort_order),
        )
    for p in seed_products:
        if p["id"] != 1:
            conn.execute(
                "INSERT INTO product_images(product_id, url, alt, sort_order) VALUES (?, ?, ?, 1)",
                (p["id"], p["img"], p["name"]),
            )
    ensure_demo_multi_images(conn)

    # 4) 评论恢复初始 59 条种子评论（清掉演示中买家发表的测试评论）
    conn.execute("DELETE FROM reviews")
    conn.executemany(
        """INSERT INTO reviews(product_id, author, avatar, location, rating, text, variant_label, is_featured, text_en, location_en)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        build_reviews(),
    )
    conn.execute("SELECT setval(pg_get_serial_sequence('reviews', 'id'), GREATEST((SELECT COALESCE(MAX(id), 1) FROM reviews), 1))")

    # 5) 轮播恢复默认 1 条启用（home-hero.jpg）
    conn.execute("DELETE FROM banners")
    ensure_default_banner(conn)

    # 6) 优惠码恢复初始 2 条
    conn.execute("DELETE FROM coupons")
    for code, ctype, value, label, min_subtotal, active, max_uses, used_count in COUPONS:
        conn.execute(
            """INSERT INTO coupons(code, type, value, label, min_subtotal, active, max_uses, used_count, expires_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, '')""",
            (code, ctype, value, label, min_subtotal, active, max_uses, used_count),
        )
    conn.commit()


@bp.post("/demo/seed")
def admin_demo_seed():
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    result = seed_demo_data(conn)
    return jsonify({"ok": True, "orders": result["orders"], "returns": result["returns"],
                    "events": result["events"], "message": "已生成演示数据"})


@bp.post("/demo/reset")
def admin_demo_reset():
    user, err = _admin_or_error()
    if err:
        return err
    conn = get_db()
    reset_business_data(conn)
    return jsonify({"ok": True, "message": "业务数据已重置为初始状态"})
