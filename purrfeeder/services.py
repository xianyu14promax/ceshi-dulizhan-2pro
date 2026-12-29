from __future__ import annotations

import json
import re
import time
import uuid
from datetime import date
from urllib.parse import quote

from flask import session

# 支付方式：wechat / alipay 走「下单预扣库存 → 收银台模拟扫码 → 支付回调核销」状态机；
# paypal / stripe / apple 保留第一步的旧流程（下单即视为已支付，用于回归兼容）。
PAY_NAMES = {
    "wechat": "微信支付",
    "alipay": "支付宝支付",
    "paypal": "PayPal",
    "stripe": "Stripe",
    "apple": "Apple Pay",
}
SIMULATED_PAY_CHANNELS = ("wechat", "alipay")
PAY_CHANNEL_NAMES = {"wechat": "微信支付", "alipay": "支付宝支付", "paypal": "PayPal", "": ""}
STEP_NAMES = ["已下单", "已发货", "运输中", "已签收"]
RETURN_TYPES = ("退货", "换货", "保修")


def money(value) -> float:
    return round(float(value or 0), 2)


def img_url(path: str) -> str:
    if not path:
        return "/static/images/product_1.png"
    if path.startswith("http://") or path.startswith("https://"):
        return path
    if path.startswith("/"):
        return path
    return "/static/" + quote(path, safe="/")


def serialize_product(row, lang: str = "zh") -> dict:
    p = dict(row)
    p["display_name"] = p["name_en"] if lang == "en" and p.get("name_en") else p["name"]
    p["img_url"] = img_url(p["img"])
    p["price_display"] = f"${p['price']:.2f}"
    p["origin_display"] = f"${p['origin_price']:.2f}" if p.get("origin_price") else ""
    p["url"] = f"/products/{p['id']}"
    return p


def list_products(
    conn,
    *,
    category: str = "main",
    pet: str = "全部",
    multi: str = "全部",
    cap: str = "全部",
    sort: str = "sales",
    order: str = "desc",
    q: str = "",
    page: int = 1,
    per_page: int = 5,
    lang: str = "zh",
) -> dict:
    where = ["on_shelf = 1"]
    params: list = []
    q = (q or "").strip()
    if q:
        where.append("(name ILIKE ? OR name_en ILIKE ? OR description ILIKE ?)")
        like = f"%{q}%"
        params.extend([like, like, like])
    else:
        where.append("category = ?")
        params.append(category)

    if pet and pet != "全部":
        where.append("(pet = ? OR pet = '通用')")
        params.append(pet)
    if multi and multi != "全部":
        where.append("(multi = ? OR multi = '通用')")
        params.append(multi)
    if cap and cap != "全部":
        where.append("cap = ?")
        params.append(cap)

    sort_col = {"sales": "sales", "price": "price", "new": "newest"}.get(sort, "sales")
    direction = "ASC" if str(order).lower() == "asc" else "DESC"
    where_sql = " AND ".join(where) if where else "1=1"

    total = conn.execute(
        f"SELECT COUNT(*) AS n FROM products WHERE {where_sql}", params
    ).fetchone()["n"]
    try:
        page = int(page)
    except (TypeError, ValueError):
        page = 1
    pages = max(1, (total + per_page - 1) // per_page)
    page = max(1, min(page, pages))
    offset = (page - 1) * per_page

    rows = conn.execute(
        f"""SELECT * FROM products WHERE {where_sql}
            ORDER BY {sort_col} {direction}, id ASC
            LIMIT ? OFFSET ?""",
        [*params, per_page, offset],
    ).fetchall()
    return {
        "items": [serialize_product(r, lang) for r in rows],
        "total": total,
        "page": page,
        "pages": pages,
        "per_page": per_page,
    }


def get_product(conn, product_id: int, lang: str = "zh") -> dict | None:
    row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if not row:
        return None
    p = serialize_product(row, lang)
    p["images"] = [
        dict(r) for r in conn.execute(
            "SELECT * FROM product_images WHERE product_id = ? ORDER BY sort_order, id",
            (product_id,),
        ).fetchall()
    ]
    for im in p["images"]:
        im["img_url"] = img_url(im["url"])
    p["variants"] = [
        dict(r) for r in conn.execute(
            "SELECT * FROM product_variants WHERE product_id = ? ORDER BY is_default DESC, id",
            (product_id,),
        ).fetchall()
    ]
    p["reviews"] = [
        dict(r) for r in conn.execute(
            "SELECT * FROM reviews WHERE product_id = ? AND status = 'visible' ORDER BY is_featured DESC, id DESC",
            (product_id,),
        ).fetchall()
    ]
    p["related"] = [
        serialize_product(r, lang) for r in conn.execute(
            """SELECT * FROM products
               WHERE category = ? AND id != ? AND on_shelf = 1
               ORDER BY sales DESC LIMIT 4""",
            (p["category"], product_id),
        ).fetchall()
    ]
    return p


def featured_products(conn, lang: str = "zh") -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM products WHERE is_featured = 1 AND on_shelf = 1 ORDER BY hot_sort ASC, id = 1 DESC, sales DESC"
    ).fetchall()
    return [serialize_product(r, lang) for r in rows]


def category_rows(conn) -> list[dict]:
    return [
        dict(r) for r in conn.execute(
            "SELECT * FROM categories ORDER BY sort_order ASC, slug ASC"
        ).fetchall()
    ]


def safe_link(url: str) -> str:
    """只允许站内路径（/ 开头且不是 //）或 http(s) 链接，防止 javascript: 等 XSS。"""
    url = (url or "").strip()
    if url.startswith("/") and not url.startswith("//"):
        return url
    if url.startswith("http://") or url.startswith("https://"):
        return url
    return "/products"


def active_banners(conn) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM banners WHERE enabled = 1 ORDER BY sort_order ASC, id ASC"
    ).fetchall()
    out = []
    for r in rows:
        b = dict(r)
        b["img_url"] = img_url(b["image"])
        b["link_url"] = safe_link(b["link_url"])
        title = (b.get("title") or "").replace("\r\n", "\n")
        subtitle = (b.get("subtitle") or "").replace("\r\n", "\n")
        b["title_lines"] = [line for line in title.split("\n")] if title else []
        b["subtitle_lines"] = [line for line in subtitle.split("\n")] if subtitle else []
        out.append(b)
    if not out:
        # 全部停用/删光时首页回退默认静态首屏（home-hero.jpg），不报错
        out.append({
            "id": 0,
            "title": "多宠家庭，\n终于知道每只吃了多少",
            "subtitle": "AI 识别每只宠物，\n远程记录进食量",
            "image": "images/home-hero.jpg",
            "img_url": img_url("images/home-hero.jpg"),
            "link_url": "/products",
            "sort_order": 0,
            "enabled": 1,
            "title_lines": ["多宠家庭，", "终于知道每只吃了多少"],
            "subtitle_lines": ["AI 识别每只宠物，", "远程记录进食量"],
            "is_fallback": True,
        })
    return out


def hot_reviews(conn, limit: int = 6) -> list[dict]:
    rows = conn.execute(
        """SELECT r.*, p.name AS product_name, p.img AS product_img
           FROM reviews r JOIN products p ON p.id = r.product_id
           WHERE r.is_featured = 1 AND r.status = 'visible' AND p.on_shelf = 1
           ORDER BY r.id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["img_url"] = img_url(d.get("product_img") or "")
        d["product_url"] = f"/products/{d['product_id']}"
        out.append(d)
    return out


# ---------------------------------------------------------------------------
# Cart
# ---------------------------------------------------------------------------

def _empty_cart() -> dict:
    return {
        "items": [], "count": 0, "item_count": 0,
        "subtotal": 0.0, "discount": 0.0, "total": 0.0,
        "coupon": None, "coupon_code": "",
    }


def get_cart(conn, create: bool = True):
    uid = session.get("user_id")
    if uid:
        cart = conn.execute("SELECT * FROM carts WHERE user_id = ?", (uid,)).fetchone()
        if cart is None and create:
            cart = conn.execute("INSERT INTO carts(user_id) VALUES (?) RETURNING *", (uid,)).fetchone()
            conn.commit()
        return cart
    token = session.get("cart_token")
    if not token:
        if not create:
            return None
        token = uuid.uuid4().hex
        session["cart_token"] = token
    cart = conn.execute("SELECT * FROM carts WHERE session_key = ?", (token,)).fetchone()
    if cart is None and create:
        cart = conn.execute("INSERT INTO carts(session_key) VALUES (?) RETURNING *", (token,)).fetchone()
        conn.commit()
    return cart


def _coupon_row(conn, code: str):
    """Return a usable coupon row (active + not expired), else None."""
    if not code:
        return None
    row = conn.execute("SELECT * FROM coupons WHERE code = ? AND active = 1", (code,)).fetchone()
    if not row:
        return None
    expires = (row.get("expires_at") or "").strip()
    if expires and expires < date.today().isoformat():
        return None
    return row


def _coupon_any(conn, code: str):
    if not code:
        return None
    return conn.execute("SELECT * FROM coupons WHERE code = ?", (code,)).fetchone()


def _discount_for(coupon, subtotal: float) -> float:
    if not coupon or subtotal <= 0:
        return 0.0
    if coupon["max_uses"] and coupon["used_count"] >= coupon["max_uses"]:
        return 0.0
    if subtotal < coupon["min_subtotal"]:
        return 0.0
    if coupon["type"] == "percent":
        return min(subtotal, round(subtotal * coupon["value"] / 100.0, 2))
    return min(subtotal, round(float(coupon["value"]), 2))


def cart_summary(conn) -> dict:
    cart = get_cart(conn, create=False)
    if cart is None:
        return _empty_cart()
    rows = conn.execute(
        """SELECT ci.id, ci.product_id, ci.variant, ci.qty,
                  p.name, p.name_en, p.img, p.price, p.category,
                  COALESCE(pv.stock, p.stock) AS stock
           FROM cart_items ci
           JOIN products p ON p.id = ci.product_id
           LEFT JOIN product_variants pv
                  ON pv.product_id = ci.product_id AND pv.label = ci.variant
           WHERE ci.cart_id = ? ORDER BY ci.id""",
        (cart["id"],),
    ).fetchall()
    items = []
    subtotal = 0.0
    count = 0
    for r in rows:
        line_total = money(r["price"] * r["qty"])
        subtotal += line_total
        count += r["qty"]
        items.append({
            "id": r["id"],
            "product_id": r["product_id"],
            "name": r["name"],
            "name_en": r["name_en"],
            "variant": r["variant"],
            "qty": r["qty"],
            "price": money(r["price"]),
            "line_total": line_total,
            "img": r["img"],
            "img_url": img_url(r["img"]),
            "stock": r["stock"],
        })
    subtotal = money(subtotal)
    coupon = _coupon_row(conn, cart["coupon_code"])
    discount = _discount_for(coupon, subtotal)
    return {
        "items": items,
        "count": count,
        "item_count": len(items),
        "subtotal": subtotal,
        "discount": money(discount),
        "total": money(subtotal - discount),
        "coupon": {"code": coupon["code"], "label": coupon["label"]} if coupon and discount > 0 else None,
        "coupon_code": cart["coupon_code"] if coupon else "",
    }


def add_cart_item(conn, product_id: int, variant: str = "", qty=1) -> dict:
    product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if not product:
        raise ValueError("商品不存在")
    if product.get("on_shelf", 1) in (0, False):
        raise ValueError("该商品已下架，无法购买")
    if product["stock"] <= 0:
        raise ValueError("该商品已售罄，请补货后再购买（演示库存）")

    variant = (variant or "").strip()
    available_stock = int(product["stock"])
    if product_id == 1:
        allowed = {
            r["label"]: r["stock"] for r in conn.execute(
                "SELECT label, stock FROM product_variants WHERE product_id = 1"
            ).fetchall()
        }
        if variant not in allowed:
            variant = "深青绿 · 3L"
        available_stock = int(allowed.get(variant, product["stock"]))
    else:
        if not (product["is_addon"] and variant in ("配件加购", "加价购")):
            variant = ""
    if available_stock <= 0:
        raise ValueError("该规格暂时缺货")

    try:
        qty = int(qty)
    except (TypeError, ValueError):
        qty = 1
    qty = max(1, min(99, qty))
    cart = get_cart(conn, create=True)
    item = conn.execute(
        """SELECT * FROM cart_items
           WHERE cart_id = ? AND product_id = ? AND variant = ?""",
        (cart["id"], product_id, variant),
    ).fetchone()
    max_qty = min(99, max(1, available_stock))
    if item:
        new_qty = min(max_qty, item["qty"] + qty)
        conn.execute("UPDATE cart_items SET qty = ? WHERE id = ?", (new_qty, item["id"]))
    else:
        conn.execute(
            "INSERT INTO cart_items(cart_id, product_id, variant, qty) VALUES (?, ?, ?, ?)",
            (cart["id"], product_id, variant, min(qty, max_qty)),
        )
    conn.execute(
        "UPDATE carts SET updated_at = to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS') WHERE id = ?",
        (cart["id"],),
    )
    conn.commit()
    return cart_summary(conn)


def update_cart_item(conn, item_id: int, qty) -> dict:
    cart = get_cart(conn, create=False)
    if cart is None:
        raise ValueError("购物车为空")
    item = conn.execute(
        """SELECT ci.*, COALESCE(pv.stock, p.stock) AS stock
           FROM cart_items ci
           JOIN products p ON p.id = ci.product_id
           LEFT JOIN product_variants pv
                  ON pv.product_id = ci.product_id AND pv.label = ci.variant
           WHERE ci.id = ? AND ci.cart_id = ?""",
        (item_id, cart["id"]),
    ).fetchone()
    if not item:
        raise ValueError("购物车商品不存在")
    try:
        qty = int(qty)
    except (TypeError, ValueError):
        qty = 1
    qty = max(1, min(99, qty))
    if item["stock"] > 0:
        qty = min(qty, int(item["stock"]))
    conn.execute("UPDATE cart_items SET qty = ? WHERE id = ?", (qty, item_id))
    conn.commit()
    return cart_summary(conn)


def remove_cart_item(conn, item_id: int) -> dict:
    cart = get_cart(conn, create=False)
    if cart is not None:
        conn.execute("DELETE FROM cart_items WHERE id = ? AND cart_id = ?", (item_id, cart["id"]))
        conn.commit()
    return cart_summary(conn)


def apply_coupon(conn, code: str) -> tuple[dict, str]:
    cart = get_cart(conn, create=True)
    code = (code or "").strip().upper()
    if not code:
        conn.execute("UPDATE carts SET coupon_code = '' WHERE id = ?", (cart["id"],))
        conn.commit()
        return cart_summary(conn), "优惠码已清除"
    any_row = _coupon_any(conn, code)
    if not any_row:
        raise ValueError("优惠码无效，请检查后重试")
    if not any_row["active"]:
        raise ValueError(f"优惠码「{code}」已停用")
    expires = (any_row.get("expires_at") or "").strip()
    if expires and expires < date.today().isoformat():
        raise ValueError(f"优惠码「{code}」已过期")
    coupon = any_row
    if coupon["max_uses"] and coupon["used_count"] >= coupon["max_uses"]:
        raise ValueError("优惠码使用次数已达上限")
    subtotal = cart_summary(conn)["subtotal"]
    if subtotal < coupon["min_subtotal"]:
        gap = round(coupon["min_subtotal"] - subtotal, 2)
        raise ValueError(f"小计未满 ${coupon['min_subtotal']:.2f}，还差 ${gap:.2f} 才能使用「{code}」")
    conn.execute("UPDATE carts SET coupon_code = ? WHERE id = ?", (code, cart["id"]))
    conn.commit()
    summary = cart_summary(conn)
    if not summary["coupon"]:
        raise ValueError("优惠码当前不可用")
    return summary, f"已应用 {coupon['label']}"


def merge_carts_on_login(conn, user_id: int) -> None:
    token = session.get("cart_token")
    if not token:
        return
    guest = conn.execute("SELECT * FROM carts WHERE session_key = ?", (token,)).fetchone()
    if not guest:
        session.pop("cart_token", None)
        return
    user_cart = conn.execute("SELECT * FROM carts WHERE user_id = ?", (user_id,)).fetchone()
    if user_cart is None:
        conn.execute(
            "UPDATE carts SET user_id = ?, session_key = NULL WHERE id = ?",
            (user_id, guest["id"]),
        )
    else:
        for item in conn.execute("SELECT * FROM cart_items WHERE cart_id = ?", (guest["id"],)).fetchall():
            existing = conn.execute(
                "SELECT * FROM cart_items WHERE cart_id = ? AND product_id = ? AND variant = ?",
                (user_cart["id"], item["product_id"], item["variant"]),
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE cart_items SET qty = ? WHERE id = ?",
                    (min(99, existing["qty"] + item["qty"]), existing["id"]),
                )
            else:
                conn.execute(
                    "INSERT INTO cart_items(cart_id, product_id, variant, qty) VALUES (?, ?, ?, ?)",
                    (user_cart["id"], item["product_id"], item["variant"], item["qty"]),
                )
        conn.execute("DELETE FROM carts WHERE id = ?", (guest["id"],))
    conn.commit()
    session.pop("cart_token", None)


# ---------------------------------------------------------------------------
# Orders / returns / profile
# ---------------------------------------------------------------------------

def claim_guest_orders(conn, user) -> None:
    conn.execute(
        "UPDATE orders SET user_id = ? WHERE user_id IS NULL AND lower(email) = lower(?)",
        (user["id"], user["email"]),
    )
    conn.commit()


def _order_no(conn) -> str:
    prefix = "PF" + date.today().strftime("%Y%m%d") + "-"
    n = conn.execute(
        "SELECT COUNT(*) AS n FROM orders WHERE order_no LIKE ?", (prefix + "%",)
    ).fetchone()["n"] + 1
    while True:
        candidate = f"{prefix}{n % 1000:03d}" if n < 1000 else f"{prefix}{n}"
        exists = conn.execute("SELECT 1 FROM orders WHERE order_no = ?", (candidate,)).fetchone()
        if not exists:
            return candidate
        n += 1


def order_public(conn, row) -> dict:
    o = dict(row)
    o["items"] = [
        dict(r) for r in conn.execute(
            "SELECT * FROM order_items WHERE order_id = ? ORDER BY id", (o["id"],)
        ).fetchall()
    ]
    for it in o["items"]:
        it["img_url"] = img_url(it["img"])
        it["line_total"] = money(it["price"] * it["qty"])
    o["status_index"] = max(0, min(3, int(o.get("status_index") or 0)))
    base_status = STEP_NAMES[o["status_index"]]
    o["fulfillment_status"] = base_status
    o["fulfillmentStatus"] = base_status
    raw_status = (o.get("status") or "").strip()
    pay_status = (o.get("pay_status") or "paid").strip()
    o["pay_status"] = pay_status
    o["payStatus"] = pay_status
    o["pay_channel"] = o.get("pay_channel") or ""
    o["pay_channel_name"] = PAY_CHANNEL_NAMES.get(o["pay_channel"], o["pay_channel"])
    o["prepay_id"] = o.get("prepay_id") or ""
    o["paid_at"] = o.get("paid_at") or ""
    o["refunded"] = raw_status == "已退款" or pay_status == "refunded"
    o["cancelled"] = (pay_status == "unpaid" and raw_status == "已取消")
    o["unpaid"] = (pay_status == "unpaid" and not o["cancelled"])
    if o["refunded"]:
        o["status"] = "已退款"
    elif o["cancelled"]:
        o["status"] = "已取消"
    elif o["unpaid"]:
        o["status"] = "待付款"
    else:
        o["status"] = base_status
    o["cashierUrl"] = f"/cashier?order_no={o['order_no']}" if o["unpaid"] else ""
    if not o.get("tracking_no") and o["status_index"] >= 1:
        digits = re.sub(r"\D", "", o["order_no"])
        o["tracking_no"] = "PFTRK" + digits
    try:
        logs = json.loads(o.get("status_logs_json") or "[]")
    except (TypeError, ValueError):
        logs = []
    if not isinstance(logs, list) or not logs:
        logs = [{"status": "已下单", "time": o.get("created_at") or ""}]
    o["status_logs"] = logs
    ret = conn.execute(
        """SELECT return_no, status, review_note, reviewed_at, refunded_at, type, reason, created_at
           FROM returns WHERE order_id = ? ORDER BY id DESC LIMIT 1""",
        (o["id"],),
    ).fetchone()
    if ret:
        o["after_sale_status"] = ret["status"]
        o["after_sale_return_no"] = ret["return_no"]
        o["after_sale_note"] = ret.get("review_note") or ""
        o["after_sale_type"] = ret["type"]
    else:
        o["after_sale_status"] = ""
        o["after_sale_return_no"] = ""
        o["after_sale_note"] = ""
        o["after_sale_type"] = ""
    return o


def _order_visitor_id(payload: dict, user_id: int | None, session_key: str, order_no: str) -> str:
    """解析订单所属访客标识：优先前端 vid，其次会话记录的 vid，最后按账号/会话派生稳定标识。"""
    for key in ("vid", "visitor_id", "visitorId"):
        value = str(payload.get(key) or "").strip()
        if value:
            return value[:80]
    sess_vid = str(session.get("visitor_id") or "").strip()
    if sess_vid:
        return sess_vid[:80]
    if user_id:
        return f"user:{int(user_id)}"[:80]
    if session_key:
        return f"guest:{session_key}"[:80]
    return f"order:{order_no}"[:80]


def create_order(conn, payload: dict, user_id: int | None) -> dict:
    fields = ["name", "phone", "email", "country", "state", "city", "zip", "address"]
    data = {k: str(payload.get(k, "")).strip() for k in fields}
    for k in fields:
        if not data[k]:
            raise ValueError("请填写完整的收货信息")
    if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", data["email"]):
        raise ValueError("邮箱格式不正确")
    if not re.match(r"^[+\d][\d\s-]{6,}$", data["phone"]):
        raise ValueError("电话格式不正确")
    if data["country"] not in ("美国", "加拿大"):
        raise ValueError("目前仅支持美国与加拿大地址")
    payment = str(payload.get("payment_method", "paypal"))
    if payment not in PAY_NAMES:
        raise ValueError("请选择有效的支付方式")

    summary = cart_summary(conn)
    if not summary["items"]:
        raise ValueError("购物车是空的，先去挑选商品吧")
    for it in summary["items"]:
        if it["qty"] > it["stock"]:
            raise ValueError(f"「{it['name']}」库存不足，当前仅剩 {it['stock']} 件")

    cart = get_cart(conn, create=True)
    coupon_code = cart["coupon_code"] or ""
    order_no = _order_no(conn)
    session_key = session.get("cart_token", "") or str(cart.get("session_key") or "")
    visitor_id = _order_visitor_id(payload, user_id, session_key, order_no)
    tracking_no = ""
    # wechat / alipay：模拟支付状态机（下单待付款 + 预扣库存，销量与优惠码核销留到支付回调）
    simulated = payment in SIMULATED_PAY_CHANNELS
    now_text = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
    order_status = "待付款" if simulated else "已下单"
    pay_status = "unpaid" if simulated else "paid"
    paid_at = "" if simulated else now_text
    first_log = {"status": order_status, "time": now_text}
    if simulated:
        first_log["note"] = "已提交订单，待支付"
    try:
        with conn:
            cur = conn.execute(
                """INSERT INTO orders
                   (order_no, user_id, session_key, visitor_id, email, name, phone, country, state, city, zip,
                    address, payment_method, payment_name, subtotal, discount, shipping, total,
                    coupon_code, status, status_index, tracking_no, status_logs_json,
                    pay_status, pay_channel, paid_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '', ?, ?, ?, ?)
                   RETURNING id, created_at""",
                (
                    order_no, user_id, session_key, visitor_id,
                    data["email"], data["name"], data["phone"], data["country"], data["state"],
                    data["city"], data["zip"], data["address"], payment, PAY_NAMES[payment],
                    summary["subtotal"], summary["discount"], 0.0, summary["total"],
                    summary["coupon_code"] or "", order_status,
                    json.dumps([first_log], ensure_ascii=False),
                    pay_status, payment, paid_at,
                ),
            )
            created = cur.fetchone()
            order_id = created["id"]
            for it in summary["items"]:
                prod = conn.execute(
                    "SELECT name, on_shelf FROM products WHERE id = ?", (it["product_id"],)
                ).fetchone()
                if not prod or prod["on_shelf"] in (0, False):
                    raise ValueError(f"「{it['name']}」已下架，无法购买，请从购物车移除后再结算")
                cur_stock = conn.execute(
                    "UPDATE products SET stock = stock - ? WHERE id = ? AND on_shelf = 1 AND stock >= ?",
                    (it["qty"], it["product_id"], it["qty"]),
                )
                if cur_stock.rowcount != 1:
                    raise ValueError(f"「{it['name']}」库存不足，请调整数量后重试")
                if it["product_id"] == 1:
                    cur_var = conn.execute(
                        """UPDATE product_variants SET stock = stock - ?
                           WHERE product_id = 1 AND label = ? AND stock >= ?""",
                        (it["qty"], it["variant"], it["qty"]),
                    )
                    if cur_var.rowcount != 1:
                        raise ValueError(f"「{it['name']}」（{it['variant']}）库存不足，请调整数量后重试")
                conn.execute(
                    """INSERT INTO order_items(order_id, product_id, name, variant, price, qty, img)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (order_id, it["product_id"], it["name"], it["variant"], it["price"], it["qty"], it["img"]),
                )
            # 旧支付方式（paypal/stripe/apple）在下单时核销优惠码；
            # wechat/alipay 的优惠码 used_count 只在首次支付成功回调时核销（见 purrfeeder/pay.py）
            if summary["coupon"] and not simulated:
                cur_coupon = conn.execute(
                    """UPDATE coupons SET used_count = used_count + 1
                       WHERE code = ? AND active = 1 AND (max_uses = 0 OR used_count < max_uses)""",
                    (summary["coupon"]["code"],),
                )
                if cur_coupon.rowcount != 1:
                    raise ValueError("优惠码已失效或被领完，请刷新购物车后重试")
            conn.execute("DELETE FROM cart_items WHERE cart_id = ?", (cart["id"],))
            conn.execute("UPDATE carts SET coupon_code = '' WHERE id = ?", (cart["id"],))
            if not simulated:
                # 旧流程（PayPal/Stripe/Apple Pay）下单即视为已支付：同事务写入一条真实 purchase 事件，
                # 供看板按独立访客统计支付转化率。
                purchase_payload = {
                    "vid": visitor_id,
                    "order_no": order_no,
                    "value": money(summary["total"]),
                    "payment_type": payment,
                    "payment_name": PAY_NAMES[payment],
                    "source": "order_create",
                }
                conn.execute(
                    "INSERT INTO events(event, payload) VALUES (?, ?)",
                    ("purchase", json.dumps(purchase_payload, ensure_ascii=False)),
                )
    except Exception:
        raise

    row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    order = order_public(conn, row)
    order["tracking_no"] = tracking_no
    order["orderNo"] = order_no
    order["cashierUrl"] = f"/cashier?order_no={order_no}" if simulated else ""
    return order


def list_orders(conn, user_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM orders WHERE user_id = ? ORDER BY id DESC", (user_id,)
    ).fetchall()
    return [order_public(conn, r) for r in rows]


def create_return(conn, user_id: int, payload: dict) -> dict:
    order_no = str(payload.get("order_no", "")).strip()
    rtype = str(payload.get("type", "")).strip()
    reason = str(payload.get("reason", "")).strip()
    if rtype not in RETURN_TYPES:
        raise ValueError("申请类型无效")
    if len(reason) < 4:
        raise ValueError("请填写不少于 4 个字的申请原因")
    order = conn.execute(
        "SELECT * FROM orders WHERE order_no = ? AND user_id = ?", (order_no, user_id)
    ).fetchone()
    if not order:
        raise ValueError("订单不存在或不属于当前账户")
    exists = conn.execute(
        """SELECT return_no FROM returns
           WHERE order_id = ? AND status IN ('待审核', '已通过', '已退款')
           ORDER BY id DESC LIMIT 1""",
        (order["id"],),
    ).fetchone()
    if exists:
        raise ValueError("该订单已提交过售后申请，请在下方查看进度")
    return_no = "RT" + date.today().strftime("%Y%m%d") + "-" + uuid.uuid4().hex[:4].upper()
    conn.execute(
        "INSERT INTO returns(return_no, user_id, order_id, type, reason) VALUES (?, ?, ?, ?, ?)",
        (return_no, user_id, order["id"], rtype, reason),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM returns WHERE return_no = ?", (return_no,)).fetchone()
    return serialize_return(conn, row)


def serialize_return(conn, row) -> dict:
    r = dict(row)
    order = conn.execute("SELECT order_no FROM orders WHERE id = ?", (r["order_id"],)).fetchone()
    r["order_no"] = order["order_no"] if order else ""
    r["date"] = r.get("created_at", "")
    return r


def list_returns(conn, user_id: int) -> list[dict]:
    rows = conn.execute(
        """SELECT r.*, o.order_no FROM returns r JOIN orders o ON o.id = r.order_id
           WHERE r.user_id = ? ORDER BY r.id DESC""",
        (user_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def get_address(conn, user_id: int) -> dict:
    row = conn.execute("SELECT * FROM addresses WHERE user_id = ?", (user_id,)).fetchone()
    if row:
        d = dict(row)
        return {
            "fName": d["name"], "fPhone": d["phone"], "fEmail": d["email"],
            "fCountry": d["country"], "fState": d["state"], "fCity": d["city"],
            "fZip": d["zip"], "fAddr": d["address"],
        }
    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return {
        "fName": user["name"] if user else "", "fPhone": "", "fEmail": user["email"] if user else "",
        "fCountry": "美国", "fState": "", "fCity": "", "fZip": "", "fAddr": "",
    }


def save_address(conn, user_id: int, payload: dict) -> dict:
    mapping = {
        "fName": "name", "fPhone": "phone", "fEmail": "email", "fCountry": "country",
        "fState": "state", "fCity": "city", "fZip": "zip", "fAddr": "address",
    }
    values = {k: str(payload.get(k, "")).strip() for k in mapping}
    for k in ("fName", "fPhone", "fEmail", "fState", "fCity", "fZip", "fAddr"):
        if not values[k]:
            raise ValueError("请填写完整的地址信息")
    if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", values["fEmail"]):
        raise ValueError("邮箱格式不正确")
    if not re.match(r"^[+\d][\d\s-]{6,}$", values["fPhone"]):
        raise ValueError("电话格式不正确")
    if values["fCountry"] not in ("美国", "加拿大"):
        values["fCountry"] = "美国"
    conn.execute(
        """INSERT INTO addresses(user_id, name, phone, email, country, state, city, zip, address, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS'))
           ON CONFLICT(user_id) DO UPDATE SET
             name=excluded.name, phone=excluded.phone, email=excluded.email,
             country=excluded.country, state=excluded.state, city=excluded.city,
             zip=excluded.zip, address=excluded.address,
             updated_at=to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS')""",
        (
            user_id, values["fName"], values["fPhone"], values["fEmail"], values["fCountry"],
            values["fState"], values["fCity"], values["fZip"], values["fAddr"],
        ),
    )
    conn.commit()
    return get_address(conn, user_id)


def get_prefs(conn, user_id: int | None) -> dict:
    if user_id:
        row = conn.execute("SELECT * FROM user_prefs WHERE user_id = ?", (user_id,)).fetchone()
        if row:
            return {
                "privacy_mode": bool(row["privacy_mode"]),
                "pay_pref": row["pay_pref"],
                "cookie_choice": row["cookie_choice"],
                "lang": row["lang"],
            }
    return {
        "privacy_mode": bool(session.get("privacy_mode", True)),
        "pay_pref": session.get("pay_pref", "paypal"),
        "cookie_choice": session.get("cookie_choice", ""),
        "lang": session.get("lang", "zh"),
    }


def save_prefs(conn, user_id: int | None, updates: dict) -> dict:
    prefs = get_prefs(conn, user_id)
    for key in ("privacy_mode", "pay_pref", "cookie_choice", "lang"):
        if key in updates:
            prefs[key] = updates[key]
    if user_id:
        conn.execute(
            """INSERT INTO user_prefs(user_id, privacy_mode, pay_pref, cookie_choice, lang, updated_at)
               VALUES (?, ?, ?, ?, ?, to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS'))
               ON CONFLICT(user_id) DO UPDATE SET
                 privacy_mode=excluded.privacy_mode, pay_pref=excluded.pay_pref,
                 cookie_choice=excluded.cookie_choice, lang=excluded.lang,
                 updated_at=to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS')""",
            (
                user_id, 1 if prefs["privacy_mode"] else 0, prefs["pay_pref"],
                prefs["cookie_choice"], prefs["lang"],
            ),
        )
        conn.commit()
    session["privacy_mode"] = bool(prefs["privacy_mode"])
    session["pay_pref"] = prefs["pay_pref"]
    session["cookie_choice"] = prefs["cookie_choice"]
    session["lang"] = prefs["lang"]
    return prefs


def get_subscription(conn, email: str | None) -> dict | None:
    if not email:
        return None
    row = conn.execute(
        "SELECT * FROM subscriptions WHERE email = ? AND active = 1", (email.lower(),)
    ).fetchone()
    return dict(row) if row else None


def subscribe(conn, email: str, user_id: int | None = None) -> dict:
    email = (email or "").strip().lower()
    if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", email):
        raise ValueError("请输入有效的邮箱地址，例如 name@example.com")
    conn.execute(
        """INSERT INTO subscriptions(email, user_id, active) VALUES (?, ?, 1)
           ON CONFLICT(email) DO UPDATE SET active = 1, user_id = COALESCE(excluded.user_id, subscriptions.user_id)""",
        (email, user_id),
    )
    conn.commit()
    return dict(conn.execute("SELECT * FROM subscriptions WHERE email = ?", (email,)).fetchone())


def unsubscribe(conn, email: str | None) -> None:
    if email:
        conn.execute("UPDATE subscriptions SET active = 0 WHERE email = ?", (email.lower(),))
        conn.commit()