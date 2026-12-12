import json

from conftest import make_init_data

CART = {"buyer": {"id": 999}, "items": [{"beat_id": 1, "title": "x", "license_type": "exclusive",
                                         "license_label": "Exclusive", "price": 0.01}], "total": 0.01}


def test_public_catalogue_does_not_leak_license_files(client):
    beat = client.get("/api/beats").json()[0]
    assert beat["title"] == "Night Drive"
    assert not any(k.endswith("license_file_id") for k in beat)
    assert "SECRET" not in json.dumps(client.get("/api/beats/1").json())


def test_adding_and_removing_beats_needs_the_owner_key(client):
    new = {"title": "Spam"}
    assert client.post("/api/beats", json=new).status_code == 401
    assert client.post("/api/beats", json=new, headers={"X-Owner-Key": "wrong"}).status_code == 401
    assert client.delete("/api/beats/1").status_code == 401
    assert client.post("/api/beats", json=new, headers={"X-Owner-Key": "owner-key"}).status_code == 200
    assert client.delete("/api/beats/1", headers={"X-Owner-Key": "owner-key"}).status_code == 200


def test_checkout_rejects_forged_or_missing_telegram_data(client, server, monkeypatch):
    delivered = []
    monkeypatch.setattr(server, "deliver_purchase_to_user", lambda cp, m: delivered.append(cp))
    assert client.post("/api/checkout_demo", json=CART).status_code == 401
    forged = dict(CART, init_data=make_init_data(token="999:OTHER-BOT"))
    assert client.post("/api/checkout_demo", json=forged).status_code == 401
    stale = dict(CART, init_data=make_init_data(age=3 * 24 * 3600))
    assert client.post("/api/checkout_demo", json=stale).status_code == 401
    assert delivered == []


def test_checkout_uses_server_prices_and_verified_buyer(client, server, monkeypatch):
    delivered = []
    monkeypatch.setattr(server, "deliver_purchase_to_user", lambda cp, m: delivered.append(cp))
    cart = dict(CART, init_data=make_init_data(user_id=42))
    r = client.post("/api/checkout_demo", json=cart)
    assert r.status_code == 200
    assert r.json()["total"] == 150.0  # not the 0.01 the client asked for
    assert len(delivered) == 1 and delivered[0].buyer.id == 42  # not the 999 from the cart

    with server.SessionLocal() as db:
        order = db.query(server.PendingOrder).one()
    assert order.status == "completed" and order.payment_method == "demo"


def test_unknown_item_is_refused(client):
    cart = dict(CART, items=[dict(CART["items"][0], beat_id=777)], init_data=make_init_data())
    assert client.post("/api/checkout_demo", json=cart).status_code == 400


def test_exclusive_does_not_empty_the_demo_catalogue(client, server, monkeypatch):
    monkeypatch.setattr(server, "send_telegram_message", lambda *a, **k: True)
    monkeypatch.setattr(server, "send_license_file", lambda *a, **k: None)
    monkeypatch.setattr(server, "send_license_pdf", lambda *a, **k: None)
    monkeypatch.setattr("time.sleep", lambda s: None)
    cart = dict(CART, init_data=make_init_data())
    assert client.post("/api/checkout_demo", json=cart).status_code == 200
    assert [b["id"] for b in client.get("/api/beats").json()] == [1]


def test_an_order_is_delivered_once(client, server, monkeypatch):
    import asyncio

    delivered = []
    monkeypatch.setattr(server, "deliver_purchase_to_user", lambda cp, m: delivered.append(cp.buyer.id))
    payload = {"buyer": {"id": 42}, "items": [{"beat_id": 1, "title": "Night Drive", "license_type": "mp3",
                                                "license_label": "MP3", "price": 20}], "total": 20}
    with server.SessionLocal() as db:
        db.add(server.PendingOrder(order_key="K1", payload_json=json.dumps(payload), payment_method="demo",
                                   created_at="now", status="pending"))
        db.commit()
    asyncio.run(server.deliver("K1", "Demo"))
    asyncio.run(server.deliver("K1", "Demo"))
    assert delivered == [42]


def test_failed_delivery_is_marked_for_retry(client, server, monkeypatch):
    def boom(cp, m):
        raise RuntimeError("telegram down")

    monkeypatch.setattr(server, "deliver_purchase_to_user", boom)
    cart = dict(CART, init_data=make_init_data())
    assert client.post("/api/checkout_demo", json=cart).status_code == 200
    with server.SessionLocal() as db:
        assert db.query(server.PendingOrder).one().status == "failed"
