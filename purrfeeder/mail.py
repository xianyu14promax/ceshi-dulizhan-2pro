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

import json
import os
import smtplib
from email.message import EmailMessage
from email.utils import make_msgid
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SMTP_CONFIG_PATH = BASE_DIR / "data" / "smtp_config.json"
LOGO_PATH = BASE_DIR / "static" / "images" / "logo.png"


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


def _render_code_email_html(code: str, logo_cid: str = "") -> str:
    """生成 PurrFeeder 品牌风格的 HTML 验证码邮件（全内联样式，兼容 QQ/163/Outlook）。"""
    digits = [c for c in str(code) if c.isdigit()] or ["0"]
    cell = (
        '<td width="48" height="60" align="center" valign="middle" '
        'style="width:48px;height:60px;background:#10241E;border:1px solid #2F5A4E;'
        'border-radius:12px;text-align:center;vertical-align:middle;'
        'font-family:Arial,Helvetica,sans-serif;font-size:32px;line-height:60px;'
        'font-weight:800;color:#F7F4E8;">{d}</td>'
    )
    gap = '<td width="8" style="width:8px;font-size:0;line-height:0;">&nbsp;</td>'
    cells = gap.join(cell.format(d=d) for d in digits)
    tpl = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="color-scheme" content="dark">
<meta name="supported-color-schemes" content="dark">
<title>PurrFeeder 验证码</title>
</head>
<body style="margin:0;padding:0;background:#06110F;color:#F5F2E6;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',Arial,sans-serif;">
<div style="display:none;max-height:0;max-width:0;overflow:hidden;opacity:0;color:#06110F;">你的 PurrFeeder 验证码是 {{CODE}}，5 分钟内有效。</div>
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
                        <div style="font-size:11px;letter-spacing:1.6px;color:#87A99E;margin-top:3px;">智能宠物喂食器 · 安全验证</div>
                      </td>
                    </tr>
                  </table>
                </td>
                <td align="right" valign="middle">
                  <span style="display:inline-block;padding:6px 11px;border:1px solid #2C594D;border-radius:999px;font-family:Consolas,Menlo,monospace;font-size:10px;letter-spacing:1.4px;color:#C8FF6B;">EMAIL VERIFICATION</span>
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <tr>
          <td style="padding:30px 30px 8px 30px;">
            <div style="font-family:Consolas,Menlo,monospace;font-size:11px;letter-spacing:2px;color:#C8FF6B;margin-bottom:10px;">SECURITY CODE</div>
            <h1 style="margin:0;font-size:28px;line-height:1.3;font-weight:800;color:#F7F4E8;">你的 PurrFeeder 验证码</h1>
            <p style="margin:12px 0 0 0;font-size:14px;line-height:1.8;color:#A9C4BA;">请将下面的 6 位验证码填入页面，完成邮箱验证。</p>
          </td>
        </tr>
        <tr>
          <td style="padding:22px 30px 0 30px;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" style="background:#0E221C;border:1px solid #21473D;border-radius:18px;padding:18px 20px;">
              <tr>
                <td style="padding:18px 20px;">
                  <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin:0 auto;">
                    <tr>{{CODE_CELLS}}</tr>
                  </table>
                  <div style="margin-top:16px;text-align:center;">
                    <span style="display:inline-block;padding:7px 12px;border-radius:999px;background:#162E23;border:1px solid #365C41;font-size:12px;font-weight:700;color:#C8FF6B;">5 分钟内有效 · 仅可使用一次</span>
                  </div>
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <tr>
          <td style="padding:20px 30px 0 30px;">
            <p style="margin:0;font-size:13px;line-height:1.8;color:#8EADA2;">验证码为：<strong style="color:#D9E8E1;letter-spacing:2px;">{{CODE}}</strong></p>
            <p style="margin:8px 0 0 0;font-size:13px;line-height:1.8;color:#8EADA2;">请勿将验证码泄露给他人。如非本人操作，请忽略本邮件，你的账号仍然安全。</p>
          </td>
        </tr>
        <tr>
          <td style="padding:24px 30px 26px 30px;">
            <div style="border-top:1px solid #1C3A31;padding-top:18px;">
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
    return (tpl.replace("{{CODE_CELLS}}", cells)
               .replace("{{CODE}}", str(code))
               .replace("{{LOGO_CID}}", str(logo_cid)))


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
    msg = EmailMessage()
    msg["Subject"] = "PurrFeeder 验证码"
    msg["From"] = cfg["from"]
    msg["To"] = to_email
    msg.set_content(
        f"您的 PurrFeeder 验证码是：{code}\n\n"
        "验证码 5 分钟内有效，请勿泄露给他人。\n"
        "如非本人操作，请忽略本邮件。\n"
    )
    logo_cid_raw = make_msgid(domain="purrfeeder.local")
    logo_cid = logo_cid_raw.strip("<>")
    msg.add_alternative(_render_code_email_html(code, logo_cid), subtype="html")
    # 把站点真实 logo 作为内嵌附件（CID）发送，避免邮箱拦截外链图片
    try:
        logo_bytes = LOGO_PATH.read_bytes()
        html_part = msg.get_body(preferencelist=("html",))
        if html_part is not None:
            html_part.add_related(logo_bytes, "image", "png", cid=logo_cid_raw)
    except OSError:
        pass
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