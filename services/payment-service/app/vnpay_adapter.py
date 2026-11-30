import hashlib
import hmac
import urllib.parse
from datetime import datetime, timedelta, timezone
from app.config import get_settings

VN_TZ = timezone(timedelta(hours=7))


def normalize_ip(client_ip: str | None) -> str:
    if not client_ip or ":" in client_ip:
        return "127.0.0.1"
    return client_ip.split(",")[0].strip() or "127.0.0.1"


def build_vnpay_payment_url(txn_ref: str, amount: int, order_code: str, client_ip: str | None) -> str:
    settings = get_settings()
    now_vn = datetime.now(VN_TZ)
    expire_vn = now_vn + timedelta(minutes=15)

    params = {
        "vnp_Version": "2.1.0",
        "vnp_Command": "pay",
        "vnp_TmnCode": settings.vnpay_tmn_code,
        "vnp_Amount": str(amount * 100),
        "vnp_CurrCode": "VND",
        "vnp_TxnRef": txn_ref,
        "vnp_OrderInfo": f"Thanh toan don hang {order_code}",
        "vnp_OrderType": "other",
        "vnp_Locale": "vn",
        "vnp_ReturnUrl": settings.vnpay_return_url,
        "vnp_IpAddr": normalize_ip(client_ip),
        "vnp_CreateDate": now_vn.strftime("%Y%m%d%H%M%S"),
        "vnp_ExpireDate": expire_vn.strftime("%Y%m%d%H%M%S"),
    }

    sorted_items = sorted(params.items(), key=lambda x: x[0])
    query_string = "&".join(f"{k}={urllib.parse.quote_plus(str(v))}" for k, v in sorted_items)
    secure_hash = hmac.new(
        settings.vnpay_hash_secret.encode("utf-8"),
        query_string.encode("utf-8"),
        hashlib.sha512,
    ).hexdigest()
    return f"{settings.vnpay_payment_url}?{query_string}&vnp_SecureHash={secure_hash}"


def verify_vnpay_signature(query_params: dict[str, str]) -> bool:
    settings = get_settings()
    received_hash = query_params.get("vnp_SecureHash", "")
    if not settings.vnpay_configured or not received_hash:
        return False

    filtered = {
        k: v
        for k, v in query_params.items()
        if k.startswith("vnp_") and k not in {"vnp_SecureHash", "vnp_SecureHashType"} and v is not None and v != ""
    }
    sorted_items = sorted(filtered.items(), key=lambda x: x[0])
    hash_data = "&".join(f"{k}={urllib.parse.quote_plus(str(v))}" for k, v in sorted_items)
    expected_hash = hmac.new(
        settings.vnpay_hash_secret.encode("utf-8"),
        hash_data.encode("utf-8"),
        hashlib.sha512,
    ).hexdigest()
    return hmac.compare_digest(expected_hash.lower(), received_hash.lower())
