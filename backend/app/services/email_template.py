"""Small transactional multipart content: no tracking, images or login links."""
import re


def verification_content(code: str) -> tuple[str, str, str]:
    if not re.fullmatch(r'[0-9]{6}', code):
        raise ValueError('Expected a six digit code')
    subject = 'USTradingAgents 登录验证码 / Sign-in code'
    text = (
        f'USTradingAgents\n\n登录验证码 / Sign-in code: {code}\n\n'
        '验证码在请求后 10 分钟内有效，仅可使用一次。请勿向他人透露。\n'
        'Valid for 10 minutes after your request, for one sign-in only. Do not share this code.\n\n'
        '如果不是你发起的请求，请忽略此邮件。\n'
        'If you did not request this code, you can ignore this email.\n'
    )
    html = f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head>
<body style="margin:0;background:#f4f6f8;color:#17212b;font-family:Arial,sans-serif">
<main style="max-width:520px;margin:24px auto;padding:28px;background:#fff">
<h1 style="font-size:22px">USTradingAgents</h1>
<p>登录验证码 / Sign-in code</p>
<p style="font-size:32px;letter-spacing:6px;font-weight:bold">{code}</p>
<p>验证码在请求后 10 分钟内有效，仅可使用一次。请勿向他人透露。</p>
<p>Valid for 10 minutes after your request, for one sign-in only. Do not share this code.</p>
<p>如果不是你发起的请求，请忽略此邮件。<br>If you did not request this code, you can ignore this email.</p>
</main></body></html>'''
    return subject, text, html
