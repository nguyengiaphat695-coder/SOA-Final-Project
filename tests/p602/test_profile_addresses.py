"""UC06 profile and address book (BR-AUTH-12, AC-AUTH-05/08, INV-A-02) and S9 checkout-profile (AC-CHK-05 data source)."""
import threading
import uuid

import pytest

A = {"recipient_name": "Trần Minh", "recipient_phone": "0988776655", "province": "TP. Hồ Chí Minh", "ward": "Phường Bến Thành",
     "street_address": "1 Lê Lợi"}


def addr(**kw):
    return {**A, **kw}


def defaults(gw, h):
    return [a["id"] for a in gw.get("/api/v1/users/me/addresses", headers=h).json() if a["is_default"]]


def test_profile_update_ignores_email_and_validates(gw, register):
    """AC-AUTH-08."""
    acc = register()
    h = acc.headers()
    r = gw.put("/api/v1/users/me", headers=h, json={"full_name": "Tên Mới", "phone": "0911222333", "email": "hacker@test.bookstore3p.vn"})
    assert r.status_code == 200 and r.json()["full_name"] == "Tên Mới" and r.json()["phone"] == "0911222333"
    assert r.json()["email"] == acc.email
    assert gw.put("/api/v1/users/me", headers=h, json={"full_name": "Tên Mới", "phone": "091122233"}).status_code == 422
    assert gw.get("/api/v1/users/me").status_code == 401
    assert gw.put("/api/v1/users/me", json={"full_name": "X Y", "phone": "0911222333"}).status_code == 401


def test_address_book_rules(gw, register):
    """AC-AUTH-05: no address is valid; first becomes default; deleting the default promotes the newest remaining."""
    acc = register()
    h = acc.headers()
    assert gw.get("/api/v1/users/me/addresses", headers=h).json() == []
    first = gw.post("/api/v1/users/me/addresses", headers=h, json=addr(is_default=False, district="Quận 1"))
    assert first.status_code == 201 and first.json()["is_default"] is True
    assert first.json()["province"] == "Thành phố Hồ Chí Minh" and first.json()["legacy_district"] is None   # district ignored
    second = gw.post("/api/v1/users/me/addresses", headers=h, json=addr(street_address="2 Lê Lợi")).json()
    third = gw.post("/api/v1/users/me/addresses", headers=h, json=addr(street_address="3 Lê Lợi")).json()
    assert defaults(gw, h) == [first.json()["id"]]
    r = gw.post(f"/api/v1/users/me/addresses/{second['id']}/default", headers=h)
    assert r.status_code == 200 and r.json()["is_default"] is True and defaults(gw, h) == [second["id"]]
    upd = gw.put(f"/api/v1/users/me/addresses/{second['id']}", headers=h, json=addr(street_address="2B Lê Lợi", is_default=False))
    assert upd.status_code == 200 and upd.json()["is_default"] is True                          # default cannot be removed by PUT
    assert upd.json()["address_version"] != second["address_version"]
    assert gw.delete(f"/api/v1/users/me/addresses/{second['id']}", headers=h).status_code == 204
    assert defaults(gw, h) == [third["id"]]                                                      # newest remaining
    bad = gw.post("/api/v1/users/me/addresses", headers=h, json=addr(province="Bình Dương"))     # merged on 01/07/2025
    assert bad.status_code == 422
    assert gw.post("/api/v1/users/me/addresses", headers=h, json=addr(recipient_phone="12345")).status_code == 422


def test_address_limit_ten(gw, register):
    acc = register()
    h = acc.headers()
    for i in range(10):
        assert gw.post("/api/v1/users/me/addresses", headers=h, json=addr(street_address=f"{i} Lê Lợi")).status_code == 201
    r = gw.post("/api/v1/users/me/addresses", headers=h, json=addr(street_address="11 Lê Lợi"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "ADDRESS_LIMIT"


def test_address_pair_validation_and_current_administrative_names(gw, register):
    h = register().headers()
    path = "/api/v1/users/me/addresses"
    for bad in (addr(province="Hà Nội"), addr(ward="Phường không tồn tại"),
                addr(province="Đồng Nai", ward="Xã Long Thành")):
        result = gw.post(path, headers=h, json=bad)
        assert result.status_code == 422 and result.json()["error"]["code"] == "ADDRESS_UNIT_MISMATCH"
    published = [
        ("Tỉnh Đồng Nai", "Phường Long Thành", "Thành phố Đồng Nai"),
        ("Bắc Ninh", "Phường Bố Hạ", "Thành phố Bắc Ninh"),
        ("Quảng Ninh", "Đặc khu Cô Tô", "Thành phố Quảng Ninh"),
    ]
    for province, ward, canonical_province in published:
        response = gw.post(path, headers=h, json=addr(province=province, ward=ward))
        assert response.status_code == 201
        before = response.json()
        assert (before["province"], before["ward"]) == (canonical_province, ward)
        invalid = gw.put(f"{path}/{before['id']}", headers=h, json=addr(province=province))
        assert invalid.status_code == 422 and invalid.json()["error"]["code"] == "ADDRESS_UNIT_MISMATCH"
        assert before in gw.get(path, headers=h).json()


def test_saved_legacy_address_keeps_labels_and_allows_contact_update(gw, register, auth_db, auth_internal, internal_token):
    owner = register()
    headers = owner.headers()
    path = "/api/v1/users/me/addresses"
    saved = gw.post(path, headers=headers, json=addr()).json()
    auth_db.run("UPDATE addresses SET province = 'Thành phố Hà Nội', ward = 'Phường Dịch Vọng', "
                "legacy_district = 'Quận Cầu Giấy' WHERE id = %(id)s", {"id": saved["id"]})
    previous = gw.get(path, headers=headers).json()[0]
    payload = addr(province=previous["province"], ward=previous["ward"], recipient_phone="0988776656")
    url = f"{path}/{saved['id']}"
    assert gw.put(url, headers=headers, json={**payload, "street_address": "10 Xuân Thuỷ"}).status_code == 422
    updated = gw.put(url, headers=headers, json=payload)
    assert updated.status_code == 200
    snapshot = s9(auth_internal, internal_token, owner.user_id, saved["id"]).json()["address"]
    assert snapshot["recipient_phone"] == "0988776656"
    assert (snapshot["province"], snapshot["ward"], snapshot["legacy_district"]) == (
        "Thành phố Hà Nội", "Phường Dịch Vọng", "Quận Cầu Giấy")


def test_other_users_address_is_not_found(gw, register):
    """INV-A-02: another customer's address answers 404 on every operation and stays unchanged."""
    owner, other = register(), register()
    ho, hx = owner.headers(), other.headers()
    a = gw.post("/api/v1/users/me/addresses", headers=ho, json=addr()).json()
    url = f"/api/v1/users/me/addresses/{a['id']}"
    assert gw.put(url, headers=hx, json=addr(street_address="Hijack")).status_code == 404
    assert gw.post(url + "/default", headers=hx).status_code == 404
    assert gw.delete(url, headers=hx).status_code == 404
    assert all(x["id"] != a["id"] for x in gw.get("/api/v1/users/me/addresses", headers=hx).json())
    mine = gw.get("/api/v1/users/me/addresses", headers=ho).json()
    assert [x["street_address"] for x in mine] == ["1 Lê Lợi"]
    assert gw.delete(f"/api/v1/users/me/addresses/{uuid.uuid4()}", headers=ho).status_code == 404
    assert gw.delete("/api/v1/users/me/addresses/not-a-uuid", headers=ho).status_code == 404


def _parallel(n, fn):
    barrier = threading.Barrier(n)
    out = [None] * n

    def run(i):
        barrier.wait()
        out[i] = fn(i)
    ts = [threading.Thread(target=run, args=(i,)) for i in range(n)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return out


def test_concurrent_creates_respect_limit_and_single_default(gw, register):
    acc = register()
    h = acc.headers()
    codes = _parallel(12, lambda i: gw.post("/api/v1/users/me/addresses", headers=h,
                                            json=addr(street_address=f"{i} Hàm Nghi", is_default=True)).status_code)
    assert sorted(codes) == [201] * 10 + [409] * 2, codes
    assert len(gw.get("/api/v1/users/me/addresses", headers=h).json()) == 10
    assert len(defaults(gw, h)) == 1


def test_concurrent_default_changes_and_delete(gw, register):
    acc = register()
    h = acc.headers()
    ids = [gw.post("/api/v1/users/me/addresses", headers=h, json=addr(street_address=f"{i} Pasteur")).json()["id"] for i in range(6)]
    codes = _parallel(6, lambda i: gw.post(f"/api/v1/users/me/addresses/{ids[i]}/default", headers=h).status_code)
    assert codes == [200] * 6 and len(defaults(gw, h)) == 1
    current = defaults(gw, h)[0]
    others = [i for i in ids if i != current]
    ops = _parallel(2, lambda i: (gw.delete(f"/api/v1/users/me/addresses/{current}", headers=h) if i == 0
                                  else gw.post(f"/api/v1/users/me/addresses/{others[0]}/default", headers=h)).status_code)
    assert ops[0] == 204 and ops[1] in (200, 404)
    assert len(defaults(gw, h)) == 1


# ------------------------------------------------------------------ S9
def s9(client, token, user_id, address_id, caller="order-service"):
    return client.post(f"/internal/users/{user_id}/checkout-profile", json={"address_id": address_id},
                       headers={"X-Internal-Token": token, "X-Service-Name": caller})


def test_checkout_profile_snapshot_and_current_state(gw, register, auth_internal, internal_token, auth_db):
    acc = register()
    h = acc.headers()
    a = gw.post("/api/v1/users/me/addresses", headers=h, json=addr()).json()
    r = s9(auth_internal, internal_token, acc.user_id, a["id"])
    assert r.status_code == 200
    body = r.json()
    assert body["user_id"] == acc.user_id and body["email"] == acc.email and body["is_active"] is True
    assert body["email_verified"] is False                                                     # current data, not the JWT
    assert body["address"] == {"address_id": a["id"], "recipient_name": A["recipient_name"], "recipient_phone": A["recipient_phone"],
                               "province": "Thành phố Hồ Chí Minh", "ward": A["ward"], "street_address": A["street_address"],
                               "legacy_district": None, "address_version": a["address_version"]}
    assert s9(auth_internal, internal_token, acc.user_id, a["id"]).json()["address"]["address_version"] == a["address_version"]
    auth_db.run("UPDATE users SET email_verified_at = now(), is_active = false WHERE id = %(u)s", {"u": acc.user_id})
    try:
        again = s9(auth_internal, internal_token, acc.user_id, a["id"]).json()
        assert again["email_verified"] is True and again["is_active"] is False
    finally:
        auth_db.run("UPDATE users SET is_active = true WHERE id = %(u)s", {"u": acc.user_id})
    upd = gw.put(f"/api/v1/users/me/addresses/{a['id']}", headers=h, json=addr(street_address="9 Lê Lợi")).json()
    after = s9(auth_internal, internal_token, acc.user_id, a["id"]).json()["address"]
    assert after["address_version"] == upd["address_version"] != a["address_version"] and after["street_address"] == "9 Lê Lợi"


def test_checkout_profile_rejects_wrong_owner_unknown_and_callers(gw, register, auth_internal, internal_token):
    owner, other = register(), register()
    a = gw.post("/api/v1/users/me/addresses", headers=owner.headers(), json=addr()).json()
    r = s9(auth_internal, internal_token, other.user_id, a["id"])
    assert r.status_code == 422 and r.json()["error"]["code"] == "ADDRESS_NOT_FOUND"            # not other's address
    r = s9(auth_internal, internal_token, str(uuid.uuid4()), a["id"])
    assert r.status_code == 404 and r.json()["error"]["code"] == "USER_NOT_FOUND"
    gw.delete(f"/api/v1/users/me/addresses/{a['id']}", headers=owner.headers())
    assert s9(auth_internal, internal_token, owner.user_id, a["id"]).status_code == 422          # deleted
    assert s9(auth_internal, internal_token, owner.user_id, a["id"], caller="catalog-service").status_code == 403
    assert s9(auth_internal, "wrong-token-" + "x" * 40, owner.user_id, a["id"]).status_code == 403
    assert gw.post(f"/internal/users/{owner.user_id}/checkout-profile", json={"address_id": a["id"]},
                   headers={"X-Internal-Token": internal_token, "X-Service-Name": "order-service"}).status_code == 403   # Gateway
