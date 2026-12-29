from __future__ import annotations

from urllib.parse import urlencode

from flask import Blueprint, abort, g, redirect, render_template, request, session, url_for

from .db import get_db
from .i18n import get_text, tr_color, tr_variant_label
from .services import (
    active_banners,
    cart_summary,
    category_rows,
    featured_products,
    get_address,
    get_prefs,
    get_product,
    get_subscription,
    hot_reviews,
    list_orders,
    list_products,
    list_returns,
    order_public,
    serialize_product,
    sync_color_map,
)

bp = Blueprint("views", __name__)


def _user(conn):
    uid = session.get("user_id")
    if not uid:
        return None
    return conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()


def _public_user(user):
    if not user:
        return None
    return {
        "id": user["id"],
        "username": user["username"],
        "name": user["name"],
        "email": user["email"],
        "is_admin": bool(user["is_admin"]),
    }


def _lang() -> str:
    return getattr(g, "lang", "zh")


def _bootstrap(conn, user, cart, subscription, prefs) -> dict:
    t = get_text(_lang())
    return {
        "user": _public_user(user),
        "cart": cart,
        "subscription": subscription,
        "prefs": prefs,
        "lang": _lang(),
        "t": {
            "added": t["added"],
            "add_cart": t["add_cart"],
            "empty_products": t["empty_products"],
            "loading": t["loading"],
            "network_error": t["network_error"],
            "cart_added_toast": t["cart_added_toast"],
            "search_empty": t["search_empty"],
            "prev": t["pagination_prev"],
            "next": t["pagination_next"],
        },
        "i18n": t,
    }


def _common(conn, user=None):
    user = user if user is not None else _user(conn)
    cart = cart_summary(conn)
    prefs = get_prefs(conn, user["id"] if user else None)
    sub = get_subscription(conn, user["email"] if user else None)
    return {
        "current_user": _public_user(user),
        "cart": cart,
        "cart_count": cart["count"],
        "lang": _lang(),
        "t": get_text(_lang()),
        "bootstrap": _bootstrap(conn, user, cart, sub, prefs),
    }


@bp.get("/")
def home():
    conn = get_db()
    user = _user(conn)
    ctx = _common(conn, user)
    hot = featured_products(conn, _lang())
    banners = active_banners(conn, _lang())
    reviews = hot_reviews(conn, 6, _lang())
    sub = get_subscription(conn, user["email"] if user else None)
    return render_template(
        "home.html",
        active_page="home",
        page_title=ctx["t"]["home_title"],
        hot_products=hot,
        banners=banners,
        reviews=reviews,
        subscription=sub,
        **ctx,
    )


@bp.get("/about")
def about():
    conn = get_db()
    user = _user(conn)
    ctx = _common(conn, user)
    reviews = hot_reviews(conn, 3, _lang())
    stats = conn.execute(
        "SELECT COUNT(*) AS n, AVG(rating) AS avg_rating FROM reviews WHERE status = 'visible'"
    ).fetchone()
    return render_template(
        "about.html",
        active_page="about",
        page_title=ctx["t"]["about_title"] + " · PurrFeeder",
        reviews=reviews,
        review_count=int(stats["n"] or 0),
        review_avg=round(float(stats["avg_rating"] or 0), 1),
        **ctx,
    )


def _category_url(cat: str, q: str = "", filters: dict | None = None) -> str:
    params = {"cat": cat}
    if filters:
        for k in ("pet", "multi", "cap", "sort", "order"):
            if filters.get(k) and not (k == "sort" and filters[k] == "sales") and not (k == "order" and filters[k] == "desc"):
                params[k] = filters[k]
    if q:
        params["q"] = q
    return url_for("views.products") + "?" + urlencode(params)


@bp.get("/products")
def products():
    conn = get_db()
    user = _user(conn)
    ctx = _common(conn, user)
    lang = _lang()

    category = request.args.get("cat") or request.args.get("category") or "main"
    cats = category_rows(conn)
    slugs = [c["slug"] for c in cats]
    if category not in slugs:
        category = "main" if "main" in slugs else (slugs[0] if slugs else "main")
    pet = request.args.get("pet", "全部")
    multi = request.args.get("multi", "全部")
    cap = request.args.get("cap", "全部")
    sort = request.args.get("sort", "sales")
    if sort not in ("sales", "price", "new"):
        sort = "sales"
    order = request.args.get("order", "desc")
    if order not in ("asc", "desc"):
        order = "desc"
    q = request.args.get("q", "").strip()
    try:
        page = int(request.args.get("page", 1))
    except ValueError:
        page = 1

    result = list_products(
        conn,
        category=category, pet=pet, multi=multi, cap=cap,
        sort=sort, order=order, q=q, page=page, per_page=5, lang=lang,
    )
    filters = {
        "category": category, "pet": pet, "multi": multi,
        "cap": cap, "sort": sort, "order": order, "q": q,
    }

    def page_url(page_no: int) -> str:
        params = {
            "cat": category, "pet": pet, "multi": multi, "cap": cap,
            "sort": sort, "order": order, "page": page_no,
        }
        if q:
            params["q"] = q
        return url_for("views.products") + "?" + urlencode(params)

    pagination = [
        {"num": i, "url": page_url(i), "active": i == result["page"]}
        for i in range(1, result["pages"] + 1)
    ]
    prev_url = page_url(result["page"] - 1) if result["page"] > 1 else None
    next_url = page_url(result["page"] + 1) if result["page"] < result["pages"] else None

    tabs = [
        {
            "key": c["slug"],
            "label": c["name_en"] if lang == "en" and c.get("name_en") else c["name"],
            "url": _category_url(c["slug"], q, filters),
            "active": category == c["slug"],
        }
        for c in cats
    ]

    # Sort arrow for initial server render
    arrows = {}
    for key in ("sales", "price", "new"):
        if key == sort:
            arrows[key] = "▲" if order == "asc" else "▼"
        else:
            arrows[key] = ""

    return render_template(
        "products.html",
        active_page="products",
        page_title=ctx["t"]["products_title"],
        products=result["items"],
        total=result["total"],
        page=result["page"],
        pages=result["pages"],
        filters=filters,
        pagination=pagination,
        prev_url=prev_url,
        next_url=next_url,
        tabs=tabs,
        arrows=arrows,
        **ctx,
    )


@bp.get("/products/<int:product_id>")
def product_detail(product_id: int):
    conn = get_db()
    product = get_product(conn, product_id, _lang())
    if not product:
        abort(404)
    user = _user(conn)
    ctx = _common(conn, user)
    addons = []
    if product_id == 1:
        rows = conn.execute(
            "SELECT * FROM products WHERE id IN (16, 18, 19) AND on_shelf = 1 ORDER BY id"
        ).fetchall()
        from .services import serialize_product
        addons = [serialize_product(r, _lang()) for r in rows]

    # 多图：主图排第一，其余按 product_images.sort_order 排（去重与主图相同的 url）
    gallery = [{
        "url": product["img"],
        "img_url": product["img_url"],
        "alt": product["display_name"],
    }]
    for im in product["images"]:
        if im["url"] == product["img"]:
            continue
        gallery.append({
            "url": im["url"],
            "img_url": im["img_url"],
            "alt": im.get("alt") or product["display_name"],
        })
    cat = conn.execute("SELECT name, name_en FROM categories WHERE slug = ?", (product["category"],)).fetchone()
    if cat:
        cat_name = cat["name_en"] if _lang() == "en" and cat.get("name_en") else cat["name"]
    else:
        cat_name = "Pet Supplies" if _lang() == "en" else "宠物用品"

    lang = _lang()
    pet_en = {"猫": "Cats", "狗": "Dogs", "猫/小型犬": "Cats / Small dogs"}.get(product["pet"], product["pet"])
    multi_en = {"单宠": "Single pet", "多宠": "Multi-pet", "通用": "All"}.get(product["multi"], product["multi"])
    if lang == "en":
        from .i18n import spec_value_en

        spec_items = [
            ("Brand", "PurrFeeder"),
            ("Model", "PF-01" if product_id == 1 else f"PF-{product_id:02d}"),
            ("Category", cat_name),
            ("For pets", spec_value_en(pet_en)),
            ("Household", spec_value_en(multi_en)),
            ("Bin capacity", spec_value_en(product["cap"])),
            ("Stock", f"{product['stock']} units"),
        ]
        if product_id == 1:
            spec_items = [
                ("Brand", "PurrFeeder"), ("Wireless", "Wi-Fi 2.4GHz"), ("Model", "PF-01"),
                ("Capacities", "3L / 6L"), ("Dimensions", "24.5×20×26.5cm"), ("For pets", "Cats / small dogs"),
                ("Package size", "28×30×29cm"), ("Materials", "Food-grade plastic, stainless steel bowl"), ("Net weight", "1.6kg"),
            ]
    else:
        spec_items = [
            ("品牌", "PurrFeeder"),
            ("型号", "PF-01" if product_id == 1 else f"PF-{product_id:02d}"),
            ("分类", cat_name),
            ("适用宠物", product["pet"]),
            ("多宠/单宠", product["multi"]),
            ("容量档位", product["cap"]),
            ("库存", f"{product['stock']} 件"),
        ]
        if product_id == 1:
            spec_items = [
                ("品牌", "PurrFeeder"), ("无线连接", "Wi-Fi 2.4GHz"), ("型号", "PF-01"),
                ("可选容量", "3L / 6L"), ("产品尺寸", "24.5×20×26.5cm"), ("适用宠物", "猫/小型犬"),
                ("包装尺寸", "28×30×29cm"), ("材质", "食品级塑料、不锈钢碗"), ("净重", "1.6kg"),
            ]

    colors = []
    sizes = []
    for v in product["variants"]:
        if v["color"] and v["color"] not in colors:
            colors.append(v["color"])
        if v["size"] and v["size"] not in sizes:
            sizes.append(v["size"])
    default_variant = product["variants"][0] if product["variants"] else None
    prefs = get_prefs(conn, user["id"] if user else None)

    sync_color_map(conn)
    color_display = {c: tr_color(c, _lang()) for c in colors}
    return render_template(
        "product_detail.html",
        active_page="products",
        page_css="product_detail",
        page_title=f"{product['display_name']} · PurrFeeder",
        product=product,
        gallery=gallery,
        addons=addons,
        spec_items=spec_items,
        colors=colors,
        color_display=color_display,
        sizes=sizes,
        default_variant=default_variant,
        privacy_mode=prefs["privacy_mode"],
        **ctx,
    )


@bp.get("/cart")
def cart():
    conn = get_db()
    user = _user(conn)
    ctx = _common(conn, user)
    address = get_address(conn, user["id"]) if user else {
        "fName": "", "fPhone": "", "fEmail": "", "fCountry": "美国",
        "fState": "", "fCity": "", "fZip": "", "fAddr": "",
    }
    prefs = get_prefs(conn, user["id"] if user else None)
    from .services import serialize_product
    upsell_rows = conn.execute(
        "SELECT * FROM products WHERE id IN (16, 18, 19) AND on_shelf = 1 ORDER BY id"
    ).fetchall()
    upsell_products = [serialize_product(r, _lang()) for r in upsell_rows]
    return render_template(
        "cart.html",
        active_page="cart",
        page_title=("Shopping Cart · PurrFeeder" if _lang() == "en" else "购物车 · PurrFeeder"),
        address=address,
        pay_pref=prefs["pay_pref"],
        upsell_products=upsell_products,
        **ctx,
    )


@bp.get("/cashier")
def cashier():
    """模拟收银台：展示订单号/摘要/应付金额，前端自动调 /api/pay/prepay 并绘制模拟二维码。"""
    conn = get_db()
    user = _user(conn)
    ctx = _common(conn, user)
    order_no = (request.args.get("order_no") or "").strip()
    order = None
    error = ""
    row = conn.execute("SELECT * FROM orders WHERE order_no = ?", (order_no,)).fetchone() if order_no else None
    if not order_no:
        error = "Missing order number" if _lang() == "en" else "缺少订单号"
    elif not row:
        error = "Order not found" if _lang() == "en" else "订单不存在"
    else:
        owned = False
        if row.get("user_id") is not None:
            owned = bool(user and int(row["user_id"]) == int(user["id"]))
        else:
            token = session.get("cart_token") or ""
            owned = bool(token and row.get("session_key") == token)
        if not owned:
            error = ("You do not have access to this order. Please sign in with the ordering account." if _lang() == "en" else "无权查看该订单，请使用下单账号登录后重试")
        else:
            order = order_public(conn, row)
    cashier_ctx = {
        "orderNo": order_no,
        "order": order,
        "error": error,
        "user": ctx["current_user"],
    }
    return render_template(
        "cashier.html",
        active_page="cart",
        page_css="cashier",
        page_title=("Checkout · PurrFeeder" if _lang() == "en" else "收银台 · PurrFeeder"),
        order=order,
        order_no=order_no,
        cashier_error=error,
        cashier_ctx=cashier_ctx,
        **ctx,
    )


@bp.get("/login")
def login():
    conn = get_db()
    user = _user(conn)
    next_url = request.args.get("next", "")
    if not next_url.startswith("/") or next_url.startswith("//"):
        next_url = ""
    if user:
        return redirect(next_url or url_for("views.account"))
    ctx = _common(conn, None)
    return render_template(
        "login.html",
        active_page="account",
        page_css="login",
        page_title=ctx["t"]["login_title"] + " · PurrFeeder",
        next_url=next_url,
        **ctx,
    )


@bp.get("/account")
def account():
    conn = get_db()
    user = _user(conn)
    ctx = _common(conn, user)
    if not user:
        return render_template(
            "account.html",
            active_page="account",
            page_title=ctx["t"]["account_title"] + " · PurrFeeder",
            orders=[], returns=[], address={}, prefs=get_prefs(conn, None),
            **ctx,
        )
    address = get_address(conn, user["id"])
    prefs = get_prefs(conn, user["id"])
    orders = list_orders(conn, user["id"])
    returns = list_returns(conn, user["id"])
    sub = get_subscription(conn, user["email"])
    return render_template(
        "account.html",
        active_page="account",
        page_title=ctx["t"]["account_title"] + " · PurrFeeder",
        orders=orders,
        returns=returns,
        address=address,
        prefs=prefs,
        subscription=sub,
        **ctx,
    )


@bp.get("/admin")
def admin_page():
    """商家管理后台（独立单页，不套前台 base 布局）。"""
    return render_template("admin.html")


@bp.get("/policy")
def policy():
    conn = get_db()
    user = _user(conn)
    ctx = _common(conn, user)
    return render_template(
        "policy.html",
        active_page="policy",
        page_title=ctx["t"]["policy_title"] + " · PurrFeeder",
        **ctx,
    )