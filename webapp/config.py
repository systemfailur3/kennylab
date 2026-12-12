"""Settings for the web app, read from the environment (see .env.example).

Nothing secret or shop-specific lives in the code. This is the demo build:
checkout is free and there are no payment providers.
"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:  # python-dotenv is optional
    pass


def _env(name: str, default: str = "", legacy: str | None = None) -> str:
    """Read a variable, falling back to its old name so existing .env files keep working."""
    value = os.environ.get(name)
    if value is None and legacy:
        value = os.environ.get(legacy)
    return value if value is not None else default


def _ids(value: str) -> list[int]:
    return [int(x) for x in value.replace(" ", "").split(",") if x]


BOT_TOKEN = _env("BOT_TOKEN")
WEBAPP_URL = _env("WEBAPP_URL", "http://localhost:8000")

# Telegram user ids of the shop owner(s): sale reports and the owner panel in the bot
OWNER_IDS = _ids(_env("OWNER_IDS", legacy="ADMIN_IDS"))

# shared secret between the bot and the web app for adding and removing beats
OWNER_API_KEY = _env("OWNER_API_KEY", legacy="ADMIN_API_KEY")

# Branding: shown in the Mini App, bot messages, invoices and license PDFs
SHOP_NAME = _env("SHOP_NAME", "Beat Store")
PRODUCER_NAME = _env("PRODUCER_NAME", "The Producer")
SUPPORT_CONTACT = _env("SUPPORT_CONTACT")  # e.g. @your_support; empty hides support links
CHANNEL_URL = _env("CHANNEL_URL")          # e.g. https://t.me/your_channel

DB_PATH = Path(_env("SHOP_DB", str(Path(__file__).resolve().parent / "shop.db"), legacy="KENNYLAB_DB"))

# Verify Telegram's signed initData on checkout. Turn off only for local browser testing.
REQUIRE_INIT_DATA = _env("REQUIRE_INIT_DATA", "1") == "1"


def support_link() -> str:
    """https://t.me/<handle> for an @handle, the value itself for a URL, else empty."""
    contact = SUPPORT_CONTACT.strip()
    if contact.startswith("@"):
        return f"https://t.me/{contact[1:]}"
    return contact
