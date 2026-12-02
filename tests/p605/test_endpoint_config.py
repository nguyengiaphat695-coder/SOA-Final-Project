"""Verify the Payment startup settings in a separate process from other services."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

PAYMENT = Path(__file__).resolve().parents[2] / "services/payment-service"
OLD_PAY = "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
NEW_PAY = "https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html"
QUERY = "https://sandbox.vnpayment.vn/merchant_webapi/api/transaction"
MOCK = "http://vnpay-query-mock:8010/querydr"
TEST_PROFILE = {"payment_test_profile": True, "vnpay_query_url": MOCK, "vnpay_tmn_code": "TEST0001",
                "vnpay_hash_secret": "TESTONLY_SYNTHETIC_FIXTURE"}


def evaluate(overrides):
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith(("VNPAY_", "PAYMENT_TEST_PROFILE"))}
    code = """
import json
import sys
from pydantic import ValidationError
from app.config import Settings

try:
    settings = Settings(database_url="postgresql://localhost/payment_db",
                        jwt_secret_key="test-jwt-key-that-is-long-enough-0000",
                        internal_service_token="test-service-token-that-is-long-enough",
                        **json.load(sys.stdin))
except ValidationError:
    print(json.dumps({"accepted": False}))
else:
    print(json.dumps({"accepted": True, "pay": settings.vnpay_payment_url,
                      "query": settings.vnpay_query_url, "trusted": settings.vnpay_querydr_trusted,
                      "test": settings.payment_test_profile, "query_ip": str(settings.vnpay_querydr_ip_addr)}))
"""
    result = subprocess.run([sys.executable, "-B", "-c", code], cwd=PAYMENT, env=env,
                            input=json.dumps(overrides), capture_output=True, encoding="utf-8", timeout=20)
    assert result.returncode == 0, "Payment settings subprocess did not complete"
    return json.loads(result.stdout)


@pytest.mark.parametrize("pay", [None, OLD_PAY, NEW_PAY], ids=["default", "legacy-sandbox", "merchant-sandbox"])
def test_pay_allowlist_and_unchanged_query_defaults(pay):
    assert evaluate({"vnpay_payment_url": pay} if pay else {}) == {
        "accepted": True, "pay": pay or OLD_PAY, "query": QUERY, "trusted": False, "test": False,
        "query_ip": "127.0.0.1",
    }


@pytest.mark.parametrize("pay", [
    NEW_PAY.replace("https:", "http:"),
    NEW_PAY.replace("sandbox.vnpaytest.vn", "pay.vnpay.vn"),
    NEW_PAY.replace("sandbox.vnpaytest.vn", "sandbox.vnpaytest.vn.example.test"),
    NEW_PAY.replace("sandbox.vnpaytest.vn", "sandbox-vnpaytest.vn"),
    NEW_PAY.replace("https://", "https://sandbox.vnpaytest.vn@"),
    NEW_PAY.replace("sandbox.vnpaytest.vn", "sandbox.vnpaytest.vn:443"),
    NEW_PAY.replace("vpcpay.html", "checkout.html"),
    NEW_PAY + "/", NEW_PAY + "?a=1", NEW_PAY + "#return", NEW_PAY + " ",
], ids=["http", "production", "host-suffix", "lookalike", "userinfo", "port",
        "path", "trailing-slash", "query", "fragment", "whitespace"])
def test_reject_unapproved_pay_urls(pay):
    assert evaluate({"vnpay_payment_url": pay}) == {"accepted": False}


def test_query_mock_works_with_explicit_test_profile_and_test_credentials():
    assert evaluate(TEST_PROFILE | {"vnpay_payment_url": NEW_PAY}) == {
        "accepted": True, "pay": NEW_PAY, "query": MOCK, "trusted": False, "test": True,
        "query_ip": "127.0.0.1",
    }


@pytest.mark.parametrize("overrides", [
    {"vnpay_query_url": MOCK},
    TEST_PROFILE | {"payment_test_profile": False},
    TEST_PROFILE | {"vnpay_tmn_code": "MERCHANT"},
    TEST_PROFILE | {"vnpay_hash_secret": "SYNTHETIC_NON_TEST_PREFIX"},
    TEST_PROFILE | {"vnpay_query_url": QUERY},
    {"vnpay_query_url": QUERY.replace("sandbox.vnpayment.vn", "sandbox.vnpaytest.vn")},
    {"vnpay_query_url": QUERY + "?unexpected=1"},
    {"vnpay_hash_secret": "TESTONLY_SYNTHETIC_FIXTURE"},
], ids=["mock-outside-test", "fake-creds-outside-test", "merchant-in-mock", "non-test-secret-in-mock",
        "live-query-in-test", "guessed-query-host", "query-url-suffix", "test-secret-outside-test"])
def test_query_profile_and_endpoint_remain_isolated(overrides):
    assert evaluate(overrides | {"vnpay_payment_url": NEW_PAY}) == {"accepted": False}


@pytest.mark.parametrize("address", ["192.0.2.37", "2001:db8::37"])
def test_query_accepts_configured_server_ip(address):
    assert evaluate({"vnpay_querydr_ip_addr": address})["query_ip"] == address


@pytest.mark.parametrize("address", ["https://example.test", "192.0.2.37|extra", "fe80::1%eth0"])
def test_query_rejects_invalid_server_ip(address):
    assert evaluate({"vnpay_querydr_ip_addr": address}) == {"accepted": False}
