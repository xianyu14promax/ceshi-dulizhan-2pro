"""PurrFeeder 验证码邮件 HTML 模板（深色卡片 + 荧光绿渐变数字）。

设计方向：延续 PurrFeeder 品牌深墨绿卡片、青绿/荧光绿渐变；
中间 6 位验证码使用多线描边数字 PNG（CID 内嵌，渐变着色并带柔和荧光）。
所有样式均为内联，兼容 QQ / 163 / Outlook。
"""
from __future__ import annotations

import base64
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
LOGO_SVG_PATH = BASE_DIR / "static" / "images" / "logo.svg"


def _logo_svg_data_uri() -> str:
    """读取站点原始 SVG logo，编码成 data URI 供邮件客户端直接渲染矢量。"""
    try:
        raw = LOGO_SVG_PATH.read_bytes()
    except OSError:
        return ""
    return "data:image/svg+xml;base64," + base64.b64encode(raw).decode("ascii")


def _digit_cell(index: int, digit: str, cid: str) -> str:
    border = "" if index == 5 else "border-right:1px solid #1D3B32;"
    if cid:
        media = (
            f'<img class="code-img" src="cid:{cid}" width="50" height="75" '
            f'alt="{digit}" style="display:block;width:50px;height:75px;'
            'border:0;outline:none;margin:0 auto;">'
        )
    else:
        media = (
            '<div style="font-family:Consolas,Menlo,\'Courier New\',monospace;'
            'font-size:44px;line-height:75px;font-weight:800;color:#C8FF6B;">'
            f'{digit}</div>'
        )
    return (
        '<td class="code-cell" width="64" valign="middle" align="center" '
        f'style="width:64px;{border}padding:2px 0 4px 0;text-align:center;vertical-align:middle;">'
        '<div style="font-family:Consolas,Menlo,\'Courier New\',monospace;'
        'font-size:8px;line-height:1;letter-spacing:1.2px;color:#4F7C6E;'
        f'margin-bottom:5px;">0{index + 1}</div>{media}</td>'
    )


def render_code_email_html(code: str, logo_cid: str = "", digit_cids: list[str] | None = None) -> str:
    digits = [c for c in str(code) if c.isdigit()] or ["0"]
    digit_cids = list(digit_cids or [])
    cells = "".join(
        _digit_cell(i, digit, digit_cids[i] if i < len(digit_cids) else "")
        for i, digit in enumerate(digits[:6])
    )
    tpl = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="color-scheme" content="dark">
<meta name="supported-color-schemes" content="dark">
<title>PurrFeeder 验证码</title>
<style>
  @media only screen and (max-width: 480px) {
    .email-card { width: 100% !important; border-radius: 18px !important; }
    .email-pad { padding-left: 16px !important; padding-right: 16px !important; }
    .code-cell { width: 49px !important; }
    .code-img { width: 38px !important; height: 57px !important; }
    .hero-title { font-size: 24px !important; }
  }
</style>
</head>
<body style="margin:0;padding:0;background:#04120F;color:#F5F2E6;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',Arial,sans-serif;-webkit-text-size-adjust:100%;">
<div style="display:none;max-height:0;max-width:0;overflow:hidden;opacity:0;color:#04120F;">你的 PurrFeeder 验证码是 {{CODE}}，5 分钟内有效，仅可使用一次。</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#04120F" style="background:#04120F;margin:0;padding:0;">
  <tr>
    <td align="center" style="padding:32px 14px 34px 14px;">
      <table class="email-card" role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#0B1B17" style="width:100%;max-width:620px;background:#0B1B17;background-image:linear-gradient(145deg,#0D241D 0%,#091814 58%,#0E2A21 100%);border:1px solid #21473D;border-radius:24px;overflow:hidden;">
        <!-- 顶部渐变装饰条 -->
        <tr>
          <td height="4" bgcolor="#3FE0B0" style="height:4px;line-height:4px;font-size:0;background:#3FE0B0;background-image:linear-gradient(90deg,#1B6A5C 0%,#3FE0B0 48%,#C8FF6B 100%);">&nbsp;</td>
        </tr>
        <!-- Header -->
        <tr>
          <td class="email-pad" style="padding:24px 30px 0 30px;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
              <tr>
                <td align="left" valign="middle">
                  <table role="presentation" cellpadding="0" cellspacing="0" border="0">
                    <tr>
                      <td width="44" height="44" align="center" valign="middle" bgcolor="#DFF7EA" background="cid:{{LOGO_CID}}" style="width:44px;height:44px;border-radius:13px;background:#DFF7EA url(cid:{{LOGO_CID}}) no-repeat center;background-size:30px 30px;text-align:center;vertical-align:middle;">
                        <!--[if mso]>
                        <img src="cid:{{LOGO_CID}}" width="30" height="30" alt="PurrFeeder" style="display:block;width:30px;height:30px;border:0;outline:none;margin:0 auto;">
                        <![endif]-->
                        <!--[if !mso]><!-->
                        <img src="{{LOGO_SVG_DATA_URI}}" width="30" height="30" alt="PurrFeeder" style="display:block;width:30px;height:30px;border:0;outline:none;margin:0 auto;">
                        <!--<![endif]-->
                      </td>
                      <td style="padding-left:12px;vertical-align:middle;">
                        <div style="font-size:20px;line-height:1.2;font-weight:800;letter-spacing:-0.2px;color:#F7F4E8;">PurrFeeder</div>
                        <div style="margin-top:4px;font-size:10px;line-height:1.2;letter-spacing:1.5px;color:#87A99E;">智能宠物喂食器 · 安全验证</div>
                      </td>
                    </tr>
                  </table>
                </td>
                <td align="right" valign="middle">
                  <span style="display:inline-block;padding:6px 11px;border:1px solid #2C594D;border-radius:999px;font-family:Consolas,Menlo,'Courier New',monospace;font-size:9px;letter-spacing:1.4px;color:#C8FF6B;">EMAIL VERIFICATION</span>
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <!-- Hero -->
        <tr>
          <td class="email-pad" style="padding:28px 30px 0 30px;">
            <div style="font-family:Consolas,Menlo,'Courier New',monospace;font-size:10px;line-height:1.5;letter-spacing:2px;color:#C8FF6B;">— SECURITY CODE / 邮箱验证</div>
            <h1 class="hero-title" style="margin:10px 0 0 0;font-size:28px;line-height:1.3;font-weight:800;letter-spacing:-0.2px;color:#F7F4E8;">你的 PurrFeeder 验证码</h1>
            <p style="margin:10px 0 0 0;font-size:14px;line-height:1.8;color:#A9C4BA;">请将下面的 6 位验证码填入页面，完成邮箱验证。</p>
          </td>
        </tr>
        <!-- Code card -->
        <tr>
          <td class="email-pad" style="padding:22px 30px 0 30px;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#071511" style="background:#071511;background-image:radial-gradient(ellipse at 50% 42%,#102D25 0%,#071511 72%);border:1px solid #245246;border-radius:18px;">
              <tr>
                <td align="center" style="padding:10px 8px 6px 8px;">
                  <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin:0 auto;border-collapse:collapse;">
                    <tr>{{DIGIT_CELLS}}</tr>
                  </table>
                </td>
              </tr>
              <tr>
                <td style="border-top:1px solid #1B3A31;padding:8px 14px;">
                  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                    <tr>
                      <td align="left" style="font-family:Consolas,Menlo,'Courier New',monospace;font-size:9px;line-height:1.5;letter-spacing:1.3px;color:#7FA89A;">EXPIRES IN <strong style="color:#C8FF6B;font-weight:800;">05:00</strong> MIN</td>
                      <td align="right" style="font-family:Consolas,Menlo,'Courier New',monospace;font-size:9px;line-height:1.5;letter-spacing:1.3px;color:#7FA89A;">ONE-TIME USE</td>
                    </tr>
                  </table>
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <!-- Copyable code + note -->
        <tr>
          <td class="email-pad" style="padding:16px 30px 0 30px;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
              <tr>
                <td align="left" valign="middle">
                  <span style="font-size:13px;line-height:1.7;color:#8EADA2;">验证码为：</span><strong style="font-family:Consolas,Menlo,'Courier New',monospace;font-size:16px;letter-spacing:3px;color:#F7F4E8;">{{CODE}}</strong>
                </td>
                <td align="right" valign="middle">
                  <span style="display:inline-block;padding:5px 10px;border-radius:999px;background:#162E23;border:1px solid #365C41;font-size:11px;font-weight:700;color:#C8FF6B;">5 分钟内有效 · 仅可使用一次</span>
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <tr>
          <td class="email-pad" style="padding:14px 30px 0 30px;">
            <p style="margin:0;font-size:13px;line-height:1.8;color:#8EADA2;">请勿将验证码泄露给他人。如非本人操作，请忽略本邮件，你的账号仍然安全。</p>
          </td>
        </tr>
        <!-- Footer -->
        <tr>
          <td class="email-pad" style="padding:24px 30px 26px 30px;">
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
    return (tpl.replace("{{DIGIT_CELLS}}", cells)
               .replace("{{CODE}}", str(code))
               .replace("{{LOGO_CID}}", str(logo_cid))
               .replace("{{LOGO_SVG_DATA_URI}}", _logo_svg_data_uri()))
