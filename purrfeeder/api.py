from __future__ import annotations

import json
import time

from flask import Blueprint, g, jsonify, request, session

from .db import get_db
from .services import (
    _localize_review,
    add_cart_item,
    apply_coupon,
    cart_summary,
    category_rows,
    create_order,
    create_return,
    featured_products,
    get_address,
    get_prefs,
    get_product,
    get_subscription,
    hot_reviews,
    list_faqs,
    list_orders,
    list_products,
    list_returns,
    list_shipping_methods,
    remove_cart_item,
    save_address,
    save_prefs,
    subscribe,
    unsubscribe,
    update_cart_item,
)

bp = Blueprint("api", __name__, url_prefix="/api")


def _payload() -> dict:
    return request.get_json(silent=True) or {}


def _error(message: str, status: int = 400):
    return jsonify({"ok": False, "error": message}), status


def _uid() -> int | None:
    """当前登录买家 ID；账号被管理员禁用/删除后旧会话立即失效（与后台鉴权口径一致）。"""
    uid = session.get("user_id")
    if not uid:
        return None
    row = get_db().execute("SELECT status FROM users WHERE id = ?", (uid,)).fetchone()
    if not row or (row.get("status") or "active") != "active":
        session.pop("user_id", None)
        session.pop("admin_role", None)
        return None
    return uid


def _current_user(conn):
    uid = _uid()
    if not uid:
        return None
    return conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()


@bp.get("/health")
def health():
    return jsonify({"ok": True, "service": "purrfeeder"})


# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------

@bp.get("/products")
def products():
    conn = get_db()
    category = request.args.get("cat") or request.args.get("category") or "main"
    slugs = [c["slug"] for c in category_rows(conn)]
    if category not in slugs:
        category = "main" if "main" in slugs else (slugs[0] if slugs else "main")
    try:
        page = int(request.args.get("page", 1))
    except ValueError:
        page = 1
    result = list_products(
        conn,
        category=category,
        pet=request.args.get("pet", "全部"),
        multi=request.args.get("multi", "全部"),
        cap=request.args.get("cap", "全部"),
        sort=request.args.get("sort", "sales"),
        order=request.args.get("order", "desc"),
        q=request.args.get("q", ""),
        page=page,
        per_page=5,
        lang=getattr(g, "lang", "zh"),
    )
    return jsonify({"ok": True, **result, "filters": {
        "category": category,
        "pet": request.args.get("pet", "全部"),
        "multi": request.args.get("multi", "全部"),
        "cap": request.args.get("cap", "全部"),
        "sort": request.args.get("sort", "sales"),
        "order": request.args.get("order", "desc"),
        "q": request.args.get("q", ""),
    }})


@bp.get("/products/<int:product_id>")
def product_detail(product_id: int):
    conn = get_db()
    product = get_product(conn, product_id, getattr(g, "lang", "zh"))
    if not product:
        return _error("商品不存在", 404)
    return jsonify({"ok": True, "product": product})


# ---------------------------------------------------------------------------
# 各页面 AJAX 动态加载的 JSON 接口（数据全部来自数据库，字段与表结构一致）
# ---------------------------------------------------------------------------

@bp.get("/home/hot-products")
def home_hot_products():
    """首页热销商品区：products + product_variants 序列化后的字段。"""
    return jsonify({"ok": True, "items": featured_products(get_db(), getattr(g, "lang", "zh"))})


@bp.get("/home/reviews")
def home_reviews():
    """首页用户评价区：reviews JOIN products，支持 ?limit= 参数。"""
    limit = request.args.get("limit", type=int) or 6
    limit = max(1, min(limit, 24))
    return jsonify({"ok": True, "reviews": hot_reviews(get_db(), limit, getattr(g, "lang", "zh"))})


@bp.get("/about")
def about_data():
    """关于页买家口碑区：精选评价 + 评价总数/平均分。"""
    conn = get_db()
    stats = conn.execute(
        """SELECT COUNT(*) AS n, AVG(r.rating) AS avg_rating
           FROM reviews r JOIN products p ON p.id = r.product_id
           WHERE r.status = 'visible' AND p.on_shelf = 1"""
    ).fetchone()
    return jsonify({
        "ok": True,
        "reviews": hot_reviews(conn, 3, getattr(g, "lang", "zh")),
        "review_count": int(stats["n"] or 0),
        "review_avg": round(float(stats["avg_rating"] or 0), 1),
    })


@bp.get("/products/<int:product_id>/reviews")
def product_reviews_list(product_id: int):
    """商品详情页评价列表：按商品 ID（参数）异步加载 reviews 表。"""
    conn = get_db()
    row = conn.execute("SELECT id FROM products WHERE id = ?", (product_id,)).fetchone()
    if not row:
        return _error("商品不存在", 404)
    rows = conn.execute(
        "SELECT * FROM reviews WHERE product_id = ? AND status = 'visible' ORDER BY is_featured DESC, id DESC",
        (product_id,),
    ).fetchall()
    reviews = [_localize_review(dict(r), getattr(g, "lang", "zh")) for r in rows]
    return jsonify({"ok": True, "product_id": product_id, "total": len(reviews), "reviews": reviews})


@bp.get("/faqs")
def faqs_list():
    """客服中心 FAQ：支持 ?cat=orders|shipping|returns|product 按分类加载。"""
    cat = (request.args.get("cat") or request.args.get("category") or "all").strip()
    return jsonify({"ok": True, "category": cat, "items": list_faqs(get_db(), cat, getattr(g, "lang", "zh"))})


@bp.get("/shipping-methods")
def shipping_methods_list():
    """政策页配送与物流表格：shipping_methods 表。"""
    return jsonify({"ok": True, "items": list_shipping_methods(get_db(), getattr(g, "lang", "zh"))})


@bp.post("/products/<int:product_id>/reviews")
def product_review_create(product_id: int):
    """买家发表商品评价：作者身份强制取自登录 session，不信前端传入的 author。"""
    conn = get_db()
    user = _current_user(conn)
    if not user:
        return _error("请先登录后再发表评价", 401)
    if user.get("status", "active") != "active":
        return _error("账号已被禁用，无法发表评价", 403)
    product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if not product:
        return _error("商品不存在", 404)
    if product.get("on_shelf", 1) in (0, False):
        return _error("该商品已下架，无法评价", 400)
    data = _payload()
    try:
        rating = int(data.get("rating", 5))
    except (TypeError, ValueError):
        return _error("评分必须是 1–5 的整数")
    if rating < 1 or rating > 5:
        return _error("评分必须是 1–5 的整数")
    text = str(data.get("text") or data.get("content") or "").strip()
    if not text:
        return _error("请填写评价内容")
    if len(text) > 1000:
        return _error("评价内容不能超过 1000 字")
    author = (user.get("name") or user.get("username") or "匿名买家").strip()
    avatar = author[:1]
    location = "认证买家"
    addr = conn.execute("SELECT city, state FROM addresses WHERE user_id = ?", (user["id"],)).fetchone()
    if addr and (addr.get("city") or addr.get("state")):
        location = " · ".join([x for x in (addr.get("city"), addr.get("state")) if x])
    # 「已购用户」标签必须基于真实已支付订单，未买过的注册买家不能冒充已购
    bought = conn.execute(
        """SELECT 1 FROM order_items oi JOIN orders o ON o.id = oi.order_id
           WHERE oi.product_id = ? AND o.user_id = ? AND o.pay_status = 'paid'
             AND o.status NOT IN ('已取消', '已退款') LIMIT 1""",
        (product_id, user["id"]),
    ).fetchone()
    variant_label = "已购用户" if bought else "注册买家"
    row = conn.execute(
        """INSERT INTO reviews(product_id, author, avatar, location, rating, text, variant_label, is_featured, status)
           VALUES (?, ?, ?, ?, ?, ?, ?, 0, 'visible')
           RETURNING *""",
        (product_id, author, avatar, location, float(rating), text, variant_label),
    ).fetchone()
    conn.commit()
    review = _localize_review(dict(row), getattr(g, "lang", "zh"))
    return jsonify({"ok": True, "review": review}), 201


# ---------------------------------------------------------------------------
# Cart
# ---------------------------------------------------------------------------

@bp.get("/cart")
def cart_get():
    return jsonify({"ok": True, "cart": cart_summary(get_db())})


@bp.post("/cart/items")
def cart_add():
    data = _payload()
    conn = get_db()
    try:
        product_id = int(data.get("product_id") or data.get("id"))
    except (TypeError, ValueError):
        return _error("商品参数无效")
    try:
        summary = add_cart_item(
            conn,
            product_id,
            str(data.get("variant", "")),
            data.get("qty", 1),
        )
    except ValueError as exc:
        return _error(str(exc))
    return jsonify({"ok": True, "cart": summary})


@bp.patch("/cart/items/<int:item_id>")
def cart_update(item_id: int):
    data = _payload()
    conn = get_db()
    try:
        summary = update_cart_item(conn, item_id, data.get("qty"))
    except ValueError as exc:
        return _error(str(exc))
    return jsonify({"ok": True, "cart": summary})


@bp.delete("/cart/items/<int:item_id>")
def cart_delete(item_id: int):
    summary = remove_cart_item(get_db(), item_id)
    return jsonify({"ok": True, "cart": summary})


@bp.post("/cart/coupon")
def cart_coupon():
    data = _payload()
    conn = get_db()
    try:
        summary, message = apply_coupon(conn, str(data.get("code", "")))
    except ValueError as exc:
        return _error(str(exc))
    return jsonify({"ok": True, "cart": summary, "message": message})


@bp.delete("/cart/coupon")
def cart_coupon_delete():
    conn = get_db()
    summary, message = apply_coupon(conn, "")
    return jsonify({"ok": True, "cart": summary, "message": message})


# ---------------------------------------------------------------------------
# Orders / returns / profile
# ---------------------------------------------------------------------------

@bp.post("/orders")
def orders_create():
    data = _payload()
    conn = get_db()
    address = data.get("address") if isinstance(data.get("address"), dict) else {}
    payload = {**address, **{k: v for k, v in data.items() if k != "address"}}
    # The cart page sends fName/fPhone/... (matching the address book form),
    # while create_order() uses the database column names.
    alias = {
        "name": "fName", "phone": "fPhone", "email": "fEmail", "country": "fCountry",
        "state": "fState", "city": "fCity", "zip": "fZip", "address": "fAddr",
    }
    for key, form_key in alias.items():
        if not payload.get(key) and payload.get(form_key) is not None:
            payload[key] = payload.get(form_key)
    try:
        order = create_order(conn, payload, _uid())
    except ValueError as exc:
        return _error(str(exc))
    # 登录用户顺手保存收货地址，下次结算自动带出
    if _uid():
        try:
            save_address(conn, _uid(), {
                "fName": payload.get("name", ""), "fPhone": payload.get("phone", ""),
                "fEmail": payload.get("email", ""), "fCountry": payload.get("country", "美国"),
                "fState": payload.get("state", ""), "fCity": payload.get("city", ""),
                "fZip": payload.get("zip", ""), "fAddr": payload.get("address", ""),
            })
        except ValueError:
            pass
    return jsonify({
        "ok": True,
        "order": order,
        "orderNo": order["order_no"],
        "total": order["total"],
        "payStatus": order.get("pay_status", "paid"),
        "cashierUrl": order.get("cashierUrl") or None,
        "cart": cart_summary(conn),
    }), 201


@bp.post("/orders/<order_no>/cancel")
def order_cancel(order_no: str):
    """取消未支付订单：原子条件更新（unpaid → 已取消），仅首次成功时回补预扣库存。"""
    conn = get_db()
    uid = _uid()
    order = conn.execute("SELECT * FROM orders WHERE order_no = ?", (order_no,)).fetchone()
    if not order:
        return _error("订单不存在", 404)
    if order.get("user_id") is not None:
        if not uid or int(order["user_id"]) != int(uid):
            return _error("无权操作该订单", 403)
    else:
        token = session.get("cart_token") or ""
        if not token or order.get("session_key") != token:
            return _error("无权操作该订单", 403)
    pay_status = order.get("pay_status") or "paid"
    if pay_status != "unpaid":
        return _error("已支付订单不能直接取消，请前往「我的账户」申请售后退换", 400)
    if (order.get("status") or "") == "已取消":
        return jsonify({
            "ok": True, "status": "已取消", "alreadyCancelled": True,
            "message": "订单已取消，库存已释放",
        })
    now_text = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
    try:
        logs = json.loads(order.get("status_logs_json") or "[]")
        if not isinstance(logs, list):
            logs = []
    except (TypeError, ValueError):
        logs = []
    logs.append({"status": "已取消", "time": now_text, "note": "买家取消未支付订单，已释放预扣库存"})
    with conn:
        cur = conn.execute(
            """UPDATE orders SET status = '已取消', status_logs_json = ?
               WHERE order_no = ? AND pay_status = 'unpaid' AND status <> '已取消'""",
            (json.dumps(logs, ensure_ascii=False), order_no),
        )
        if cur.rowcount == 1:
            items = conn.execute(
                "SELECT product_id, variant, qty FROM order_items WHERE order_id = ?", (order["id"],)
            ).fetchall()
            for it in items:
                conn.execute(
                    "UPDATE products SET stock = stock + ? WHERE id = ?",
                    (int(it["qty"]), it["product_id"]),
                )
                if it["product_id"] == 1 and (it.get("variant") or ""):
                    conn.execute(
                        "UPDATE product_variants SET stock = stock + ? WHERE product_id = 1 AND label = ?",
                        (int(it["qty"]), it["variant"]),
                    )
    if cur.rowcount == 1:
        return jsonify({"ok": True, "status": "已取消", "alreadyCancelled": False, "message": "订单已取消，库存已释放"})
    return jsonify({"ok": True, "status": "已取消", "alreadyCancelled": True, "message": "订单已取消，库存已释放"})


@bp.get("/orders")
def orders_list():
    conn = get_db()
    user = _current_user(conn)
    if not user:
        return _error("请先登录", 401)
    return jsonify({"ok": True, "orders": list_orders(conn, user["id"])})


@bp.get("/returns")
def returns_list():
    conn = get_db()
    user = _current_user(conn)
    if not user:
        return _error("请先登录", 401)
    return jsonify({"ok": True, "returns": list_returns(conn, user["id"])})


@bp.post("/returns")
def returns_create():
    conn = get_db()
    user = _current_user(conn)
    if not user:
        return _error("请先登录", 401)
    try:
        item = create_return(conn, user["id"], _payload())
    except ValueError as exc:
        return _error(str(exc))
    return jsonify({"ok": True, "return": item}), 201


@bp.get("/profile")
def profile_get():
    conn = get_db()
    user = _current_user(conn)
    if not user:
        return _error("请先登录", 401)
    return jsonify({
        "ok": True,
        "address": get_address(conn, user["id"]),
        "prefs": get_prefs(conn, user["id"]),
    })


@bp.put("/profile")
def profile_save():
    conn = get_db()
    user = _current_user(conn)
    if not user:
        return _error("请先登录", 401)
    data = _payload()
    try:
        address = save_address(conn, user["id"], data)
    except ValueError as exc:
        return _error(str(exc))
    pay_pref = data.get("pay_pref")
    prefs = get_prefs(conn, user["id"])
    if pay_pref in ("wechat", "alipay", "paypal", "stripe", "apple"):
        prefs = save_prefs(conn, user["id"], {"pay_pref": pay_pref})
    return jsonify({"ok": True, "address": address, "prefs": prefs})


# ---------------------------------------------------------------------------
# Newsletter / preferences / tracking
# ---------------------------------------------------------------------------

@bp.get("/newsletter")
def newsletter_get():
    conn = get_db()
    user = _current_user(conn)
    email = user["email"] if user else request.args.get("email", "")
    return jsonify({"ok": True, "subscription": get_subscription(conn, email)})


@bp.post("/newsletter")
def newsletter_subscribe():
    conn = get_db()
    user = _current_user(conn)
    data = _payload()
    email = str(data.get("email") or (user["email"] if user else "")).strip()
    try:
        sub = subscribe(conn, email, user["id"] if user else None)
    except ValueError as exc:
        return _error(str(exc))
    return jsonify({"ok": True, "subscription": sub}), 201


@bp.delete("/newsletter")
def newsletter_unsubscribe():
    conn = get_db()
    user = _current_user(conn)
    data = _payload()
    email = str(data.get("email") or (user["email"] if user else "")).strip()
    if not email:
        return _error("缺少邮箱")
    unsubscribe(conn, email)
    return jsonify({"ok": True})


@bp.get("/preferences")
def preferences_get():
    conn = get_db()
    return jsonify({"ok": True, "prefs": get_prefs(conn, _uid())})


@bp.put("/preferences")
@bp.post("/preferences")
def preferences_save():
    conn = get_db()
    data = _payload()
    updates = {}
    if "privacy_mode" in data:
        updates["privacy_mode"] = bool(data["privacy_mode"])
    if data.get("cookie_choice") in ("all", "essential", ""):
        updates["cookie_choice"] = data["cookie_choice"]
    if data.get("pay_pref") in ("wechat", "alipay", "paypal", "stripe", "apple"):
        updates["pay_pref"] = data["pay_pref"]
    if data.get("lang") in ("zh", "en"):
        updates["lang"] = data["lang"]
    prefs = save_prefs(conn, _uid(), updates)
    return jsonify({"ok": True, "prefs": prefs})


@bp.post("/track")
def track_event():
    data = _payload()
    event = str(data.get("event", "")).strip()[:80]
    if not event:
        return jsonify({"ok": False}), 400
    params = data.get("params") or {k: v for k, v in data.items() if k != "event"}
    if isinstance(params, dict):
        vid = params.get("vid") or params.get("visitor_id") or params.get("visitorId")
        if vid:
            session["visitor_id"] = str(vid)[:80]
    try:
        payload = json.dumps(params, ensure_ascii=False)[:4000]
    except Exception:
        payload = "{}"
    conn = get_db()
    conn.execute("INSERT INTO events(event, payload) VALUES (?, ?)", (event, payload))
    conn.commit()
    return jsonify({"ok": True})