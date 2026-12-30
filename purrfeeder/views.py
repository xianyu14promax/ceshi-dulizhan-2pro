from __future__ import annotations

from datetime import date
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
    list_faqs,
    list_orders,
    list_products,
    list_returns,
    list_shipping_methods,
    order_public,
    serialize_product,
    sync_color_map,
)

bp = Blueprint("views", __name__)


def _user(conn):
    uid = session.get("user_id")
    if not uid:
        return None
    user = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    if not user or (user.get("status") or "active") != "active":
        # 账号已被删除/禁用：立即作废当前会话，前台回到未登录状态
        session.pop("user_id", None)
        session.pop("admin_role", None)
        return None
    return user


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
    # 首页的场景卡「同款方案」、底部「立即购买」和首屏按钮文案都是围绕旗舰款（商品 #1）写死的。
    # 旗舰款下架/删除后必须同步降级为通用入口，否则会出现“已下架商品仍在首页展示可点”的不一致。
    flagship = conn.execute("SELECT on_shelf FROM products WHERE id = 1").fetchone()
    flagship_on_shelf = bool(flagship and int(flagship["on_shelf"] or 0) == 1)
    if not flagship_on_shelf:
        for b in banners:
            link = str(b.get("link_url") or "")
            if link == "/products/1" or link.startswith(("/products/1?", "/products/1#", "/products/1/")):
                b["link_url"] = url_for("views.products")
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
        flagship_on_shelf=flagship_on_shelf,
        **ctx,
    )


@bp.get("/about")
def about():
    conn = get_db()
    user = _user(conn)
    ctx = _common(conn, user)
    reviews = hot_reviews(conn, 3, _lang())
    stats = conn.execute(
        """SELECT COUNT(*) AS n, AVG(r.rating) AS avg_rating
           FROM reviews r JOIN products p ON p.id = r.product_id
           WHERE r.status = 'visible' AND p.on_shelf = 1"""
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
    lang = _lang()
    # 详情长图区文案（29 个商品专属，中英双语；未收录的新商品自动降级为通用内容）
    from .product_story import STORY_ICONS, get_product_story, story_alt_for

    story = get_product_story(product_id, lang, product)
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
        # story 图的 alt 按当前语言取（英文页不得出现汉字），其余图沿用管理员填写的 alt / 商品名
        gallery.append({
            "url": im["url"],
            "img_url": im["img_url"],
            "alt": (None if story.get("is_fallback") else story_alt_for(product_id, im["url"], lang))
                   or im.get("alt") or product["display_name"],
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

    # 有专属详情文案的商品：规格卡用 story.specs（6–8 条更具体），并在末尾追加动态库存
    if story and not story.get("is_fallback"):
        spec_items = [tuple(pair) for pair in story["specs"]]
        spec_items.append((
            ctx["t"]["story_spec_stock"],
            f"{product['stock']}{ctx['t']['story_stock_unit']}",
        ))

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
        story=story,
        story_icons=STORY_ICONS,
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
    # 购物车“可用优惠码”提示跟随后台启用的优惠码：停用/删除/过期/次数用完都不再宣传
    today_iso = date.today().isoformat()
    promo_codes = []
    for r in conn.execute("SELECT code, expires_at, max_uses, used_count FROM coupons WHERE active = 1 ORDER BY code").fetchall():
        expires = (r.get("expires_at") or "").strip()
        if expires and expires < today_iso:
            continue
        if r.get("max_uses") and int(r.get("used_count") or 0) >= int(r["max_uses"]):
            continue
        promo_codes.append(r["code"])
    ctx["bootstrap"]["promo_codes"] = promo_codes
    return render_template(
        "cart.html",
        active_page="cart",
        page_title=("Shopping Cart · PurrFeeder" if _lang() == "en" else "购物车 · PurrFeeder"),
        address=address,
        pay_pref=prefs["pay_pref"],
        upsell_products=upsell_products,
        promo_codes=promo_codes,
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
    if not user:
        # 未登录访问账户页直接去登录页（不再先展示一张“立即登录”引导卡），
        # 登录成功后由 next 参数回到这里。
        return redirect(url_for("views.login", next="/account"))
    ctx = _common(conn, user)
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


@bp.get("/admin/screen")
def admin_screen_page():
    """全球数据大屏（独立全屏页；数据来自 /api/admin/screen，未登录时接口返回 401，页面显示登录引导）。"""
    return render_template("admin_screen.html")


@bp.get("/support")
def support():
    conn = get_db()
    user = _user(conn)
    ctx = _common(conn, user)
    # 常见问题改由数据库 faqs 表提供：首屏仍由后端渲染（无 JS 时可看），
    # 前端 page-support.js 再按分类通过 /api/faqs?cat= 异步刷新。
    faqs = list_faqs(conn, "all", _lang())
    return render_template(
        "support.html",
        active_page="support",
        page_title=ctx["t"]["support_title"] + " · PurrFeeder",
        faqs=faqs,
        **ctx,
    )


@bp.get("/policy")
def policy():
    conn = get_db()
    user = _user(conn)
    ctx = _common(conn, user)
    # 物流表格数据来自 shipping_methods 表，前端 page-policy.js 再通过 /api/shipping-methods 异步刷新
    shipping_methods = list_shipping_methods(conn, _lang())
    return render_template(
        "policy.html",
        active_page="policy",
        page_title=ctx["t"]["policy_title"] + " · PurrFeeder",
        shipping_methods=shipping_methods,
        **ctx,
    )