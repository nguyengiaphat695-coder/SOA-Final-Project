"""Mail bodies. P6-02 covers only the two account mails (EMAIL_VERIFICATION, PASSWORD_RESET); order mails come in P6-04+.

BR-NTF-10: no password, full address or phone number in any mail.
"""
import hashlib
import html
from email.message import EmailMessage
from email.utils import formataddr, formatdate

SUPPORTED = {"EMAIL_VERIFICATION", "PASSWORD_RESET"}
TOKEN_TYPES = {"EMAIL_VERIFICATION", "PASSWORD_RESET"}


def message_id(event_key: str, from_addr: str) -> str:
    """Fixed per event_key (BR-NTF-09): a re-send after a crash carries the same Message-ID."""
    domain = from_addr.rsplit("@", 1)[-1] if "@" in from_addr else "bookstore3p.local"
    return f"<{hashlib.sha256(event_key.encode()).hexdigest()[:40]}@{domain}>"


def _content(ntf_type: str, name: str, link: str, data: dict) -> tuple[str, str, str]:
    minutes = int(data.get("expires_in_minutes") or 0)
    if ntf_type == "EMAIL_VERIFICATION":
        subject = "BookStore3P - Xác minh địa chỉ email"
        intro = "Cảm ơn bạn đã đăng ký tài khoản BookStore3P. Bấm nút bên dưới để xác minh email của bạn."
        action = "Xác minh email"
        validity = f"Liên kết có hiệu lực trong {minutes // 60} giờ và chỉ dùng được một lần." if minutes else ""
        ignore = "Nếu bạn không đăng ký tài khoản, hãy bỏ qua thư này."
    else:
        subject = "BookStore3P - Đặt lại mật khẩu"
        intro = "Chúng tôi nhận được yêu cầu đặt lại mật khẩu cho tài khoản BookStore3P của bạn."
        action = "Đặt lại mật khẩu"
        validity = f"Liên kết có hiệu lực trong {minutes} phút và chỉ dùng được một lần." if minutes else ""
        ignore = "Nếu bạn không yêu cầu, hãy bỏ qua thư này; mật khẩu hiện tại vẫn giữ nguyên."
    greeting = f"Xin chào {name}," if name else "Xin chào,"
    text = f"{greeting}\n\n{intro}\n\n{action}: {link}\n\n{validity}\n{ignore}\n\nBookStore3P"
    h = html.escape
    body = (f"<p>{h(greeting)}</p><p>{h(intro)}</p>"
            f'<p><a href="{h(link, quote=True)}" style="padding:10px 16px;background:#0f766e;color:#fff;'
            f'text-decoration:none;border-radius:6px">{h(action)}</a></p>'
            f"<p>{h(validity)}<br>{h(ignore)}</p><p>BookStore3P</p>")
    return subject, text, body


def build_message(*, ntf_type: str, event_key: str, recipient_email: str, recipient_name: str | None, secret_link: str | None,
                  template_data: dict | None, from_addr: str, from_name: str) -> EmailMessage:
    if ntf_type not in SUPPORTED:
        raise ValueError(f"unsupported type {ntf_type}")
    subject, text, body = _content(ntf_type, recipient_name or "", secret_link or "", template_data or {})
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((from_name, from_addr))
    msg["To"] = formataddr((recipient_name or "", recipient_email))
    msg["Date"] = formatdate(localtime=False, usegmt=True)
    msg["Message-ID"] = message_id(event_key, from_addr)
    msg["Auto-Submitted"] = "auto-generated"
    msg.set_content(text)
    msg.add_alternative(body, subtype="html")
    return msg
