import json

from conftest import cryptobot_sig, make_init_data, nowpay_sig

CART = {"buyer": {"id": 999}, "items": [{"beat_id": 1, "title": "x", "license_type": "exclusive",
                                         "license_label": "Exclusive", "price": 0.01}], "total": 0.01}


def test_public_catalogue_does_not_leak_license_files(client):
    beat = client.get("/api/beats").json()[0]
    assert beat["title"] == "Night Drive"
    assert not any(k.endswith("license_file_id") for k in beat)
    assert "SECRET" not in json.dumps(client.get("/api/beats/1").json())


def test_adding_and_removing_beats_needs_the_admin_key(client):
    new = {"title": "Spam"}
    assert client.post("/api/beats", json=new).status_code == 401
    assert client.post("/api/beats", json=new, headers={"X-Admin-Key": "wrong"}).status_code == 401
    assert client.delete("/api/beats/1").status_code == 401
    assert client.post("/api/beats", json=new, headers={"X-Admin-Key": "admin-key"}).status_code == 200
    assert client.delete("/api/beats/1", headers={"X-Admin-Key": "admin-key"}).status_code == 200


def test_checkout_rejects_forged_or_missing_telegram_data(client):
    assert client.post("/api/checkout_cryptobot", json=CART).status_code == 401
    forged = dict(CART, init_data=make_init_data(token="999:OTHER-BOT"))
    assert client.post("/api/checkout_cryptobot", json=forged).status_code == 401
    stale = dict(CART, init_data=make_init_data(age=3 * 24 * 3600))
    assert client.post("/api/checkout_cryptobot", json=stale).status_code == 401


def test_checkout_uses_server_prices_and_verified_buyer(client, server, monkeypatch):
    sent = {}

    class Resp:
        status_code = 200
        ok = True

        def json(self):
            return {"ok": True, "result": {"pay_url": "https://t.me/pay"}}

        def raise_for_status(self):
            pass

    def fake_post(url, **kw):
        sent.update(kw.get("json") or kw.get("data") or {})
        return Resp()

    monkeypatch.setattr(server.requests, "post", fake_post)
    cart = dict(CART, init_data=make_init_data(user_id=42))
    assert client.post("/api/checkout_cryptobot", json=cart).status_code == 200
    assert float(sent["amount"]) == 150.0  # not the 0.01 the client asked for

    with server.SessionLocal() as db:
        stored = json.loads(db.query(server.PendingOrder).one().payload_json)
    assert stored["buyer"]["id"] == 42 and stored["total"] == 150.0


def test_unknown_item_is_refused(client, server):
    cart = dict(CART, items=[dict(CART["items"][0], beat_id=777)], init_data=make_init_data())
    assert client.post("/api/checkout_cryptobot", json=cart).status_code == 400


def pending(server, key):
    payload = {"buyer": {"id": 42}, "items": [{"beat_id": 1, "title": "Night Drive", "license_type": "mp3",
                                                "license_label": "MP3", "price": 20}], "total": 20}
    with server.SessionLocal() as db:
        db.add(server.PendingOrder(order_key=key, payload_json=json.dumps(payload), payment_method="x",
                                   created_at="now", status="pending"))
        db.commit()


def test_cryptobot_webhook_needs_a_valid_signature(client, server, monkeypatch):
    delivered = []
    monkeypatch.setattr(server, "deliver_purchase_to_user", lambda cp, m: delivered.append(cp.buyer.id))
    pending(server, "CB_1")
    body = json.dumps({"update_type": "invoice_paid",
                       "payload": {"status": "paid", "payload": "CB_1"}}).encode()

    assert client.post("/webhook/cryptobot", content=body).status_code == 401
    assert client.post("/webhook/cryptobot", content=body,
                       headers={"crypto-pay-api-signature": "0" * 64}).status_code == 401
    assert delivered == []

    ok = {"crypto-pay-api-signature": cryptobot_sig(body)}
    assert client.post("/webhook/cryptobot", content=body, headers=ok).status_code == 200
    assert client.post("/webhook/cryptobot", content=body, headers=ok).status_code == 200  # provider retry
    assert delivered == [42]  # delivered exactly once


def test_nowpayments_ipn_signature_and_status(client, server, monkeypatch):
    delivered = []
    monkeypatch.setattr(server, "deliver_purchase_to_user", lambda cp, m: delivered.append(m))
    pending(server, "NP_1")

    partial = {"payment_status": "partially_paid", "order_id": "NP_1"}
    client.post("/webhook/nowpay", json=partial, headers={"x-nowpayments-sig": nowpay_sig(partial)})
    assert delivered == []

    paid = {"payment_status": "finished", "order_id": "NP_1", "pay_amount": 0.002}
    assert client.post("/webhook/nowpay", json=paid, headers={"x-nowpayments-sig": "bad"}).status_code == 401
    assert client.post("/webhook/nowpay", json=paid, headers={"x-nowpayments-sig": nowpay_sig(paid)}).status_code == 200
    assert delivered == ["NOWPayments"]


def test_failed_delivery_is_marked_for_retry(client, server, monkeypatch):
    def boom(cp, m):
        raise RuntimeError("telegram down")

    monkeypatch.setattr(server, "deliver_purchase_to_user", boom)
    pending(server, "CB_2")
    body = json.dumps({"update_type": "invoice_paid", "payload": {"status": "paid", "payload": "CB_2"}}).encode()
    client.post("/webhook/cryptobot", content=body, headers={"crypto-pay-api-signature": cryptobot_sig(body)})
    with server.SessionLocal() as db:
        assert db.query(server.PendingOrder).filter_by(order_key="CB_2").one().status == "failed"
