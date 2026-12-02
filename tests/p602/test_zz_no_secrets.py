"""AC-NTF-05 / AC-NTF-08 (local part): after the whole P6-02 run, no token, token link, recipient address or password
field appears in the Gateway / Auth / Notification logs, and no delivered outbox event or finished mail keeps a link.
Runs last (file name). The ngrok part of AC-NTF-08 needs ngrok and stays NOT VERIFIED here."""
import os
import pytest

from .conftest import SEEN_SECRETS, docker

CONTAINERS = [f"{os.getenv('TEST_STACK_PREFIX', 'bookstore')}-api-gateway", f"{os.getenv('TEST_STACK_PREFIX', 'bookstore')}-auth-service", f"{os.getenv('TEST_STACK_PREFIX', 'bookstore')}-notification-service"]


@pytest.fixture(scope="module")
def logs():
    return {c: docker("logs", c) for c in CONTAINERS}


def test_tokens_from_mails_never_logged(logs):
    assert SEEN_SECRETS, "run the whole tests/p602 package so that real mails were read"
    for name, text in logs.items():
        for secret in SEEN_SECRETS:
            assert secret not in text, f"token found in {name} log"
        assert "#token=" not in text and "token=" not in text.replace("refresh_token", ""), name


def test_no_recipient_address_or_password_in_logs(logs):
    for name, text in logs.items():
        assert "@test.bookstore3p.vn" not in text, f"recipient address in {name} log"
        assert '"password"' not in text and "new_password" not in text, name


def test_links_purged_from_finished_events_and_mails(auth_db, ntf_db):
    assert auth_db.one("SELECT count(*) FROM outbox_events WHERE status <> 'PENDING' AND payload ? 'secret_link'")[0] == 0
    assert ntf_db.one("SELECT count(*) FROM notifications WHERE status <> 'PENDING' AND secret_link IS NOT NULL")[0] == 0
    for secret in SEEN_SECRETS:
        assert auth_db.one("SELECT count(*) FROM outbox_events WHERE payload::text LIKE %(s)s", {"s": f"%{secret}%"})[0] == 0
        assert ntf_db.one("SELECT count(*) FROM notifications WHERE secret_link LIKE %(s)s", {"s": f"%{secret}%"})[0] == 0
        assert auth_db.one("SELECT count(*) FROM account_tokens WHERE token_hash = %(s)s", {"s": secret})[0] == 0   # hash only
