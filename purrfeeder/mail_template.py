"""PurrFeeder 验证码邮件 HTML 模板（编辑部/平面设计风格）。

设计目标：像一张版式克制的黑白印刷品，而不是常见的彩色卡片模板。
- 暖纸色底 + 细黑线框 + 衬线大标题
- 6 位验证码使用多线描边数字 PNG（CID 内嵌，不依赖外链图片）
- 同时保留可直接复制/选中的纯文本验证码
所有样式均为内联，兼容 QQ / 163 / Outlook。
"""
from __future__ import annotations


def _digit_cell(index: int, digit: str, cid: str) -> str:
    border = "" if index == 5 else "border-right:1px solid #D8D2C3;"
    if cid:
        media = (
            f'<img class="code-img" src="cid:{cid}" width="50" height="75" '
            f'alt="{digit}" style="display:block;width:50px;height:75px;'
            'border:0;outline:none;margin:0 auto;">'
        )
    else:
        media = (
            '<div style="font-family:Georgia,\'Times New Roman\',serif;'
            'font-size:44px;line-height:75px;font-weight:700;color:#141414;">'
            f'{digit}</div>'
        )
    return (
        '<td class="code-cell" width="64" valign="middle" align="center" '
        f'style="width:64px;{border}padding:7px 0 5px 0;text-align:center;vertical-align:middle;">'
        '<div style="font-family:Consolas,Monaco,\'Courier New\',monospace;'
        'font-size:9px;line-height:1;color:#8B8578;letter-spacing:1px;'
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
<meta name="color-scheme" content="light">
<meta name="supported-color-schemes" content="light">
<title>PurrFeeder 验证码</title>
<style>
  @media only screen and (max-width: 480px) {
    .email-card { width: 100% !important; }
    .email-pad { padding-left: 16px !important; padding-right: 16px !important; }
    .hero-title { font-size: 30px !important; line-height: 1.14 !important; }
    .code-cell { width: 48px !important; }
    .code-img { width: 36px !important; height: 54px !important; }
    .hide-mobile { display: none !important; }
  }
</style>
</head>
<body style="margin:0;padding:0;background:#E9E4D6;color:#141414;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',Arial,sans-serif;-webkit-text-size-adjust:100%;">
<div style="display:none;max-height:0;max-width:0;overflow:hidden;opacity:0;color:#E9E4D6;">你的 PurrFeeder 验证码是 {{CODE}}，5 分钟内有效，仅可使用一次。</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#E9E4D6" style="background:#E9E4D6;margin:0;padding:0;">
  <tr>
    <td align="center" style="padding:28px 12px 34px 12px;">
      <table class="email-card" role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#F4F0E4" style="width:100%;max-width:640px;background:#F4F0E4;border:1px solid #161616;">
        <!-- Header -->
        <tr>
          <td class="email-pad" style="padding:20px 26px 16px 26px;border-bottom:1px solid #161616;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
              <tr>
                <td align="left" valign="middle">
                  <table role="presentation" cellpadding="0" cellspacing="0" border="0">
                    <tr>
                      <td width="38" height="38" align="center" valign="middle" bgcolor="#DFF7EA" style="width:38px;height:38px;background:#DFF7EA;border:1px solid #161616;text-align:center;vertical-align:middle;">
                        <img src="cid:{{LOGO_CID}}" width="24" height="25" alt="PurrFeeder" style="display:block;width:24px;height:25px;border:0;outline:none;margin:0 auto;">
                      </td>
                      <td style="padding-left:10px;vertical-align:middle;">
                        <div style="font-size:17px;line-height:1.1;font-weight:800;letter-spacing:-0.2px;color:#141414;">PurrFeeder</div>
                        <div style="margin-top:4px;font-family:Consolas,Monaco,'Courier New',monospace;font-size:8px;line-height:1;letter-spacing:1.5px;color:#5B5B53;">SMART PET FEEDER</div>
                      </td>
                    </tr>
                  </table>
                </td>
                <td align="right" valign="middle" style="font-family:Consolas,Monaco,'Courier New',monospace;font-size:9px;line-height:1.7;letter-spacing:1.5px;color:#161616;text-align:right;">
                  SECURITY MAIL<br><span style="color:#777266;">NO. 01 / 2026</span>
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <!-- Hero -->
        <tr>
          <td class="email-pad" style="padding:28px 26px 0 26px;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
              <tr>
                <td valign="top" align="left">
                  <div style="font-family:Consolas,Monaco,'Courier New',monospace;font-size:10px;line-height:1.5;letter-spacing:2px;color:#5C5C54;">— EMAIL VERIFICATION / 邮箱验证</div>
                  <div class="hero-title" style="margin-top:11px;font-family:Georgia,'Songti SC','STSong','SimSun',serif;font-size:40px;line-height:1.12;font-weight:700;letter-spacing:-0.8px;color:#141414;">你的验证码<br><span style="font-style:italic;font-weight:400;letter-spacing:-0.4px;">six digits, one step.</span></div>
                </td>
                <td width="96" valign="top" align="right" class="hide-mobile" style="width:96px;padding-left:12px;font-family:Consolas,Monaco,'Courier New',monospace;font-size:9px;line-height:1.9;letter-spacing:1.3px;color:#7A766B;text-align:right;">
                  ISSUED<br>FOR<br><span style="color:#161616;">PURR<br>FEEDER</span>
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <!-- Code box -->
        <tr>
          <td class="email-pad" style="padding:22px 26px 0 26px;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#FCFAF4" style="background:#FCFAF4;border:1px solid #161616;">
              <tr>
                <td align="center" style="padding:10px 6px 6px 6px;">
                  <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin:0 auto;border-collapse:collapse;">
                    <tr>{{DIGIT_CELLS}}</tr>
                  </table>
                </td>
              </tr>
              <tr>
                <td style="border-top:1px solid #161616;padding:8px 12px;">
                  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                    <tr>
                      <td align="left" style="font-family:Consolas,Monaco,'Courier New',monospace;font-size:9px;line-height:1.5;letter-spacing:1.3px;color:#161616;">EXPIRES IN <strong style="font-weight:800;">05:00</strong> MIN</td>
                      <td align="right" style="font-family:Consolas,Monaco,'Courier New',monospace;font-size:9px;line-height:1.5;letter-spacing:1.3px;color:#161616;">ONE-TIME USE</td>
                    </tr>
                  </table>
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <!-- Copyable text code -->
        <tr>
          <td class="email-pad" style="padding:15px 26px 0 26px;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
              <tr>
                <td align="left" valign="bottom">
                  <div style="font-family:Consolas,Monaco,'Courier New',monospace;font-size:9px;line-height:1.4;letter-spacing:1.4px;color:#7A766B;">TEXT CODE · 可直接复制</div>
                  <div style="margin-top:4px;font-family:Consolas,Monaco,'Courier New',monospace;font-size:22px;line-height:1.3;font-weight:700;letter-spacing:6px;color:#141414;">{{CODE}}</div>
                </td>
                <td align="right" valign="bottom" style="font-size:12px;line-height:1.7;color:#55554E;text-align:right;">请在页面中输入<br>以上验证码</td>
              </tr>
            </table>
          </td>
        </tr>
        <!-- Body copy -->
        <tr>
          <td class="email-pad" style="padding:18px 26px 0 26px;">
            <p style="margin:0;font-size:14px;line-height:1.9;color:#2B2B26;">验证码 <strong>5 分钟内有效</strong>，仅可使用一次。请勿将验证码转发或泄露给他人。</p>
          </td>
        </tr>
        <!-- Note -->
        <tr>
          <td class="email-pad" style="padding:20px 26px 0 26px;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
              <tr>
                <td width="64%" valign="top" align="left" style="border-top:1px solid #161616;padding-top:10px;font-size:12px;line-height:1.8;color:#55554E;">
                  <strong style="font-family:Consolas,Monaco,'Courier New',monospace;font-size:9px;letter-spacing:1.3px;color:#161616;">DIDN'T REQUEST THIS?</strong><br>如非本人操作，请忽略本邮件，你的账号仍然安全。
                </td>
                <td width="36%" valign="top" align="right" style="border-top:1px solid #161616;padding-top:10px;font-family:Consolas,Monaco,'Courier New',monospace;font-size:9px;line-height:1.8;letter-spacing:1.2px;color:#6C685E;text-align:right;">
                  DO NOT SHARE<br>THIS CODE<br>WITH ANYONE.
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <!-- Footer -->
        <tr>
          <td class="email-pad" style="padding:24px 26px 22px 26px;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
              <tr>
                <td align="left" valign="bottom" style="border-top:1px solid #161616;padding-top:12px;font-family:Consolas,Monaco,'Courier New',monospace;font-size:9px;line-height:1.8;letter-spacing:1.1px;color:#55554E;">
                  PURRFEDER — SMART PET FEEDER<br><span style="letter-spacing:0.4px;font-family:-apple-system,'PingFang SC','Microsoft YaHei',sans-serif;font-size:11px;">此邮件由系统自动发送，请勿直接回复。</span>
                </td>
                <td align="right" valign="bottom" style="border-top:1px solid #161616;padding-top:12px;font-family:Consolas,Monaco,'Courier New',monospace;font-size:9px;line-height:1.8;letter-spacing:1.4px;color:#6C685E;text-align:right;">
                  © 2026<br>SECURITY
                </td>
              </tr>
            </table>
          </td>
        </tr>
      </table>
      <div style="margin-top:14px;font-family:Consolas,Monaco,'Courier New',monospace;font-size:9px;letter-spacing:1.5px;color:#8B8578;">PURRFEDER / TRANSACTIONAL MAIL — DESIGNED TO BE READ, NOT SKIPPED.</div>
    </td>
  </tr>
</table>
</body>
</html>"""
    return (tpl.replace("{{DIGIT_CELLS}}", cells)
               .replace("{{CODE}}", str(code))
               .replace("{{LOGO_CID}}", str(logo_cid)))
