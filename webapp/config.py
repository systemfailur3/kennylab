"""Settings for the web app, read from the environment (see .env.example).

Nothing secret lives in the code. Missing payment keys simply disable that
payment method; a missing BOT_TOKEN or ADMIN_API_KEY is reported at startup.
"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:  # python-dotenv is optional
    pass


def _ids(value: str) -> list[int]:
    return [int(x) for x in value.replace(" ", "").split(",") if x]


BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
WEBAPP_URL = os.environ.get("WEBAPP_URL", "http://localhost:8000")
ADMIN_IDS = _ids(os.environ.get("ADMIN_IDS", ""))

# shared secret between the bot and the web app for /addbeat and /removebeat
ADMIN_API_KEY = os.environ.get("ADMIN_API_KEY", "")

CRYPTOBOT_TOKEN = os.environ.get("CRYPTOBOT_TOKEN", "")
NOWPAY_API_KEY = os.environ.get("NOWPAY_API_KEY", "")
NOWPAY_PUBLIC_KEY = os.environ.get("NOWPAY_PUBLIC_KEY", "")
NOWPAY_IPN_SECRET = os.environ.get("NOWPAY_IPN_SECRET", "")

DB_PATH = Path(os.environ.get("KENNYLAB_DB", Path(__file__).resolve().parent / "kennylab.db"))

# Verify Telegram's signed initData on checkout. Turn off only for local browser testing.
REQUIRE_INIT_DATA = os.environ.get("REQUIRE_INIT_DATA", "1") == "1"
