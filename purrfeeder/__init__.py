from __future__ import annotations

import os
import secrets
from pathlib import Path

from flask import Flask, g, jsonify, render_template, request, session

from .db import init_app as init_db_app, init_db
from .i18n import detect_lang, get_text

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATABASE_URL = "postgresql://postgres@127.0.0.1:55432/purrfeeder"


def _static_version(filename: str) -> str:
    """静态资源版本号（取文件 mtime），拼到 URL 的 ?v= 上，避免浏览器/代理沿用旧缓存。"""
    try:
        return str(int((BASE_DIR / "static" / filename).stat().st_mtime))
    except OSError:
        return "0"


def _load_or_create_secret(env_name: str, filename: str) -> str:
    """读取密钥：环境变量优先 → data/ 下本地密钥文件 → 自动生成并落盘（已 gitignore）。"""
    env_value = (os.environ.get(env_name) or "").strip()
    if env_value:
        return env_value
    path = BASE_DIR / "data" / filename
    try:
        value = path.read_text(encoding="utf-8").strip()
    except OSError:
        value = ""
    if value:
        return value
    value = secrets.token_hex(32)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value + "\n", encoding="utf-8")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    except OSError:
        pass
    return value


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
        static_url_path="/static",
    )
    app.config.update(
        SECRET_KEY=_load_or_create_secret("PURRFEEDER_SECRET", ".local_secret"),
        DATABASE_URL=(
            os.environ.get("PURRFEEDER_DATABASE_URL")
            or os.environ.get("DATABASE_URL")
            or DEFAULT_DATABASE_URL
        ),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 7,
        JSON_AS_ASCII=False,
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
        # 模拟支付网关与商户之间约定的 HMAC-SHA256 签名密钥（优先环境变量，其次 data/.pay_secret）
        PAY_NOTIFY_SECRET=_load_or_create_secret("PAY_NOTIFY_SECRET", ".pay_secret"),
    )
    if test_config:
        app.config.update(test_config)

    init_db_app(app)
    with app.app_context():
        init_db()

    @app.before_request
    def load_request_context():
        from .db import get_db

        uid = session.get("user_id")
        row = None
        if uid:
            row = get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
            # 账号被删除/禁用后，旧会话必须立即整体失效：
            # 在这里统一清理，保证购物车、支付、SSR 页面等所有读取 session.user_id 的地方口径一致
            if row is None or (row.get("status") or "active") != "active":
                session.pop("user_id", None)
                session.pop("admin_role", None)
                row = None
        g.user_row = row
        prefs = None
        if g.user_row:
            from .services import get_prefs

            prefs = get_prefs(get_db(), g.user_row["id"])
        lang = detect_lang(request, prefs)
        arg_lang = request.args.get("lang")
        if arg_lang in ("zh", "en"):
            session["lang"] = arg_lang
        g.lang = lang

    @app.after_request
    def set_lang_cookie(resp):
        if request.path.startswith("/static/"):
            return resp
        lang = getattr(g, "lang", None)
        if lang in ("zh", "en") and request.cookies.get("lang") != lang:
            resp.set_cookie("lang", lang, max_age=60 * 60 * 24 * 30, samesite="Lax")
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return resp

    @app.context_processor
    def inject_globals():
        lang = getattr(g, "lang", "zh")
        return {"lang": lang, "t": get_text(lang), "static_v": _static_version}

    from .admin_api import bp as admin_api_bp
    from .api import bp as api_bp
    from .auth import bp as auth_bp
    from .pay import bp as pay_bp
    from .views import bp as views_bp

    app.register_blueprint(views_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(pay_bp)
    app.register_blueprint(admin_api_bp)

    @app.route("/favicon.ico")
    def favicon():
        # 浏览器默认会探测 /favicon.ico，直接返回站点图标，避免控制台出现 404 报错
        return app.send_static_file("images/logo.png")

    @app.errorhandler(404)
    def not_found(error):
        en = getattr(g, "lang", "zh") == "en"
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": "Not found" if en else "接口不存在"}), 404
        return render_template("error.html", code=404, message="Page not found" if en else "页面不存在", active_page="error", page_css="error"), 404

    @app.errorhandler(500)
    def server_error(error):
        en = getattr(g, "lang", "zh") == "en"
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": "Internal server error" if en else "服务器内部错误"}), 500
        return render_template("error.html", code=500, message="Something went wrong, please try again later" if en else "服务器开小差了，请稍后再试", active_page="error", page_css="error"), 500

    return app