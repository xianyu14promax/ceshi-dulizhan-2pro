"""商家管理后台 API（/api/admin/*）。

所有接口返回 JSON；未登录返回 401，登录但不是管理员返回 403。
数据全部落在 PostgreSQL（products / orders / returns / coupons / users / subscriptions / events）。
"""
from __future__ import annotations

import json
import math
import re
from datetime import date, datetime, timedelta

from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db
from .seed_data import COUPONS, PRODUCT_1_VARIANTS, build_products
from .services import STEP_NAMES, img_url, money, order_public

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
    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE username = ? OR lower(email) = lower(?)", (account, account)
    ).fetchone()
    if not user or not check_password_hash(user["password_hash"], password):
        return _err("管理员账号或密码错误（演示账号 admin / 123456）", 401)
    if not user["is_admin"]:
        return _err("该账号为普通买家账号，无商家后台权限，请使用管理员账号登录", 403, "buyer")
    if (user.get("status") or "active") != "active":
        return _err("该账号已被禁用，无法登录商家后台", 403, "disabled")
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


def compute_stats(conn) -> dict:
    events = conn.execute("SELECT id, event, payload FROM events").fetchall()
    all_vids, visit_vids, cart_vids, checkout_vids, purchase_vids = set(), set(), set(), set(), set()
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
            purchase_vids.add(vid)

    orders = conn.execute("SELECT total, status, status_index, created_at FROM orders").fetchall()
    order_count = len(orders)
    revenue = money(sum(float(o["total"] or 0) for o in orders if (o["status"] or "") != "已退款"))
    pending_orders = sum(
        1 for o in orders
        if (o["status"] or "") != "已退款" and int(o["status_index"] or 0) == 0
    )
    pending_returns = conn.execute(
        "SELECT COUNT(*) AS n FROM returns WHERE status = '待审核'"
    ).fetchone()["n"]
    subscriber_count = conn.execute(
        "SELECT COUNT(DISTINCT lower(email)) AS n FROM subscriptions WHERE active = 1"
    ).fetchone()["n"]

    visitors = len(all_vids)
    add_cart_rate = (len(cart_vids) / visitors * 100.0) if visitors else 0.0
    conversion_rate = (order_count / visitors * 100.0) if visitors else 0.0
    cart_abandon_rate = (1 - order_count / len(checkout_vids)) * 100.0 if checkout_vids else 0.0
    cart_abandon_rate = max(0.0, min(100.0, cart_abandon_rate))

    today = date.today()
    trend = []
    trend_index = {}
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        key = d.isoformat()
        item = {"date": key, "label": f"{d.month}/{d.day}", "orders": 0, "total": 0.0}
        trend.append(item)
        trend_index[key] = item
    for o in orders:
        if (o["status"] or "") == "已退款":
            continue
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
        {"key": "purchase", "name": "提交订单", "users": len(purchase_vids)},
    ]
    return {
        "visitors": visitors,
        "visitUsers": len(visit_vids),
        "cartUsers": len(cart_vids),
        "checkoutUsers": len(checkout_vids),
        "purchaseUsers": len(purchase_vids),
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
        counts[str(i)] = sum(
            1 for o in all_orders if not o["refunded"] and int(o["statusIndex"]) == i
        )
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
            if o["refunded"] or int(o["statusIndex"]) != int(st):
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
    conn.execute("UPDATE orders SET status = '已退款' WHERE id = ?", (row["order_id"],))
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

def _admin_product(row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "cat": row["category"],
        "price": money(row["price"]),
        "originPrice": money(row["origin_price"]) if row.get("origin_price") is not None else None,
        "stock": int(row["stock"] or 0),
        "onShelf": bool(row.get("on_shelf", 1)),
        "img": img_url(row["img"]),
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
    return jsonify({"ok": True, "list": [_admin_product(r) for r in rows]})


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
    on_raw = data.get("onShelf", row.get("on_shelf", 1))
    on_shelf = 1 if on_raw in (True, 1, "1", "true", "on") else 0
    if "isFeatured" in data:
        feat_raw = data.get("isFeatured")
        is_featured = 1 if feat_raw in (True, 1, "1", "true", "on") else 0
    else:
        is_featured = 1 if int(row.get("is_featured") or 0) else 0

    conn.execute(
        "UPDATE products SET name = ?, price = ?, origin_price = ?, stock = ?, on_shelf = ?, is_featured = ? WHERE id = ?",
        (name, price, origin, stock, on_shelf, is_featured, product_id),
    )
    if product_id == 1:
        conn.execute("UPDATE product_variants SET stock = ? WHERE product_id = 1", (stock,))
    conn.commit()
    row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    return jsonify({"ok": True, "product": _admin_product(row)})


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
        pay_m = ["paypal", "stripe", "apple"][i % 3]
        pay_n = {"paypal": "PayPal", "stripe": "Stripe", "apple": "Apple Pay"}[pay_m]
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
        cur = conn.execute(
            """INSERT INTO orders
               (order_no, user_id, session_key, email, name, phone, country, state, city, zip, address,
                payment_method, payment_name, subtotal, discount, shipping, total, coupon_code,
                status, status_index, tracking_no, shipping_carrier, status_logs_json, created_at)
               VALUES (?, NULL, '', ?, ?, ?, '美国', 'California', 'San Jose', '95112', ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?)
               RETURNING id""",
            (
                order_no, email, name, f"+1 555 010 {(1000 + i * 7) % 10000:04d}",
                f"{100 + i} Demo Street", pay_m, pay_n, subtotal, discount, total,
                coupon, status_name, idx, tracking, carrier,
                json.dumps(logs, ensure_ascii=False), ts,
            ),
        )
        order_id = cur.fetchone()["id"]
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

    # 1169 条埋点事件：1000 访客访问 + 95 加购 + 50 发起结算 + 24 下单
    events = []
    for i in range(1, 1001):
        events.append(("page_view", json.dumps({"vid": f"v{i:04d}", "path": "/"}, ensure_ascii=False)))
    for i in range(1, 96):
        events.append(("add_to_cart", json.dumps({"vid": f"v{i:04d}", "product_id": 1 if i % 2 else 16}, ensure_ascii=False)))
    for i in range(1, 51):
        events.append(("begin_checkout", json.dumps({"vid": f"v{i:04d}", "items": 2}, ensure_ascii=False)))
    for i in range(1, 25):
        events.append(("purchase", json.dumps({"vid": f"v{i:04d}", "value": 106.2}, ensure_ascii=False)))
    conn.executemany(
        "INSERT INTO events(event, payload, created_at) VALUES (?, ?, ?)",
        [(ev, pl, now) for ev, pl in events],
    )
    conn.commit()
    return {"orders": inserted_orders, "returns": inserted_returns, "events": len(events)}


def reset_business_data(conn) -> None:
    """Clear business data and restore catalogue/coupon defaults; keep users & passwords."""
    conn.execute(
        "TRUNCATE TABLE order_items, returns, orders, cart_items, carts, events RESTART IDENTITY"
    )
    default_variants = _default_variant_stock()
    for p in build_products():
        conn.execute(
            """UPDATE products SET name = ?, price = ?, origin_price = ?, stock = ?, sales = ?,
                      newest = ?, on_shelf = 1, hot_sort = 0, is_featured = ?, is_addon = ? WHERE id = ?""",
            (p["name"], p["price"], p["origin_price"], p["stock"], p["sales"], p["newest"],
             p["is_featured"], p["is_addon"], p["id"]),
        )
        if p["id"] == 1:
            for color, size, label, sku, vprice, vstock, is_default in PRODUCT_1_VARIANTS:
                conn.execute(
                    """UPDATE product_variants SET price = ?, stock = ?
                       WHERE product_id = 1 AND label = ?""",
                    (vprice, default_variants.get(label, vstock), label),
                )
        else:
            conn.execute(
                "UPDATE product_variants SET stock = ? WHERE product_id = ?", (p["stock"], p["id"])
            )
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
