"""Mail bodies. P6-02: account mails (EMAIL_VERIFICATION, PASSWORD_RESET). P6-04: ORDER_PLACED, ORDER_CANCELLED.
P6-05 adds PAYMENT_CONFIRMED and REFUND_REQUESTED.

BR-NTF-10: no password, full address or phone number in any mail.
"""
import hashlib
import html
from email.message import EmailMessage
from email.utils import formataddr, formatdate

SUPPORTED = {"EMAIL_VERIFICATION", "PASSWORD_RESET", "ORDER_PLACED", "ORDER_CANCELLED",
             "PAYMENT_CONFIRMED", "REFUND_REQUESTED", "SHIPMENT_HANDED_OVER", "REFUND_COMPLETED"}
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


STATUS_VI = {"CONFIRMED": "Đã xác nhận", "PENDING_PAYMENT": "Chờ thanh toán", "CANCELLED": "Đã hủy"}


def _vnd(amount) -> str:
    try:
        return f"{int(amount):,}".replace(",", ".") + " ₫"
    except (TypeError, ValueError):
        return "—"


def _order_content(ntf_type: str, name: str, data: dict) -> tuple[str, str, str]:
    """BR-NTF-10: order code, recipient name, total, status, link to the order page. No address, phone or card data."""
    code, url = str(data.get("order_code", "")), str(data.get("order_url", ""))
    status = STATUS_VI.get(str(data.get("status", "")), str(data.get("status", "")))
    if ntf_type == "ORDER_PLACED":
        subject = f"BookStore3P - Đã nhận đơn hàng {code}"
        intro = f"Cảm ơn bạn đã đặt hàng. Đơn {code} đã được ghi nhận với trạng thái: {status}."
        extra = ("Đơn thanh toán khi nhận hàng (COD): bạn trả tiền cho người giao hàng." if data.get("payment_method") == "COD"
                 else "Vui lòng hoàn tất thanh toán trong thời hạn để giữ đơn.")
    elif ntf_type == "PAYMENT_CONFIRMED":
        subject = f"BookStore3P - Đã xác nhận thanh toán đơn {code}"
        intro = f"BookStore3P đã xác nhận thanh toán VNPay cho đơn {code}."
        extra = ""
    elif ntf_type == "REFUND_REQUESTED":
        subject = f"BookStore3P - Yêu cầu hoàn tiền cho đơn {code}"
        intro = f"BookStore3P đã ghi nhận yêu cầu hoàn tiền (mô phỏng) cho đơn {code}."
        extra = "Yêu cầu này chưa chuyển tiền."
    elif ntf_type == "REFUND_COMPLETED":
        subject = f"BookStore3P - Đã ghi nhận hoàn tiền mô phỏng cho đơn {code}"
        intro = f"Yêu cầu hoàn tiền cho đơn {code} đã hoàn tất trong hệ thống demo."
        extra = "Thao tác mô phỏng. Không có giao dịch chuyển tiền."
    elif ntf_type == "SHIPMENT_HANDED_OVER":
        subject = f"BookStore3P - Đã bàn giao đơn hàng {code}"
        intro = f"Đơn {code} đã được bàn giao để giao hàng mô phỏng."
        extra = "Bạn có thể theo dõi hành trình trong chi tiết đơn hàng."
    else:
        subject = f"BookStore3P - Đơn hàng {code} đã hủy"
        intro = f"Đơn {code} đã được hủy."
        extra = "Nếu đơn đã thanh toán, khoản tiền sẽ được hoàn theo chính sách hoàn tiền của cửa hàng."
    greeting = f"Xin chào {name}," if name else "Xin chào,"
    total = _vnd(data.get("total"))
    amount_label = "Số tiền hoàn" if ntf_type.startswith("REFUND_") else "Tổng tiền"
    text = f"{greeting}\n\n{intro}\n{amount_label}: {total}\n{extra}\n\nXem đơn: {url}\n\nBookStore3P"
    h = html.escape
    body = (f"<p>{h(greeting)}</p><p>{h(intro)}</p><p>{amount_label}: <b>{h(total)}</b></p><p>{h(extra)}</p>"
            f'<p><a href="{h(url, quote=True)}">Xem chi tiết đơn hàng</a></p><p>BookStore3P</p>')
    return subject, text, body


def build_message(*, ntf_type: str, event_key: str, recipient_email: str, recipient_name: str | None, secret_link: str | None,
                  template_data: dict | None, from_addr: str, from_name: str) -> EmailMessage:
    if ntf_type not in SUPPORTED:
        raise ValueError(f"unsupported type {ntf_type}")
    if ntf_type in TOKEN_TYPES:
        subject, text, body = _content(ntf_type, recipient_name or "", secret_link or "", template_data or {})
    else:
        subject, text, body = _order_content(ntf_type, recipient_name or "", template_data or {})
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
