"""VNPay Sandbox wire formats. PAY/IPN and QueryDR have different canonical forms."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import StrEnum
import hmac
from ipaddress import IPv4Address
import re
from urllib.parse import parse_qsl, urlencode
from uuid import uuid4

VN_TZ = timezone(timedelta(hours=7))
PAY_URL = "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
PAY_URLS = frozenset({PAY_URL, "https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html"})
QUERY_URL = "https://sandbox.vnpayment.vn/merchant_webapi/api/transaction"
TEST_QUERY_URL = "http://vnpay-query-mock:8010/querydr"
FAILURE_CODES = frozenset({"09", "10", "11", "12", "13", "24", "51", "65", "75", "79", "99"})
QUERY_REQUEST = (
    "RequestId", "Version", "Command", "TmnCode", "TxnRef", "TransactionDate", "CreateDate", "IpAddr", "OrderInfo",
)
QUERY_RESPONSE = (
    "ResponseId", "Command", "ResponseCode", "Message", "TmnCode", "TxnRef", "Amount", "BankCode", "PayDate",
    "TransactionNo", "TransactionType", "TransactionStatus", "OrderInfo", "PromotionCode", "PromotionAmount",
)


class Result(StrEnum):
    PAID = "PAID"
    FAILED = "FAILED"
    UNCERTAIN = "UNCERTAIN"
    EXPIRED = "EXPIRED"
    INVALID = "INVALID"
    NOT_FINAL = "NOT_FINAL"
    NO_RESULT = "NO_RESULT"


@dataclass(frozen=True)
class Decision:
    result: Result
    transaction_no: str | None = None
    paid_at: datetime | None = None
    flag: str | None = None


def sign(text: str, secret: str) -> str:
    return hmac.digest(secret.encode("utf-8"), text.encode("utf-8"), "sha512").hex()


def verify(text: str, signature: str, secret: str) -> bool:
    return (bool(secret) and bool(re.fullmatch(r"[a-fA-F0-9]{128}", signature))
            and hmac.compare_digest(sign(text, secret), signature.lower()))


def pay_canonical(params: dict[str, str]) -> str:
    return urlencode([(key, value) for key, value in sorted(params.items())
                      if key.startswith("vnp_") and key not in {"vnp_SecureHash", "vnp_SecureHashType"} and value])


def parse_callback(query: bytes) -> dict[str, str]:
    pairs = parse_qsl(query.decode("ascii"), keep_blank_values=True, errors="strict", max_num_fields=64)
    params = dict(pairs)
    if len(params) != len(pairs):
        raise ValueError("DUPLICATE_PARAMETER")
    return params


def date_string(value: datetime) -> str:
    return value.astimezone(VN_TZ).strftime("%Y%m%d%H%M%S")


def pay_date(value: str, created_at: datetime, received_at: datetime) -> datetime | None:
    if not re.fullmatch(r"[0-9]{14}", value):
        return None
    try:
        date = datetime.strptime(value, "%Y%m%d%H%M%S").replace(tzinfo=VN_TZ)
    except ValueError:
        return None
    return date if created_at - timedelta(minutes=5) <= date <= received_at + timedelta(minutes=5) else None


def transaction_number(value: str) -> str | None:
    if re.fullmatch(r"[0-9]{1,20}", value):
        return value.lstrip("0") or None
    return None


def amount_matches(value: str, amount: int) -> bool:
    return bool(re.fullmatch(r"[0-9]{1,12}", value)) and int(value) == amount * 100


def client_ipv4(value: str) -> str:
    try:
        return str(IPv4Address(value))
    except ValueError:
        return "127.0.0.1"


def order_info(order_code: str) -> str:
    return "Thanh toan don hang " + re.sub(r"[^A-Za-z0-9 ]", " ", order_code)


def payment_url(settings, txn_ref: str, amount: int, order_code: str, ip: str,
                created: datetime, expires: datetime) -> str:
    params = {
        "vnp_Version": "2.1.0", "vnp_Command": "pay", "vnp_TmnCode": settings.vnpay_tmn_code,
        "vnp_Amount": str(amount * 100), "vnp_TxnRef": txn_ref, "vnp_OrderInfo": order_info(order_code),
        "vnp_CurrCode": "VND", "vnp_OrderType": "other", "vnp_Locale": "vn",
        "vnp_ReturnUrl": settings.vnpay_return_url, "vnp_IpAddr": client_ipv4(ip),
        "vnp_CreateDate": date_string(created), "vnp_ExpireDate": date_string(expires),
    }
    canonical = pay_canonical(params)
    return f"{settings.vnpay_payment_url}?{canonical}&vnp_SecureHash={sign(canonical, settings.vnpay_hash_secret)}"


def paid_decision(params: dict[str, str], created_at: datetime, received_at: datetime) -> Decision:
    number = transaction_number(params.get("vnp_TransactionNo", ""))
    paid_at = pay_date(params.get("vnp_PayDate", ""), created_at, received_at)
    return Decision(Result.PAID, number, paid_at) if number and paid_at else Decision(Result.INVALID)


def classify_ipn(params: dict[str, str], created_at: datetime, received_at: datetime) -> Decision:
    code, status = params["vnp_ResponseCode"], params["vnp_TransactionStatus"]
    if "07" in (code, status) or (code == "00") != (status == "00") or status in {"05", "06", "09"}:
        return Decision(Result.UNCERTAIN)
    if code == status == "00":
        return paid_decision(params, created_at, received_at)
    if code not in FAILURE_CODES:
        return Decision(Result.INVALID)
    if status == "01":
        return Decision(Result.NOT_FINAL)
    if status == "04":
        return Decision(Result.FAILED, flag="CUSTOMER_CARE")
    if status == "02":
        return Decision(Result.FAILED)
    return Decision(Result.INVALID)


def query_canonical(params: dict[str, str], fields: tuple[str, ...]) -> str:
    return "|".join(params.get("vnp_" + field, "") for field in fields)


def query_request(settings, attempt, now: datetime) -> dict[str, str]:
    params = {
        "vnp_RequestId": uuid4().hex, "vnp_Version": "2.1.0", "vnp_Command": "querydr",
        "vnp_TmnCode": settings.vnpay_tmn_code, "vnp_TxnRef": attempt["txn_ref"],
        "vnp_TransactionDate": attempt["vnp_create_date"], "vnp_CreateDate": date_string(now),
        "vnp_IpAddr": str(settings.vnpay_querydr_ip_addr), "vnp_OrderInfo": order_info(attempt["order_code"]),
    }
    params["vnp_SecureHash"] = sign(query_canonical(params, QUERY_REQUEST), settings.vnpay_hash_secret)
    return params


def decode_query_response(text: str) -> dict[str, str]:
    import json

    def read_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result or type(value) not in (str, int, type(None)):
                raise ValueError("INVALID_QUERY_RESPONSE")
            result[key] = "" if value is None else str(value)
        return result

    parsed = json.loads(text, object_pairs_hook=read_object)
    if not isinstance(parsed, dict):
        raise ValueError("INVALID_QUERY_RESPONSE")
    return parsed


def verify_query_response(params: dict[str, str], secret: str) -> bool:
    if any("|" in params.get("vnp_" + field, "") for field in QUERY_RESPONSE):
        return False
    return verify(query_canonical(params, QUERY_RESPONSE), params.get("vnp_SecureHash", ""), secret)


def classify_query(params: dict[str, str], attempt, now: datetime) -> Decision:
    """Caller has established trust, signature and binding to the requested attempt."""
    code = params.get("vnp_ResponseCode")
    status = params.get("vnp_TransactionStatus")
    if code == "91" or (code == "00" and status == "01"):
        return Decision(Result.EXPIRED if now >= attempt["expires_at"] else Result.NOT_FINAL)
    if code != "00":
        return Decision(Result.NO_RESULT)
    if status == "00":
        return paid_decision(params, attempt["created_at"], now)
    if status == "02":
        return Decision(Result.FAILED)
    if status == "04":
        return Decision(Result.FAILED, flag="CUSTOMER_CARE")
    if status in {"05", "06", "07", "09"}:
        return Decision(Result.UNCERTAIN)
    return Decision(Result.NO_RESULT)
