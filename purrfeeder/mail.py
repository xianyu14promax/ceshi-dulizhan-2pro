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
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SMTP_CONFIG_PATH = BASE_DIR / "data" / "smtp_config.json"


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