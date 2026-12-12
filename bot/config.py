"""Bot settings from the environment (see .env.example)."""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass


def _env(name: str, default: str = "", legacy: str | None = None) -> str:
    value = os.environ.get(name)
    if value is None and legacy:
        value = os.environ.get(legacy)
    return value if value is not None else default


BOT_TOKEN = _env("BOT_TOKEN")
WEBAPP_URL = _env("WEBAPP_URL", "http://localhost:8000")
# where the bot reaches the API; inside Docker this is the internal address of the web service
API_URL = _env("API_URL", WEBAPP_URL)
OWNER_IDS = [int(x) for x in _env("OWNER_IDS", legacy="ADMIN_IDS").replace(" ", "").split(",") if x]
OWNER_API_KEY = _env("OWNER_API_KEY", legacy="ADMIN_API_KEY")
SHOP_NAME = _env("SHOP_NAME", "Beat Store")
SUPPORT_CONTACT = _env("SUPPORT_CONTACT")
