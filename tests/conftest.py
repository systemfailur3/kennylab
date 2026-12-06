import hashlib
import hmac
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

import pytest

ROOT = Path(__file__).resolve().parent.parent
BOT_TOKEN = "123456:TEST-TOKEN"


@pytest.fixture(scope="session")
def server(tmp_path_factory):
    os.environ.update({
        "BOT_TOKEN": BOT_TOKEN, "ADMIN_API_KEY": "admin-key", "CRYPTOBOT_TOKEN": "cb-token",
        "NOWPAY_API_KEY": "np-key", "NOWPAY_IPN_SECRET": "np-secret", "REQUIRE_INIT_DATA": "1",
        "KENNYLAB_DB": str(tmp_path_factory.mktemp("db") / "test.db"),
    })
    sys.path.insert(0, str(ROOT / "webapp"))
    import server as srv
    return srv


@pytest.fixture
def client(server):
    from fastapi.testclient import TestClient

    with server.SessionLocal() as db:
        for model in (server.PendingOrder, server.Order, server.Beat):
            db.query(model).delete()
        db.add(server.Beat(id=1, title="Night Drive", price_mp3=20, price_wav=50, price_exclusive=150,
                           mp3_license_file_id="SECRET_MP3", exclusive_license_file_id="SECRET_EXCL"))
        db.commit()
    return TestClient(server.app)


def make_init_data(user_id=42, token=BOT_TOKEN, age=0):
    fields = {"auth_date": str(int(time.time()) - age), "query_id": "AAE",
              "user": json.dumps({"id": user_id, "username": "buyer"})}
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


def cryptobot_sig(body: bytes, token="cb-token"):
    return hmac.new(hashlib.sha256(token.encode()).digest(), body, hashlib.sha256).hexdigest()


def nowpay_sig(data: dict, secret="np-secret"):
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hmac.new(secret.encode(), canonical.encode(), hashlib.sha512).hexdigest()
