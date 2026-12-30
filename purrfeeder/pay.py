"""微信支付 / 支付宝支付 API 模拟（prepay → 收银台二维码 → notify 验签回调 → 状态机）。

说明：真实微信支付/支付宝需要企业商户号、API 密钥与备案回调地址，个人课程项目无法申请，
因此这里完整模拟「预支付下单 → 扫码 → 第三方异步回调通知 → 验签 → 幂等更新支付状态」的
接口链路，签名算法为 HMAC-SHA256，签名密钥由应用配置 PAY_NOTIFY_SECRET 提供（环境变量可覆盖）。

待签名串（字段顺序固定，amount 统一格式化为两位小数）：
    prepay_id={prepay_id}&order_no={order_no}&amount={amount:.2f}&channel={channel}&timestamp={timestamp}
签名：hex(HMAC_SHA256(PAY_NOTIFY_SECRET, 待签名串))
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from urllib.parse import urlencode

from flask import Blueprint, current_app, jsonify, request, session

from . import mail
from .db import get_db
from .services import money

bp = Blueprint("pay", __name__, url_prefix="/api/pay")

PAY_CHANNELS = {"wechat": "微信支付", "alipay": "支付宝支付", "paypal": "PayPal"}


def _secret() -> str:
    return current_app.config["PAY_NOTIFY_SECRET"]


def _payload() -> dict:
    return request.get_json(silent=True) or request.form.to_dict()


def sign_message(prepay_id: str, order_no: str, amount, channel: str, timestamp) -> str:
    return (
        f"prepay_id={prepay_id}&order_no={order_no}&amount={money(amount):.2f}"
        f"&channel={channel}&timestamp={timestamp}"
    )


def compute_sign(prepay_id: str, order_no: str, amount, channel: str, timestamp) -> str:
    msg = sign_message(prepay_id, order_no, amount, channel, timestamp)
    return hmac.new(_secret().encode("utf-8"), msg.encode("utf-8"), hashlib.sha256).hexdigest()


def _now_text() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())


def _append_log(logs_json: str, status: str, time_text: str, note: str = "") -> str:
    try:
        logs = json.loads(logs_json or "[]")
        if not isinstance(logs, list):
            logs = []
    except (TypeError, ValueError):
        logs = []
    entry = {"status": status, "time": time_text}
    if note:
        entry["note"] = note
    logs.append(entry)
    return json.dumps(logs, ensure_ascii=False)


def _owns_order(order, uid) -> bool:
    if order is None:
        return False
    if order.get("user_id") is not None:
        return bool(uid) and int(order["user_id"]) == int(uid)
    # 游客订单：只允许创建它的浏览器会话（cart_token）操作
    token = session.get("cart_token") or ""
    return bool(token) and order.get("session_key") == token


def _status_text(order) -> str:
    pay_status = order.get("pay_status") or "paid"
    raw = order.get("status") or ""
    if raw == "已退款" or pay_status == "refunded":
        return "已退款"
    if pay_status == "unpaid":
        if raw == "已取消":
            return "已取消"
        return "待付款"
    step = max(0, min(3, int(order.get("status_index") or 0)))
    return ["已下单", "已发货", "运输中", "已签收"][step]


@bp.post("/prepay")
def prepay():
    data = _payload()
    order_no = str(data.get("orderNo") or data.get("order_no") or "").strip()
    channel = str(data.get("channel") or "").strip().lower()
    if channel not in PAY_CHANNELS:
        return jsonify({"ok": False, "error": "仅支持微信支付（wechat）、支付宝（alipay）或 PayPal（paypal）"}), 400
    if not order_no:
        return jsonify({"ok": False, "error": "缺少订单号"}), 400
    conn = get_db()
    order = conn.execute("SELECT * FROM orders WHERE order_no = ?", (order_no,)).fetchone()
    if not order:
        return jsonify({"ok": False, "error": "订单不存在"}), 404
    if not _owns_order(order, session.get("user_id")):
        return jsonify({"ok": False, "error": "无权支付他人的订单"}), 403
    pay_status = order.get("pay_status") or "paid"
    if pay_status != "unpaid":
        return jsonify({"ok": False, "error": "该订单当前状态不可支付"}), 400
    if (order.get("status") or "") == "已取消":
        return jsonify({"ok": False, "error": "订单已取消，请重新下单"}), 400

    prepay_id = "PREPAY_" + secrets.token_hex(10).upper()
    conn.execute(
        "UPDATE orders SET prepay_id = ?, pay_channel = ? WHERE id = ? AND pay_status = 'unpaid'",
        (prepay_id, channel, order["id"]),
    )
    conn.commit()
    amount = money(order["total"])
    timestamp = str(int(time.time()))
    sign = compute_sign(prepay_id, order_no, amount, channel, timestamp)
    trade_no = "TRADE_" + secrets.token_hex(8).upper()
    qr_content = "purrfeeder://pay?" + urlencode({
        "channel": channel,
        "order_no": order_no,
        "prepay_id": prepay_id,
        "amount": f"{amount:.2f}",
        "timestamp": timestamp,
    })
    return jsonify({
        "ok": True,
        "prepayId": prepay_id,
        "orderNo": order_no,
        "amount": amount,
        "channel": channel,
        "channelName": PAY_CHANNELS[channel],
        "qrContent": qr_content,
        "sign": sign,
        "timestamp": timestamp,
        "tradeNo": trade_no,
    })


@bp.post("/notify")
def notify():
    """模拟第三方支付异步回调：先验签，再核对金额/预支付单号，最后原子条件更新防重复。"""
    data = _payload()
    prepay_id = str(data.get("prepay_id") or data.get("prepayId") or "").strip()
    order_no = str(data.get("order_no") or data.get("orderNo") or "").strip()
    channel = str(data.get("channel") or "").strip().lower()
    timestamp = str(data.get("timestamp") or "").strip()
    sign = str(data.get("sign") or "").strip()
    trade_no = str(data.get("trade_no") or data.get("tradeNo") or "").strip()
    raw_amount = data.get("amount")
    try:
        amount = float(raw_amount)
    except (TypeError, ValueError):
        amount = None

    if not prepay_id or not order_no or not channel or not timestamp or not sign or amount is None:
        return jsonify({"ok": False, "error": "回调参数不完整"}), 400

    expected = compute_sign(prepay_id, order_no, amount, channel, timestamp)
    if not hmac.compare_digest(expected, sign):
        return jsonify({"ok": False, "error": "签名验证失败"}), 400

    conn = get_db()
    order = conn.execute("SELECT * FROM orders WHERE order_no = ?", (order_no,)).fetchone()
    if not order:
        return jsonify({"ok": False, "error": "订单不存在"}), 404
    if (order.get("prepay_id") or "") != prepay_id:
        return jsonify({"ok": False, "error": "预支付单号与订单不匹配"}), 400
    if channel not in PAY_CHANNELS:
        return jsonify({"ok": False, "error": "支付渠道无效"}), 400
    if abs(money(amount) - money(order["total"])) > 0.01:
        return jsonify({"ok": False, "error": "金额与订单应付金额不一致"}), 400

    now = _now_text()
    pay_label = {"wechat": "微信", "alipay": "支付宝", "paypal": "PayPal"}.get(channel, channel)
    new_logs = _append_log(
        order.get("status_logs_json") or "[]",
        "已下单",
        now,
        f"支付成功（{pay_label}模拟回调）",
    )
    cur = conn.execute(
        """UPDATE orders
           SET pay_status = 'paid', status = '已下单', status_index = 0, paid_at = ?, status_logs_json = ?,
               pay_channel = ?, payment_method = ?, payment_name = ?
           WHERE order_no = ? AND pay_status = 'unpaid' AND status <> '已取消'""",
        (now, new_logs, channel, channel, PAY_CHANNELS[channel], order_no),
    )
    if cur.rowcount == 1:
        items = conn.execute(
            "SELECT product_id, qty FROM order_items WHERE order_id = ?", (order["id"],)
        ).fetchall()
        for it in items:
            conn.execute(
                "UPDATE products SET sales = sales + ? WHERE id = ?",
                (int(it["qty"]), it["product_id"]),
            )
        if (order.get("coupon_code") or "").strip():
            crow = conn.execute(
                """UPDATE coupons SET used_count = used_count + 1
                   WHERE code = ? AND active = 1 AND (max_uses = 0 OR used_count < max_uses)""",
                (order["coupon_code"],),
            )
            if crow.rowcount != 1:
                conn.rollback()
                return jsonify({
                    "ok": False,
                    "error": "优惠码已失效或已被领完，本次未扣款，请重新下单",
                }), 409
        # 首次支付成功：写入唯一一条 purchase 事件（带订单号与访客 vid），
        # 看板按「有效支付订单关联的访客」统计支付转化率，重复 notify 不会重复写入。
        vid = str(order.get("visitor_id") or "").strip()
        if not vid:
            if order.get("user_id") is not None:
                vid = f"user:{int(order['user_id'])}"
            elif (order.get("session_key") or "").strip():
                vid = f"guest:{order['session_key']}"
            else:
                vid = f"order:{order_no}"
            vid = vid[:80]
            conn.execute("UPDATE orders SET visitor_id = ? WHERE id = ?", (vid, order["id"]))
        purchase_payload = {
            "vid": vid,
            "order_no": order_no,
            "value": money(order["total"]),
            "payment_type": channel,
            "payment_name": PAY_CHANNELS[channel],
            "source": "pay_notify",
        }
        conn.execute(
            "INSERT INTO events(event, payload) VALUES (?, ?)",
            ("purchase", json.dumps(purchase_payload, ensure_ascii=False)),
        )
        conn.commit()
        # 首次支付成功：发送订单确认邮件（失败只记录结果，不影响支付回调返回成功）
        email_result = None
        try:
            fresh_order = conn.execute("SELECT * FROM orders WHERE id = ?", (order["id"],)).fetchone()
            order_items = conn.execute(
                "SELECT name, variant, price, qty FROM order_items WHERE order_id = ? ORDER BY id",
                (order["id"],),
            ).fetchall()
            email_result = mail.send_order_confirmation_email(fresh_order, order_items, conn=conn)
        except Exception as exc:  # noqa: BLE001
            email_result = {
                "sent": False, "demo": False,
                "to": str(order.get("email") or ""), "error": f"{type(exc).__name__}: {exc}",
            }
            print(f"[MAIL ORDER CONFIRM FAILED] order={order_no} {type(exc).__name__}: {exc}", flush=True)
        return jsonify({
            "ok": True, "status": "paid", "firstPaid": True, "tradeNo": trade_no, "email": email_result,
        })

    conn.rollback()
    fresh = conn.execute("SELECT * FROM orders WHERE order_no = ?", (order_no,)).fetchone()
    if not fresh:
        return jsonify({"ok": False, "error": "订单不存在"}), 404
    fresh_pay = fresh.get("pay_status") or "paid"
    if fresh_pay == "unpaid" and (fresh.get("status") or "") == "已取消":
        return jsonify({"ok": False, "error": "订单已取消，无法完成支付"}), 400
    return jsonify({
        "ok": True,
        "status": fresh_pay,
        "firstPaid": False,
        "message": "订单已处理过，忽略重复通知",
    })


@bp.get("/status")
def pay_status():
    order_no = (request.args.get("order_no") or "").strip()
    if not order_no:
        return jsonify({"ok": False, "error": "缺少订单号"}), 400
    conn = get_db()
    order = conn.execute("SELECT * FROM orders WHERE order_no = ?", (order_no,)).fetchone()
    if not order:
        return jsonify({"ok": False, "error": "订单不存在"}), 404
    if not _owns_order(order, session.get("user_id")):
        return jsonify({"ok": False, "error": "无权查看该订单"}), 403
    return jsonify({
        "ok": True,
        "orderNo": order["order_no"],
        "payStatus": order.get("pay_status") or "paid",
        "status": _status_text(order),
        "payChannel": order.get("pay_channel") or "",
        "prepayId": order.get("prepay_id") or "",
        "paidAt": order.get("paid_at") or "",
        "total": money(order["total"]),
    })