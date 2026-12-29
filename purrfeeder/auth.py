from __future__ import annotations

import math
import os
import re
import secrets
import time

from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from . import mail
from .db import get_db
from .login_guard import (
    clear_login_failures,
    login_retry_after,
    record_login_failure,
)
from .services import (
    cart_summary,
    claim_guest_orders,
    get_prefs,
    get_subscription,
    merge_carts_on_login,
)

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PHONE_RE = re.compile(r"^\d{10,15}$")
CODE_TTL = 300          # 验证码 5 分钟有效
RATE_LIMIT_SECONDS = 60  # 同一目标 + 渠道 + 用途 60 秒重发限流
MAX_ATTEMPTS = 5
EMAIL_PURPOSES = ("register", "reset")
SMS_PURPOSES = ("login", "register")


def _payload() -> dict:
    return request.get_json(silent=True) or request.form.to_dict()


def _public_user(user) -> dict:
    return {
        "id": user["id"],
        "username": user["username"],
        "name": user["name"],
        "email": user["email"],
        "is_admin": bool(user["is_admin"]),
    }


def _complete_login(conn, user) -> dict:
    session["user_id"] = user["id"]
    session.permanent = True
    merge_carts_on_login(conn, user["id"])
    claim_guest_orders(conn, user)
    return {
        "ok": True,
        "user": _public_user(user),
        "cart": cart_summary(conn),
        "prefs": get_prefs(conn, user["id"]),
        "subscription": get_subscription(conn, user["email"]),
    }


def _relax_rate() -> bool:
    """演示答辩时可设置环境变量 DEMO_RELAX_RATE=1 关闭 60 秒重发限流。"""
    return os.environ.get("DEMO_RELAX_RATE") == "1"


def _is_loopback() -> bool:
    """只信任 socket 的 remote_addr，绝不读取 X-Forwarded-For。"""
    return request.remote_addr in ("127.0.0.1", "::1")


CONSOLE_CODE_MESSAGE = "演示验证码已打印到启动网站的命令行窗口（黑窗口），请查看后输入"


def _insert_code(conn, target: str, channel: str, purpose: str, code: str, expires_at: int, *, used: int = 0):
    """作废该目标旧的有效码并插入一条新记录，返回新记录 id。"""
    with conn:
        conn.execute(
            "UPDATE verification_codes SET used = 1 WHERE target = ? AND channel = ? AND purpose = ? AND used = 0",
            (target, channel, purpose),
        )
        row = conn.execute(
            """INSERT INTO verification_codes(target, channel, purpose, code, expires_at, used)
               VALUES (?, ?, ?, ?, ?, ?) RETURNING id""",
            (target, channel, purpose, code, expires_at, used),
        ).fetchone()
    return row["id"]


def _rate_limit_left(conn, target: str, channel: str, purpose: str) -> int:
    row = conn.execute(
        """SELECT EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - to_timestamp(created_at, 'YYYY-MM-DD HH24:MI:SS'))) AS age
           FROM verification_codes
           WHERE target = ? AND channel = ? AND purpose = ?
           ORDER BY id DESC LIMIT 1""",
        (target, channel, purpose),
    ).fetchone()
    if not row or row.get("age") is None:
        return 0
    age = float(row["age"])
    if age < 0:
        age = 0
    if age < RATE_LIMIT_SECONDS:
        return max(1, int(math.ceil(RATE_LIMIT_SECONDS - age)))
    return 0


def _issue_code(conn, target: str, channel: str, purpose: str) -> str:
    code = str(secrets.randbelow(900000) + 100000)
    expires_at = int(time.time()) + CODE_TTL
    with conn:
        conn.execute(
            "UPDATE verification_codes SET used = 1 WHERE target = ? AND channel = ? AND purpose = ? AND used = 0",
            (target, channel, purpose),
        )
        conn.execute(
            """INSERT INTO verification_codes(target, channel, purpose, code, expires_at)
               VALUES (?, ?, ?, ?, ?)""",
            (target, channel, purpose, code, expires_at),
        )
    return code


def _verify_code(conn, target: str, channel: str, purpose: str, code: str):
    """校验验证码。返回 (row, error)。成功时不置 used，由调用方在同一事务里置 used=1。"""
    row = conn.execute(
        """SELECT * FROM verification_codes
           WHERE target = ? AND channel = ? AND purpose = ? AND used = 0
           ORDER BY id DESC LIMIT 1""",
        (target, channel, purpose),
    ).fetchone()
    if not row:
        return None, "验证码不存在或已失效，请重新获取"
    if int(row["expires_at"]) < int(time.time()):
        return None, "验证码已过期，请重新获取"
    if int(row["attempts"]) >= MAX_ATTEMPTS:
        return None, "验证码错误次数过多，请重新获取"
    if str(code).strip() != str(row["code"]):
        conn.execute(
            "UPDATE verification_codes SET attempts = attempts + 1 WHERE id = ?", (row["id"],)
        )
        conn.commit()
        left = MAX_ATTEMPTS - int(row["attempts"]) - 1
        if left <= 0:
            return None, "验证码错误次数过多，请重新获取"
        return None, f"验证码不正确，还可尝试 {left} 次"
    return row, None


# ---------------------------------------------------------------------------
# 邮箱验证码 / 模拟短信验证码
# ---------------------------------------------------------------------------

@bp.post("/send-code")
def send_code():
    data = _payload()
    email = str(data.get("email", "")).strip().lower()
    purpose = str(data.get("purpose") or "register").strip().lower()
    if purpose not in EMAIL_PURPOSES:
        return jsonify({"ok": False, "error": "验证码用途无效"}), 400
    if not EMAIL_RE.match(email) or len(email) > 120:
        return jsonify({"ok": False, "error": "请输入有效的邮箱地址"}), 400
    conn = get_db()
    user_row = conn.execute(
        "SELECT id, is_admin FROM users WHERE lower(email) = lower(?)", (email,)
    ).fetchone()
    if purpose == "register" and user_row:
        return jsonify({"ok": False, "error": "该邮箱已注册，请直接登录"}), 400

    if not _relax_rate():
        remain = _rate_limit_left(conn, email, "email", purpose)
        if remain > 0:
            return jsonify({"ok": False, "error": f"请 {remain} 秒后再试", "retryAfter": remain}), 429

    configured = mail.is_smtp_configured()
    code = str(secrets.randbelow(900000) + 100000)
    expires_at = int(time.time()) + CODE_TTL

    # 重置密码：不存在的邮箱也按统一响应与限流节奏处理，防止枚举与限流侧信道
    if purpose == "reset" and not user_row:
        _insert_code(conn, email, "email", purpose, code, expires_at, used=1)
        return jsonify({
            "ok": True,
            "channel": "email",
            "demo": not configured,
            "expiresIn": CODE_TTL,
            "codeInConsole": False,
            "message": "如果该邮箱已注册，将收到验证码（演示模式下请查看服务器命令行窗口）",
        })

    row_id = _insert_code(conn, email, "email", purpose, code, expires_at, used=0)
    if configured:
        ok, err = mail.send_email_code(email, code)
        if not ok:
            # 真实发信失败：作废这条验证码并返回明确错误，不假装已发送
            conn.execute("DELETE FROM verification_codes WHERE id = ?", (row_id,))
            conn.commit()
            return jsonify({"ok": False, "error": f"验证码邮件发送失败：{err}"}), 502
        return jsonify({"ok": True, "channel": "email", "demo": False, "message": "验证码已发送至邮箱"})

    # 演示模式（未配置 SMTP）：控制台打印；仅本机回环、非管理员目标才把 devCode 回传前端
    mail.send_email_code(email, code)
    is_admin_target = bool(user_row and int(user_row.get("is_admin") or 0) == 1)
    expose_dev_code = (
        (not configured)
        and _is_loopback()
        and not is_admin_target
        and (purpose != "reset" or bool(user_row))
    )
    if expose_dev_code:
        return jsonify({
            "ok": True,
            "channel": "email",
            "demo": True,
            "devCode": code,
            "expiresIn": CODE_TTL,
            "message": "演示模式（未配置 SMTP）：验证码已直接显示，也可查看后端控制台",
        })
    return jsonify({
        "ok": True,
        "channel": "email",
        "demo": True,
        "expiresIn": CODE_TTL,
        "codeInConsole": True,
        "message": CONSOLE_CODE_MESSAGE,
    })


@bp.post("/send-sms-code")
def send_sms_code():
    data = _payload()
    raw_phone = str(data.get("phone", "")).strip()
    phone = re.sub(r"\D", "", raw_phone)
    purpose = str(data.get("purpose") or "login").strip().lower()
    if purpose not in SMS_PURPOSES:
        return jsonify({"ok": False, "error": "验证码用途无效"}), 400
    if not PHONE_RE.match(phone):
        return jsonify({"ok": False, "error": "请输入有效的手机号（10–15 位数字）"}), 400
    conn = get_db()
    if not _relax_rate():
        remain = _rate_limit_left(conn, phone, "sms", purpose)
        if remain > 0:
            return jsonify({"ok": False, "error": f"请 {remain} 秒后再试", "retryAfter": remain}), 429
    code = _issue_code(conn, phone, "sms", purpose)
    ok, err = mail.sms_sender(phone, code)
    if not ok:
        return jsonify({"ok": False, "error": f"短信发送失败：{err}"}), 502
    placeholder_email = f"{phone}@sms.demo.local"
    target_user = conn.execute(
        "SELECT id, is_admin FROM users WHERE lower(email) = lower(?)", (placeholder_email,)
    ).fetchone()
    is_admin_target = bool(target_user and int(target_user.get("is_admin") or 0) == 1)
    expose_dev_code = _is_loopback() and not is_admin_target
    if expose_dev_code:
        return jsonify({
            "ok": True,
            "channel": "sms",
            "demo": True,
            "devCode": code,
            "expiresIn": CODE_TTL,
            "message": "模拟短信通道：验证码已直接显示，也可查看后端控制台",
        })
    return jsonify({
        "ok": True,
        "channel": "sms",
        "demo": True,
        "expiresIn": CODE_TTL,
        "codeInConsole": True,
        "message": CONSOLE_CODE_MESSAGE,
    })


@bp.post("/login")
def login():
    data = _payload()
    account = str(data.get("account", "")).strip()
    password = str(data.get("password", ""))
    if not account or not password:
        return jsonify({"ok": False, "error": "请输入账号和密码"}), 400
    retry_after = login_retry_after("front", account, request.remote_addr)
    if retry_after > 0:
        return jsonify({"ok": False, "error": "尝试次数过多，请 5 分钟后再试", "retryAfter": retry_after}), 429
    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE username = ? OR lower(email) = lower(?)",
        (account, account),
    ).fetchone()
    if not user or not check_password_hash(user["password_hash"], password):
        record_login_failure("front", account, request.remote_addr)
        return jsonify({"ok": False, "error": "账号或者密码不正确"}), 401
    if user.get("status", "active") != "active":
        return jsonify({"ok": False, "error": "该账号已被管理员禁用，无法登录"}), 403
    clear_login_failures("front", account, request.remote_addr)
    return jsonify(_complete_login(conn, user))


@bp.post("/register")
def register():
    data = _payload()
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    code = str(data.get("code", "")).strip()
    if not name:
        return jsonify({"ok": False, "error": "请填写昵称"}), 400
    if not EMAIL_RE.match(email):
        return jsonify({"ok": False, "error": "请输入有效的邮箱地址"}), 400
    if len(password) < 6:
        return jsonify({"ok": False, "error": "密码至少 6 位"}), 400
    if not code:
        return jsonify({"ok": False, "error": "请输入邮箱验证码"}), 400
    conn = get_db()
    if conn.execute("SELECT 1 FROM users WHERE lower(email) = lower(?)", (email,)).fetchone():
        return jsonify({"ok": False, "error": "该邮箱已注册，请直接登录"}), 409
    vrow, verr = _verify_code(conn, email, "email", "register", code)
    if verr:
        return jsonify({"ok": False, "error": verr}), 400

    base = re.sub(r"[^a-zA-Z0-9_]", "", email.split("@")[0]) or "user"
    username = base
    i = 1
    while conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
        i += 1
        username = f"{base}{i}"
    try:
        with conn:
            cur = conn.execute(
                "UPDATE verification_codes SET used = 1 WHERE id = ? AND used = 0", (vrow["id"],)
            )
            if cur.rowcount != 1:
                raise ValueError("验证码已失效，请重新获取")
            user_id = conn.execute(
                "INSERT INTO users(username, name, email, password_hash) VALUES (?, ?, ?, ?) RETURNING id",
                (username, name, email, generate_password_hash(password)),
            ).fetchone()["id"]
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except Exception:
        conn.rollback()
        return jsonify({"ok": False, "error": "该邮箱或用户名已存在，请直接登录"}), 409
    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return jsonify(_complete_login(conn, user)), 201


@bp.post("/sms-login")
def sms_login():
    data = _payload()
    phone = re.sub(r"\D", "", str(data.get("phone", "")).strip())
    code = str(data.get("code", "")).strip()
    if not PHONE_RE.match(phone):
        return jsonify({"ok": False, "error": "请输入有效的手机号（10–15 位数字）"}), 400
    if not code:
        return jsonify({"ok": False, "error": "请输入短信验证码"}), 400
    conn = get_db()
    vrow, verr = _verify_code(conn, phone, "sms", "login", code)
    if verr:
        return jsonify({"ok": False, "error": verr}), 400
    placeholder_email = f"{phone}@sms.demo.local"
    user = conn.execute(
        "SELECT * FROM users WHERE lower(email) = lower(?)", (placeholder_email,)
    ).fetchone()
    if user is None:
        username = f"u_{phone}"
        if conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
            username = f"u_{phone}_{secrets.token_hex(2)}"
        try:
            with conn:
                cur = conn.execute(
                    "UPDATE verification_codes SET used = 1 WHERE id = ? AND used = 0", (vrow["id"],)
                )
                if cur.rowcount != 1:
                    raise ValueError("验证码已失效，请重新获取")
                user_id = conn.execute(
                    "INSERT INTO users(username, name, email, password_hash) VALUES (?, ?, ?, ?) RETURNING id",
                    (
                        username,
                        f"手机用户{phone[-4:]}",
                        placeholder_email,
                        generate_password_hash(secrets.token_hex(16)),
                    ),
                ).fetchone()["id"]
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        except Exception:
            conn.rollback()
            return jsonify({"ok": False, "error": "创建演示买家失败，请稍后重试"}), 409
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    else:
        with conn:
            cur = conn.execute(
                "UPDATE verification_codes SET used = 1 WHERE id = ? AND used = 0", (vrow["id"],)
            )
            if cur.rowcount != 1:
                raise ValueError("验证码已失效，请重新获取")
    if user.get("status", "active") != "active":
        return jsonify({"ok": False, "error": "该账号已被管理员禁用，无法登录"}), 403
    return jsonify(_complete_login(conn, user))


@bp.post("/logout")
def logout():
    session.pop("user_id", None)
    session.pop("cart_token", None)
    session.pop("admin_role", None)
    return jsonify({"ok": True})


@bp.get("/me")
def me():
    conn = get_db()
    uid = session.get("user_id")
    if not uid:
        return jsonify({"ok": True, "user": None, "cart": cart_summary(conn), "prefs": get_prefs(conn, None)})
    user = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    if not user or user.get("status", "active") != "active":
        session.pop("user_id", None)
        session.pop("admin_role", None)
        return jsonify({"ok": True, "user": None, "cart": cart_summary(conn), "prefs": get_prefs(conn, None)})
    return jsonify({
        "ok": True,
        "user": _public_user(user),
        "cart": cart_summary(conn),
        "prefs": get_prefs(conn, user["id"]),
        "subscription": get_subscription(conn, user["email"]),
    })


@bp.post("/forgot")
def forgot():
    """找回 / 重置密码：校验邮箱重置验证码（一次性）后更新 password_hash。"""
    data = _payload()
    email = str(data.get("email") or data.get("account") or "").strip().lower()
    code = str(data.get("code", "")).strip()
    new_password = str(data.get("newPassword", ""))
    if not EMAIL_RE.match(email):
        return jsonify({"ok": False, "error": "请输入有效的邮箱地址"}), 400
    if not code:
        return jsonify({"ok": False, "error": "请输入邮箱验证码"}), 400
    if len(new_password) < 6:
        return jsonify({"ok": False, "error": "新密码至少 6 位"}), 400
    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE lower(email) = lower(?)", (email,)
    ).fetchone()
    if not user:
        return jsonify({"ok": False, "error": "验证码不正确或已失效"}), 400
    vrow, verr = _verify_code(conn, email, "email", "reset", code)
    if verr:
        return jsonify({"ok": False, "error": verr}), 400
    try:
        with conn:
            cur = conn.execute(
                "UPDATE verification_codes SET used = 1 WHERE id = ? AND used = 0", (vrow["id"],)
            )
            if cur.rowcount != 1:
                raise ValueError("验证码已失效，请重新获取")
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(new_password), user["id"]),
            )
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, "message": "密码已重置，请用新密码登录"})