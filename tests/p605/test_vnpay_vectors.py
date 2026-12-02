from datetime import datetime, timedelta, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

spec = spec_from_file_location("p605_vnpay", Path(__file__).resolve().parents[2] / "services/payment-service/app/vnpay.py")
vnpay = module_from_spec(spec)
sys.modules[spec.name] = vnpay
spec.loader.exec_module(vnpay)

SECRET = "TESTONLY_VECTOR_KEY"
NOW = datetime(2026, 12, 1, 17, tzinfo=timezone.utc)
PAY_HASH = "6a4d1140a1e5d4b406e343ec564ae00390612fad9667e8d6da464ce1f86e9820b8ca5d5ca106849882352e64e978eb3e1d9340325bef081b0580c52a65913c7f"
REQUEST_HASH = "b16ec25ea06f3b1afc07fa1bbf1ebad708e37771d615d250d2b09d47b6d45a97e84c2b1387d4068d2c434636e12c82504172e1be6b9d1306f46b9276a19021f1"
RESPONSE_HASH = "c85416595483191e9e63ddfc3504484d64617ed431edd0afa39db2522216ea36d80f79456f49900723a0e4f293a3227ff262981d3648962a5b83a990ca5e981e"
QUERY = {
    "vnp_ResponseId": "RID", "vnp_Command": "querydr", "vnp_ResponseCode": "00", "vnp_Message": "OK",
    "vnp_TmnCode": "TEST0001", "vnp_TxnRef": "BS3Pabc", "vnp_Amount": "500000", "vnp_BankCode": "NCB",
    "vnp_PayDate": "20261202000011", "vnp_TransactionNo": "42", "vnp_TransactionType": "01",
    "vnp_TransactionStatus": "00", "vnp_OrderInfo": "Thanh toan don hang BS 1", "vnp_SecureHash": RESPONSE_HASH,
}


def test_pay_openssl_vector_and_parse_once():
    expected = "vnp_Amount=500000&vnp_OrderInfo=Thanh+toan+%2B+%26&vnp_TxnRef=BS3Pabc"
    params = vnpay.parse_callback((expected + "&vnp_SecureHashType=HMACSHA512&vnp_Blank=&unrelated=1").encode())
    assert vnpay.pay_canonical(params) == expected
    assert vnpay.sign(expected, SECRET) == PAY_HASH
    assert vnpay.verify(expected, PAY_HASH.upper(), SECRET)
    assert not vnpay.verify(expected, PAY_HASH[:-1], SECRET)
    assert not vnpay.verify(expected, "z" * 128, SECRET)
    with pytest.raises(ValueError, match="DUPLICATE_PARAMETER"):
        vnpay.parse_callback(b"vnp_Amount=500000&vnp_%41mount=1")


@pytest.mark.parametrize("endpoint", [
    "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html",
    "https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html",
], ids=["legacy-sandbox", "merchant-sandbox"])
def test_pay_amount_window_and_vietnam_midnight(endpoint):
    settings = SimpleNamespace(vnpay_tmn_code="TEST0001", vnpay_return_url="http://localhost:8080/payment-result.html",
                               vnpay_hash_secret=SECRET, vnpay_payment_url=endpoint)
    url = vnpay.payment_url(settings, "BS3Pabc", 5000, "BS-1", "127.0.0.1", NOW - timedelta(seconds=1), NOW + timedelta(minutes=3))
    params = parse_qs(urlsplit(url).query)
    base, query = url.split("?", 1)
    assert base == endpoint
    canonical, signature = query.rsplit("&vnp_SecureHash=", 1)
    assert vnpay.verify(canonical, signature, SECRET)
    assert params["vnp_CreateDate"] == ["20261201235959"]
    assert params["vnp_ExpireDate"] == ["20261202000300"]
    assert params["vnp_Amount"] == ["500000"]
    assert params["vnp_OrderInfo"] == ["Thanh toan don hang BS 1"]


@pytest.mark.parametrize("value", ["-5", "500000.0", "５０００００", "abc", "0", "500001"])
def test_pay_rejects_invalid_amount(value):
    assert not vnpay.amount_matches(value, 5000)


@pytest.mark.parametrize(("code", "status", "result"), [
    ("07", "04", "UNCERTAIN"), ("24", "07", "UNCERTAIN"), ("00", "04", "UNCERTAIN"),
    ("24", "00", "UNCERTAIN"), ("24", "05", "UNCERTAIN"), ("24", "06", "UNCERTAIN"),
    ("24", "09", "UNCERTAIN"), ("24", "02", "FAILED"), ("24", "04", "FAILED"),
    ("24", "01", "NOT_FINAL"), ("55", "02", "INVALID"), ("55", "04", "INVALID"),
    ("00", "00", "PAID"),
])
def test_ipn_classification_precedence(code, status, result):
    params = dict(QUERY, vnp_ResponseCode=code, vnp_TransactionStatus=status)
    assert vnpay.classify_ipn(params, NOW, NOW).result == result


@pytest.mark.parametrize("value", ["", "0", "000", "ABC", "1" * 21])
def test_paid_requires_positive_numeric_transaction_number(value):
    assert vnpay.paid_decision(dict(QUERY, vnp_TransactionNo=value), NOW, NOW).result == "INVALID"


@pytest.mark.parametrize("value", ["", "20260230121259", "202612020000", "20261201235459", "20261202000501"])
def test_paid_requires_valid_provider_date(value):
    assert vnpay.paid_decision(dict(QUERY, vnp_PayDate=value), NOW, NOW).result == "INVALID"


def test_query_separate_openssl_vectors_and_interpretation(monkeypatch):
    monkeypatch.setattr(vnpay, "uuid4", lambda: SimpleNamespace(hex="0123456789abcdef0123456789abcdef"))
    settings = SimpleNamespace(vnpay_tmn_code="TEST0001", vnpay_hash_secret=SECRET,
                               vnpay_querydr_ip_addr="127.0.0.1")
    attempt = {"txn_ref": "BS3Pabc", "created_at": NOW, "expires_at": NOW + timedelta(minutes=15),
               "vnp_create_date": "20261202000000", "order_code": "BS-1"}
    request = vnpay.query_request(settings, attempt, NOW + timedelta(minutes=1))
    assert request["vnp_RequestId"] == "0123456789abcdef0123456789abcdef"
    assert request["vnp_TransactionDate"] == attempt["vnp_create_date"]
    assert request["vnp_CreateDate"] == "20261202000100"
    assert request["vnp_IpAddr"] == "127.0.0.1"
    assert request["vnp_SecureHash"] == REQUEST_HASH
    assert vnpay.verify_query_response(QUERY, SECRET)
    assert not vnpay.verify_query_response(dict(QUERY, vnp_ResponseCode="91"), SECRET)
    assert vnpay.classify_query(QUERY, attempt, NOW).result == "PAID"
    assert vnpay.classify_query(dict(QUERY, vnp_ResponseCode="91"), attempt, NOW).result == "NOT_FINAL"
    assert vnpay.classify_query(dict(QUERY, vnp_ResponseCode="91"), attempt, attempt["expires_at"]).result == "EXPIRED"
    assert vnpay.classify_query(dict(QUERY, vnp_ResponseCode="94"), attempt, NOW).result == "NO_RESULT"
