"""邮箱 / 短信验证码发送通道（仅使用 Python 标准库）。

邮箱发送支持两种模式：
1. 已配置 SMTP（环境变量优先，其次 data/smtp_config.json）：用 smtplib 真实发送验证码邮件；
2. 未配置 SMTP（课程演示默认）：在 Flask 控制台打印 ``[DEMO EMAIL CODE] ...``，接口把
   ``demo: true`` 和 ``devCode`` 返回给前端直接显示。

短信通道：个人课程项目没有企业短信签名资质，默认使用模拟通道（控制台打印
``[DEMO SMS CODE] ...``）。``sms_sender`` 是预留的真实服务商（阿里云/腾讯云短信）接入点，
接入时只需替换本函数并在其中调用对应 SDK 的 SendSms 接口，数据库/限流/校验逻辑无需改动。
"""
from __future__ import annotations

import html as html_lib
import json
import os
import smtplib
from email.message import EmailMessage
from email.utils import make_msgid
from pathlib import Path

from .mail_template import render_code_email_html

BASE_DIR = Path(__file__).resolve().parent.parent
SMTP_CONFIG_PATH = BASE_DIR / "data" / "smtp_config.json"
LOGO_PATH = BASE_DIR / "static" / "images" / "logo.png"
MAIL_DIGITS_DIR = BASE_DIR / "static" / "images" / "mail-digits"


def get_smtp_config() -> dict | None:
    """返回 SMTP 配置字典；未配置返回 None。

    优先级：环境变量 SMTP_HOST/SMTP_PORT/SMTP_USER/SMTP_PASS/SMTP_FROM
    → data/smtp_config.json（已加入 .gitignore，不放真实授权码进仓库）。
    设置 PF_MAIL_FORCE_DEMO=1 时强制走演示模式（自动化测试用，避免真实发信）。
    """
    if (os.environ.get("PF_MAIL_FORCE_DEMO") or "").strip() == "1":
        return None
    env = {
        "host": (os.environ.get("SMTP_HOST") or "").strip(),
        "port": (os.environ.get("SMTP_PORT") or "").strip(),
        "user": (os.environ.get("SMTP_USER") or "").strip(),
        "password": os.environ.get("SMTP_PASS") or "",
        "from": (os.environ.get("SMTP_FROM") or "").strip(),
    }
    if env["host"] and env["user"] and env["password"]:
        return {
            "host": env["host"],
            "port": int(env["port"] or 465),
            "user": env["user"],
            "password": env["password"],
            "from": env["from"] or env["user"],
        }
    cfg = _read_json_config()
    if cfg and cfg.get("host") and cfg.get("user") and cfg.get("password"):
        return {
            "host": str(cfg["host"]).strip(),
            "port": int(cfg.get("port") or 465),
            "user": str(cfg["user"]).strip(),
            "password": str(cfg["password"]),
            "from": str(cfg.get("from") or cfg.get("user")).strip(),
        }
    return None


def _read_json_config() -> dict | None:
    try:
        if SMTP_CONFIG_PATH.exists():
            data = json.loads(SMTP_CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except (OSError, ValueError):
        return None
    return None


def is_smtp_configured() -> bool:
    return get_smtp_config() is not None


def _build_code_mail(to_email: str, code: str, from_email: str) -> EmailMessage:
    """构造验证码邮件：纯文本 + 编辑部设计风格 HTML + 内嵌 logo/描边数字。"""
    msg = EmailMessage()
    msg["Subject"] = "PurrFeeder 验证码"
    msg["From"] = from_email
    msg["To"] = to_email
    msg.set_content(
        f"您的 PurrFeeder 验证码是：{code}\n\n"
        "验证码 5 分钟内有效，请勿泄露给他人。\n"
        "如非本人操作，请忽略本邮件。\n"
    )

    logo_cid_raw = make_msgid(domain="purrfeeder.local")
    logo_cid = logo_cid_raw.strip("<>")
    digits = [c for c in str(code) if c.isdigit()][:6]
    digit_parts: list[tuple[str, str, str]] = []
    for digit in digits:
        cid_raw = make_msgid(domain="purrfeeder.local")
        digit_parts.append((digit, cid_raw.strip("<>"), cid_raw))

    html = render_code_email_html(code, logo_cid, [p[1] for p in digit_parts])
    msg.add_alternative(html, subtype="html")
    html_part = msg.get_body(preferencelist=("html",))
    if html_part is not None:
        # 站点真实 logo + 多线描边数字都以 CID 内嵌，避免邮箱拦截外链图片
        embedded = [("logo", LOGO_PATH, logo_cid_raw)]
        for i, (digit, _cid, cid_raw) in enumerate(digit_parts):
            embedded.append((f"digit-{i}", MAIL_DIGITS_DIR / f"{digit}.png", cid_raw))
        for _label, path, cid_raw in embedded:
            try:
                html_part.add_related(path.read_bytes(), "image", "png", cid=cid_raw)
            except OSError:
                continue
    return msg


def send_email_code(to_email: str, code: str) -> tuple[bool, str]:
    """发送邮箱验证码。

    返回值 ``(ok, error_message)``：
    - 已配置 SMTP：真实发送成功返回 (True, '')；异常返回 (False, 错误原因)。
    - 未配置 SMTP（演示模式）：控制台打印醒目标记并返回 (True, '')。
    """
    cfg = get_smtp_config()
    if not cfg:
        print(f"[DEMO EMAIL CODE] to={to_email} code={code} (未配置 SMTP，演示模式)", flush=True)
        return True, ""
    msg = _build_code_mail(to_email, code, cfg["from"])
    try:
        port = int(cfg["port"])
        if port == 465:
            with smtplib.SMTP_SSL(cfg["host"], port, timeout=12) as server:
                server.login(cfg["user"], cfg["password"])
                server.send_message(msg)
        else:
            with smtplib.SMTP(cfg["host"], port, timeout=12) as server:
                server.ehlo()
                try:
                    server.starttls()
                    server.ehlo()
                except smtplib.SMTPException:
                    pass
                server.login(cfg["user"], cfg["password"])
                server.send_message(msg)
        return True, ""
    except Exception as exc:  # noqa: BLE001 - 发信失败必须如实返回错误原因
        return False, f"{type(exc).__name__}: {exc}"


def sms_sender(phone: str, code: str) -> tuple[bool, str]:
    """短信发送通道：默认模拟通道（控制台打印）。

    真实接入说明：阿里云短信（Dysmsapi SendSms）或腾讯云短信（SendSms）都需要企业资质
    审核通过的签名与模板 ID，个人课程项目无法申请，因此这里使用模拟通道；接入真实
    服务商时只需在本函数内替换为对应 SDK 调用，返回 (True, '') 或 (False, 错误信息)。
    """
    print(f"[DEMO SMS CODE] phone={phone} code={code} (模拟短信通道，未真实发送)", flush=True)
    return True, ""


# ===========================================================================
# 交易 / 售后 / 订阅通知邮件
# 视觉沿用验证码邮件同一套品牌外壳：深绿底 #06110F、卡片 #0B1B17、荧光绿
# 强调色 #C8FF6B、全内联样式，兼容 QQ / 163 / Outlook。
# ===========================================================================

RETURN_WAREHOUSE_ADDRESS = (
    os.environ.get("PF_RETURN_WAREHOUSE")
    or "PurrFeeder 北美售后仓（演示）\n1830 Harbor Blvd, Suite 210, Los Angeles, CA 90021, USA"
)

_MAIL_KIND_LABELS = {
    "order_confirm": "订单确认",
    "shipping": "发货通知",
    "return_result": "售后审核结果",
    "broadcast": "订阅群发",
}


def _esc(value) -> str:
    return html_lib.escape(str(value if value is not None else ""), quote=True)


def _fmt_money(value) -> str:
    try:
        return f"${float(value or 0):.2f}"
    except (TypeError, ValueError):
        return "$0.00"


def _pill(text: str, *, tone: str = "lime") -> str:
    palette = {
        "lime": ("#162E23", "#365C41", "#C8FF6B"),
        "amber": ("#2A2314", "#5C4A1F", "#FFD166"),
    }
    bg, border, color = palette.get(tone, palette["lime"])
    return (
        f'<span style="display:inline-block;padding:4px 10px;border-radius:999px;background:{bg};'
        f'border:1px solid {border};font-size:12px;line-height:1.5;font-weight:700;color:{color};">{_esc(text)}</span>'
    )


def _kv_table(rows) -> str:
    """两列信息表：左侧浅绿标签，右侧米白加粗值（value 可含安全 HTML）。"""
    trs = "".join(
        '<tr>'
        '<td style="padding:7px 0;font-size:12.5px;line-height:1.7;color:#8EADA2;white-space:nowrap;'
        f'vertical-align:top;width:92px;">{_esc(key)}</td>'
        '<td style="padding:7px 0;font-size:13.5px;line-height:1.7;color:#F2EFE2;font-weight:700;'
        f'word-break:break-word;">{value}</td>'
        '</tr>'
        for key, value in rows
    )
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">{trs}</table>'


def _highlight_box(text: str, label: str = "", *, size: int = 22) -> str:
    """深色圆角号码框：与验证码数字格同一视觉语言，用于订单号 / 物流单号。"""
    label_html = (
        '<div style="font-family:Consolas,Menlo,monospace;font-size:10px;letter-spacing:1.8px;'
        f'color:#87A99E;margin-bottom:8px;">{_esc(label)}</div>'
        if label else ""
    )
    return (
        '<div style="background:#10241E;border:1px solid #2F5A4E;border-radius:12px;padding:14px 16px;text-align:center;">'
        + label_html
        + f'<div style="font-family:Consolas,Menlo,monospace;font-size:{size}px;line-height:1.35;font-weight:800;'
        f'letter-spacing:1.2px;color:#F7F4E8;word-break:break-all;">{_esc(text)}</div>'
        '</div>'
    )


def _card(inner_html: str) -> str:
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="background:#0E221C;border:1px solid #21473D;border-radius:18px;">'
        '<tr><td style="padding:18px 20px;">'
        + inner_html +
        '</td></tr></table>'
    )


def _block(inner_html: str, padding: str = "22px 30px 0 30px") -> str:
    return f'<tr><td style="{padding}">{inner_html}</td></tr>'


def _multiline_html(text: str) -> str:
    return "<br>".join(_esc(line) for line in str(text or "").split("\n"))


_BRAND_SHELL = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="color-scheme" content="dark">
<meta name="supported-color-schemes" content="dark">
<title>{{DOC_TITLE}}</title>
</head>
<body style="margin:0;padding:0;background:#06110F;color:#F5F2E6;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',Arial,sans-serif;">
<div style="display:none;max-height:0;max-width:0;overflow:hidden;opacity:0;color:#06110F;">{{PREHEADER}}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#06110F" style="background:#06110F;margin:0;padding:0;">
  <tr>
    <td align="center" style="padding:32px 14px;">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:620px;background:#0B1B17;border:1px solid #21473D;border-radius:24px;overflow:hidden;">
        <tr>
          <td style="padding:26px 30px 0 30px;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
              <tr>
                <td valign="middle">
                  <table role="presentation" cellpadding="0" cellspacing="0" border="0">
                    <tr>
                      <td width="44" height="44" align="center" valign="middle" bgcolor="#DFF7EA" style="width:44px;height:44px;border-radius:13px;background:#DFF7EA;text-align:center;vertical-align:middle;">
                        <img src="cid:{{LOGO_CID}}" width="28" height="29" alt="PurrFeeder" style="display:block;width:28px;height:29px;border:0;outline:none;margin:0 auto;">
                      </td>
                      <td style="padding-left:12px;vertical-align:middle;">
                        <div style="font-size:20px;font-weight:800;letter-spacing:-0.2px;color:#F7F4E8;line-height:1.2;">PurrFeeder</div>
                        <div style="font-size:11px;letter-spacing:1.6px;color:#87A99E;margin-top:3px;">{{BRAND_SUB}}</div>
                      </td>
                    </tr>
                  </table>
                </td>
                <td align="right" valign="middle">
                  <span style="display:inline-block;padding:6px 11px;border:1px solid #2C594D;border-radius:999px;font-family:Consolas,Menlo,monospace;font-size:10px;letter-spacing:1.4px;color:#C8FF6B;">{{BADGE}}</span>
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <tr>
          <td style="padding:30px 30px 8px 30px;">
            <div style="font-family:Consolas,Menlo,monospace;font-size:11px;letter-spacing:2px;color:#C8FF6B;margin-bottom:10px;">{{EYEBROW}}</div>
            <h1 style="margin:0;font-size:28px;line-height:1.3;font-weight:800;color:#F7F4E8;">{{HEADING}}</h1>
            <p style="margin:12px 0 0 0;font-size:14px;line-height:1.8;color:#A9C4BA;">{{INTRO}}</p>
          </td>
        </tr>
        {{SECTIONS}}
        <tr>
          <td style="padding:24px 30px 26px 30px;">
            <div style="border-top:1px solid #1C3A31;padding-top:18px;">
              {{FOOTER_NOTE}}
              <p style="margin:0;font-size:12px;line-height:1.7;color:#6F8E84;">PurrFeeder · 懂每一只宠物的智能喂食器</p>
              <p style="margin:4px 0 0 0;font-size:11px;line-height:1.7;color:#4F6E64;">此邮件由系统自动发送，请勿直接回复。</p>
            </div>
          </td>
        </tr>
      </table>
    </td>
  </tr>
</table>
</body>
</html>"""


def _render_brand_email(
    *,
    doc_title: str,
    preheader: str,
    brand_sub: str,
    badge: str,
    eyebrow: str,
    heading: str,
    intro: str,
    sections: list[str],
    footer_note: str = "",
) -> str:
    """渲染品牌外壳通知邮件；logo 使用 cid 占位符，由发送函数替换成真实 CID。"""
    note_html = (
        f'<p style="margin:0 0 10px 0;font-size:12px;line-height:1.8;color:#8EADA2;">{_esc(footer_note)}</p>'
        if footer_note else ""
    )
    return (
        _BRAND_SHELL
        .replace("{{DOC_TITLE}}", _esc(doc_title))
        .replace("{{PREHEADER}}", _esc(preheader))
        .replace("{{BRAND_SUB}}", _esc(brand_sub))
        .replace("{{BADGE}}", _esc(badge))
        .replace("{{EYEBROW}}", _esc(eyebrow))
        .replace("{{HEADING}}", _esc(heading))
        .replace("{{INTRO}}", _esc(intro))
        .replace("{{SECTIONS}}", "".join(sections))
        .replace("{{FOOTER_NOTE}}", note_html)
    )


# ---------- 发送内核与日志 ----------

def _deliver(msg: EmailMessage, cfg: dict) -> tuple[bool, str]:
    """按 SMTP 配置投递邮件（465 走 SSL，其余端口尝试 STARTTLS）。"""
    try:
        port = int(cfg["port"])
        if port == 465:
            with smtplib.SMTP_SSL(cfg["host"], port, timeout=12) as server:
                server.login(cfg["user"], cfg["password"])
                server.send_message(msg)
        else:
            with smtplib.SMTP(cfg["host"], port, timeout=12) as server:
                server.ehlo()
                try:
                    server.starttls()
                    server.ehlo()
                except smtplib.SMTPException:
                    pass
                server.login(cfg["user"], cfg["password"])
                server.send_message(msg)
        return True, ""
    except Exception as exc:  # noqa: BLE001 - 发信失败必须如实返回错误原因
        return False, f"{type(exc).__name__}: {exc}"


def _log_email(conn, kind: str, to_email: str, subject: str, result: dict, ref_no: str = "") -> None:
    """写 email_logs 表（失败不影响主流程）。"""
    if conn is None:
        return
    status = "demo" if result.get("demo") else ("sent" if result.get("sent") else "failed")
    try:
        conn.execute(
            "INSERT INTO email_logs(kind, to_email, subject, status, error, ref_no) VALUES (?, ?, ?, ?, ?, ?)",
            (kind, to_email[:200], subject[:200], status, str(result.get("error") or "")[:500], str(ref_no or "")[:80]),
        )
        conn.commit()
    except Exception as exc:  # noqa: BLE001
        try:
            conn.rollback()
        except Exception:  # noqa: BLE001
            pass
        print(f"[EMAIL LOG SKIPPED] {type(exc).__name__}: {exc}", flush=True)


def _send_brand_mail(
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
    *,
    kind: str,
    conn=None,
    ref_no: str = "",
) -> dict:
    """发送品牌 HTML 邮件。

    返回 ``{"sent": bool, "demo": bool, "to": str, "error": str}``：
    - 已配置 SMTP：真实发送；
    - 未配置 SMTP（PF_MAIL_FORCE_DEMO=1 或没有配置文件）：演示模式，控制台打印并视作成功（demo=True）。
    """
    to_email = str(to_email or "").strip()
    subject = " ".join(str(subject or "").split())  # 去掉换行，防邮件头注入
    result = {"sent": False, "demo": False, "to": to_email, "error": ""}
    if not to_email or "@" not in to_email or any(c in to_email for c in "\r\n"):
        result["error"] = "收件邮箱无效"
        _log_email(conn, kind, to_email, subject, result, ref_no)
        return result
    cfg = get_smtp_config()
    if not cfg:
        print(
            f"[DEMO EMAIL {kind}] to={to_email} subject={subject} ref={ref_no} "
            f"(未配置 SMTP，演示模式未真实发信)",
            flush=True,
        )
        result["sent"] = True
        result["demo"] = True
        _log_email(conn, kind, to_email, subject, result, ref_no)
        return result

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg["from"]
    msg["To"] = to_email
    msg.set_content(text_body)
    logo_cid_raw = make_msgid(domain="purrfeeder.local")
    logo_cid = logo_cid_raw.strip("<>")
    msg.add_alternative(html_body.replace("{{LOGO_CID}}", logo_cid), subtype="html")
    try:
        logo_bytes = LOGO_PATH.read_bytes()
        html_part = msg.get_body(preferencelist=("html",))
        if html_part is not None:
            html_part.add_related(logo_bytes, "image", "png", cid=logo_cid_raw)
    except OSError:
        pass
    ok, err = _deliver(msg, cfg)
    result["sent"] = ok
    result["error"] = err
    _log_email(conn, kind, to_email, subject, result, ref_no)
    return result


# ---------- 订单确认 ----------

def _order_address_html(order: dict) -> str:
    lines = [
        f"{order.get('name') or ''} · {order.get('phone') or ''}",
        str(order.get("address") or ""),
        f"{order.get('city') or ''}, {order.get('state') or ''} {order.get('zip') or ''}".strip(),
        str(order.get("country") or ""),
    ]
    return '<br>'.join(_esc(x) for x in lines if x.strip())


def _order_items_card_html(order: dict, items) -> str:
    rows = ""
    for it in items:
        it = dict(it)
        name = _esc(it.get("name") or "")
        variant = str(it.get("variant") or "").strip()
        if variant:
            name += f'<span style="color:#8EADA2;font-weight:400;">（{_esc(variant)}）</span>'
        qty = int(it.get("qty") or 0)
        line_total = float(it.get("price") or 0) * qty
        rows += (
            '<tr>'
            f'<td style="padding:9px 0;border-bottom:1px solid #1C3A31;font-size:13px;line-height:1.6;color:#E7F0EA;">'
            f'{name}<span style="color:#87A99E;"> × {qty}</span></td>'
            f'<td align="right" style="padding:9px 0;border-bottom:1px solid #1C3A31;font-size:13px;line-height:1.6;'
            f'color:#F7F4E8;font-weight:700;white-space:nowrap;">{_fmt_money(line_total)}</td>'
            '</tr>'
        )
    subtotal = float(order.get("subtotal") or 0)
    discount = float(order.get("discount") or 0)
    shipping = float(order.get("shipping") or 0)
    total = float(order.get("total") or 0)

    def total_row(label: str, value: str, *, strong: bool = False, color: str = "#A9C4BA") -> str:
        lw = "700" if strong else "400"
        vcolor = "#C8FF6B" if strong else "#E7F0EA"
        vsize = "16px" if strong else "13px"
        return (
            '<tr>'
            f'<td style="padding:6px 0;font-size:13px;line-height:1.6;color:{color};font-weight:{lw};">{_esc(label)}</td>'
            f'<td align="right" style="padding:6px 0;font-size:{vsize};line-height:1.6;color:{vcolor};font-weight:700;white-space:nowrap;">{value}</td>'
            '</tr>'
        )

    totals = total_row("商品小计", _fmt_money(subtotal))
    if discount > 0:
        totals += total_row(
            "优惠" + (f"（{order.get('coupon_code')}）" if order.get("coupon_code") else ""),
            "-" + _fmt_money(discount),
        )
    totals += total_row("运费", "免运费" if shipping <= 0 else _fmt_money(shipping))
    totals += total_row("实付合计", _fmt_money(total), strong=True)

    return _card(
        '<div style="font-family:Consolas,Menlo,monospace;font-size:10px;letter-spacing:1.8px;color:#C8FF6B;'
        'margin-bottom:6px;">ITEMS · 商品清单</div>'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">' + rows + '</table>'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:8px;">'
        + totals + '</table>'
    )


def send_order_confirmation_email(order, items, *, conn=None) -> dict:
    """订单支付成功后发送订单确认邮件（演示模式下打印控制台并记日志）。"""
    order = dict(order)
    order_no = str(order.get("order_no") or "")
    to_email = str(order.get("email") or "")
    subject = f"PurrFeeder 订单确认 · {order_no}"
    pay_name = order.get("payment_name") or order.get("pay_channel") or "在线支付"
    paid_at = order.get("paid_at") or order.get("created_at") or ""
    body_sections = [
        _block(
            _card(_kv_table([
                ("订单号", f'<span style="font-family:Consolas,Menlo,monospace;letter-spacing:1px;color:#C8FF6B;">{_esc(order_no)}</span>'),
                ("支付方式", _esc(pay_name)),
                ("支付时间", _esc(paid_at)),
            ]))
        ),
        _block(_order_items_card_html(order, items)),
        _block(
            _card(
                '<div style="font-family:Consolas,Menlo,monospace;font-size:10px;letter-spacing:1.8px;color:#C8FF6B;'
                'margin-bottom:6px;">SHIP TO · 收货信息</div>'
                '<div style="font-size:13.5px;line-height:1.9;color:#E7F0EA;font-weight:700;">'
                + _order_address_html(order)
                + f'<br><span style="color:#8EADA2;font-weight:400;">{_esc(to_email)}</span></div>'
            )
        ),
    ]
    html_body = _render_brand_email(
        doc_title="PurrFeeder 订单确认",
        preheader=f"订单 {order_no} 已支付成功，实付 {_fmt_money(order.get('total'))}。",
        brand_sub="智能宠物喂食器 · 订单通知",
        badge="ORDER CONFIRMED",
        eyebrow="ORDER CONFIRMATION",
        heading="订单已确认，感谢你的选择",
        intro="我们已收到你的付款，仓库会尽快为你打包发货。以下是本次订单的详细信息。",
        sections=body_sections,
        footer_note="包裹发出后，我们会再发一封发货通知邮件，把物流公司和单号告诉你。",
    )
    item_lines = []
    for it in items:
        it = dict(it)
        variant = f"（{it.get('variant')}）" if it.get("variant") else ""
        item_lines.append(
            f"- {it.get('name')}{variant} × {int(it.get('qty') or 0)}  {_fmt_money(float(it.get('price') or 0) * int(it.get('qty') or 0))}"
        )
    text_body = (
        "PurrFeeder 订单确认\n"
        f"订单号：{order_no}\n"
        f"支付方式：{pay_name}\n"
        f"支付时间：{paid_at}\n\n"
        "商品清单：\n" + "\n".join(item_lines) + "\n\n"
        f"实付合计：{_fmt_money(order.get('total'))}\n\n"
        f"收货信息：\n{order.get('name')} {order.get('phone')}\n{order.get('address')}\n"
        f"{order.get('city')}, {order.get('state')} {order.get('zip')}\n{order.get('country')}\n\n"
        "包裹发出后我们会再发一封发货通知邮件。\n"
    )
    return _send_brand_mail(
        to_email, subject, html_body, text_body,
        kind="order_confirm", conn=conn, ref_no=order_no,
    )


# ---------- 发货通知 ----------

def send_shipping_email(order, items, tracking_no: str, carrier: str, *, conn=None) -> dict:
    """后台首次发货（填写物流单号）后发送发货通知邮件。"""
    order = dict(order)
    order_no = str(order.get("order_no") or "")
    to_email = str(order.get("email") or "")
    tracking_no = str(tracking_no or "").strip()
    carrier = str(carrier or "").strip() or "承运商"
    subject = f"PurrFeeder 发货通知 · 订单 {order_no} 已发出"
    item_summary = "<br>".join(
        _esc(str(dict(it).get("name") or ""))
        + (f'<span style="color:#8EADA2;font-weight:400;">（{_esc(dict(it).get("variant"))}）</span>' if dict(it).get("variant") else "")
        + f'<span style="color:#87A99E;font-weight:400;"> × {int(dict(it).get("qty") or 0)}</span>'
        for it in items
    ) or "—"
    body_sections = [
        _block(
            _card(
                _highlight_box(tracking_no, "TRACKING NO. · 物流单号")
                + '<div style="margin-top:14px;text-align:center;">'
                + _pill(f"承运商：{carrier}")
                + '</div>'
            )
        ),
        _block(
            _card(_kv_table([
                ("订单号", f'<span style="font-family:Consolas,Menlo,monospace;letter-spacing:1px;color:#C8FF6B;">{_esc(order_no)}</span>'),
                ("物流公司", _esc(carrier)),
                ("物流单号", f'<span style="font-family:Consolas,Menlo,monospace;letter-spacing:1px;">{_esc(tracking_no)}</span>'),
                ("商品", item_summary),
            ]))
        ),
        _block(
            _card(
                '<div style="font-family:Consolas,Menlo,monospace;font-size:10px;letter-spacing:1.8px;color:#C8FF6B;'
                'margin-bottom:6px;">SHIP TO · 收货信息</div>'
                '<div style="font-size:13.5px;line-height:1.9;color:#E7F0EA;font-weight:700;">'
                + _order_address_html(order)
                + '</div>'
            )
        ),
    ]
    html_body = _render_brand_email(
        doc_title="PurrFeeder 发货通知",
        preheader=f"订单 {order_no} 已由 {carrier} 揽收，物流单号 {tracking_no}。",
        brand_sub="智能宠物喂食器 · 物流通知",
        badge="SHIPPED",
        eyebrow="SHIPPING NOTICE",
        heading="你的包裹已发出",
        intro=f"订单 {order_no} 已交给 {carrier}，包裹正在路上。可在「我的账户 · 订单」里随时查看配送进度。",
        sections=body_sections,
        footer_note="签收前请保持电话畅通；如物流信息长时间未更新，可回复客服邮件咨询。",
    )
    plain_items = "\n".join(
        f"- {dict(it).get('name')}{('（' + str(dict(it).get('variant')) + '）') if dict(it).get('variant') else ''} × {int(dict(it).get('qty') or 0)}"
        for it in items
    )
    text_body = (
        "PurrFeeder 发货通知\n"
        f"订单号：{order_no}\n"
        f"物流公司：{carrier}\n"
        f"物流单号：{tracking_no}\n\n"
        f"商品：\n{plain_items}\n\n"
        f"收货信息：\n{order.get('name')} {order.get('phone')}\n{order.get('address')}\n"
        f"{order.get('city')}, {order.get('state')} {order.get('zip')}\n{order.get('country')}\n"
    )
    return _send_brand_mail(
        to_email, subject, html_body, text_body,
        kind="shipping", conn=conn, ref_no=order_no,
    )


# ---------- 售后审核结果 ----------

def send_return_result_email(
    to_email: str,
    *,
    order_no: str,
    return_no: str,
    return_type: str,
    approved: bool,
    note: str,
    refund_total=None,
    conn=None,
) -> dict:
    """后台审核售后申请（通过 / 驳回）后发送审核结果邮件；通过时附寄回地址。"""
    to_email = str(to_email or "").strip()
    result_label = "已通过" if approved else "已驳回"
    subject = f"PurrFeeder 售后审核结果 · {return_no} {result_label}"
    sections = [
        _block(
            _card(_kv_table([
                ("申请单号", f'<span style="font-family:Consolas,Menlo,monospace;letter-spacing:1px;color:#C8FF6B;">{_esc(return_no)}</span>'),
                ("关联订单", _esc(order_no)),
                ("申请类型", _esc(return_type or "—")),
                ("审核结果", _pill(result_label, tone="lime" if approved else "amber")),
            ]))
        ),
        _block(
            _card(
                '<div style="font-family:Consolas,Menlo,monospace;font-size:10px;letter-spacing:1.8px;color:#C8FF6B;'
                'margin-bottom:8px;">REVIEW NOTE · 审核说明</div>'
                f'<div style="font-size:13.5px;line-height:1.9;color:#E7F0EA;">{_multiline_html(note or "—")}</div>'
            )
        ),
    ]
    if approved:
        sections.append(_block(
            _card(
                '<div style="font-family:Consolas,Menlo,monospace;font-size:10px;letter-spacing:1.8px;color:#C8FF6B;'
                'margin-bottom:8px;">RETURN ADDRESS · 寄回地址</div>'
                f'<div style="font-size:13.5px;line-height:1.9;color:#E7F0EA;font-weight:700;">{_multiline_html(RETURN_WAREHOUSE_ADDRESS)}</div>'
            )
        ))
        sections.append(_block(
            _card(
                '<div style="font-family:Consolas,Menlo,monospace;font-size:10px;letter-spacing:1.8px;color:#C8FF6B;'
                'margin-bottom:8px;">NEXT STEPS · 寄回步骤</div>'
                '<div style="font-size:13px;line-height:1.9;color:#A9C4BA;">'
                '1. 把商品与配件包装妥当，包裹内附纸条写明申请单号 '
                f'<strong style="color:#E7F0EA;">{_esc(return_no)}</strong> 与订单号 '
                f'<strong style="color:#E7F0EA;">{_esc(order_no)}</strong>；<br>'
                '2. 寄出后登录「我的账户 · 退换与保修」查看进度，或直接回复客服邮件告知寄回物流单号；<br>'
                '3. 仓库签收并验收后，退款会在 5–7 个工作日内按原支付方式退回。'
                '</div>'
            )
        ))
    html_body = _render_brand_email(
        doc_title="PurrFeeder 售后审核结果",
        preheader=f"售后申请 {return_no} 审核结果：{result_label}。",
        brand_sub="智能宠物喂食器 · 售后通知",
        badge="APPROVED" if approved else "REVIEWED",
        eyebrow="AFTER-SALES REVIEW",
        heading="你的售后申请已通过" if approved else "你的售后申请未通过",
        intro=(
            "客服已完成审核，请按下方寄回地址与步骤把商品寄回，我们收到并验收后会尽快为你处理退款。"
            if approved else
            "客服已完成审核，本次申请未能通过。具体原因见下方审核说明，如有疑问可回复客服邮件咨询。"
        ),
        sections=sections,
        footer_note="审核结果已同步显示在「我的账户 · 退换与保修」页面。",
    )
    lines = [
        "PurrFeeder 售后审核结果",
        f"申请单号：{return_no}",
        f"关联订单：{order_no}",
        f"申请类型：{return_type or '—'}",
        f"审核结果：{result_label}",
        f"审核说明：{note or '—'}",
    ]
    if approved:
        addr = RETURN_WAREHOUSE_ADDRESS.replace("\n", " ")
        lines += ["", f"寄回地址：{addr}", "退货请在包裹内附纸条写明申请单号与订单号；签收验收后 5–7 个工作日内原路退款。"]
    text_body = "\n".join(lines) + "\n"
    return _send_brand_mail(
        to_email, subject, html_body, text_body,
        kind="return_result", conn=conn, ref_no=return_no,
    )


# ---------- 订阅群发 ----------

def send_broadcast_email(to_email: str, subject: str, body: str, *, conn=None) -> dict:
    """后台「订阅群发」调用：向单个有效订阅邮箱发送品牌通知邮件。"""
    to_email = str(to_email or "").strip()
    subject = str(subject or "").strip()
    body = str(body or "").replace("\r\n", "\n").strip()
    paragraphs = [p.strip() for p in body.split("\n\n") if p.strip()]
    body_html = "".join(
        f'<p style="margin:0 0 12px 0;font-size:14px;line-height:1.9;color:#E7F0EA;">{_multiline_html(p)}</p>'
        for p in paragraphs
    ) or '<p style="margin:0;font-size:14px;line-height:1.9;color:#E7F0EA;">—</p>'
    sections = [
        _block(
            _card(
                '<div style="font-family:Consolas,Menlo,monospace;font-size:10px;letter-spacing:1.8px;color:#C8FF6B;'
                'margin-bottom:12px;">LETTER · 来自 PurrFeeder</div>' + body_html
            )
        )
    ]
    html_body = _render_brand_email(
        doc_title=f"PurrFeeder · {subject}",
        preheader=paragraphs[0][:90] if paragraphs else subject,
        brand_sub="智能宠物喂食器 · 订阅通知",
        badge="NEWSLETTER",
        eyebrow="PURRFEDER NEWS",
        heading=subject,
        intro="谢谢你订阅 PurrFeeder 的早鸟通知与邮件订阅，下面是我们想第一时间告诉你的消息。",
        sections=sections,
        footer_note="你收到这封邮件，是因为你订阅了 PurrFeeder 早鸟通知与邮件订阅。可登录「我的账户」随时关闭邮件订阅。",
    )
    text_body = (
        f"{subject}\n\n"
        "谢谢你订阅 PurrFeeder 的早鸟通知与邮件订阅。\n\n"
        f"{body}\n\n"
        "——\n"
        "你收到这封邮件，是因为你订阅了 PurrFeeder 早鸟通知与邮件订阅。可登录「我的账户」随时关闭邮件订阅。\n"
    )
    return _send_brand_mail(
        to_email, subject, html_body, text_body,
        kind="broadcast", conn=conn, ref_no="broadcast",
    )
