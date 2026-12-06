"""Checks that decide whether a request can be trusted.

* Telegram initData: proves which Telegram user opened the Mini App.
  https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
* CryptoBot webhook: HMAC-SHA256 of the raw body, keyed with SHA256(app token).
  https://help.crypt.bot/crypto-pay-api#verifying-webhook-updates
* NOWPayments IPN: HMAC-SHA512 of the JSON body with sorted keys, keyed with the IPN secret.
* Admin key: shared secret for endpoints the bot uses to add and remove beats.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl


def verify_init_data(init_data: str, bot_token: str, max_age: int = 24 * 3600) -> dict | None:
    """Return the Telegram user dict if `init_data` is genuine and fresh, else None."""
    if not init_data or not bot_token:
        return None
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received = pairs.pop("hash", "")
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received):
        return None
    try:
        if time.time() - int(pairs.get("auth_date", "0")) > max_age:
            return None
        return json.loads(pairs.get("user", "null"))
    except (ValueError, TypeError):
        return None


def verify_cryptobot(body: bytes, signature: str | None, token: str) -> bool:
    if not signature or not token:
        return False
    key = hashlib.sha256(token.encode()).digest()
    expected = hmac.new(key, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def verify_nowpayments(data: dict, signature: str | None, ipn_secret: str) -> bool:
    if not signature or not ipn_secret:
        return False
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
    expected = hmac.new(ipn_secret.encode(), canonical.encode(), hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, signature)


def admin_key_ok(given: str | None, expected: str) -> bool:
    return bool(expected) and bool(given) and hmac.compare_digest(given, expected)
