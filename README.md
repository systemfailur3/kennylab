# KENNYLAB: beat store in Telegram (demo)

A beat store that lives inside Telegram. The owner uploads beats through a bot,
buyers browse and listen in a Mini App, check out, and get their files plus a
generated PDF license in the chat.

This repository is the **demo build**: checkout is free and there are no payment
providers. The production version with crypto payments runs from a private repo.

<p>
  <img src="docs/screenshots/shop.png" width="300" alt="Catalogue">
  &nbsp;&nbsp;
  <img src="docs/screenshots/license.png" width="300" alt="License picker">
</p>

<sub>Covers in the screenshots are placeholders.</sub>

## How it works

```mermaid
sequenceDiagram
    participant O as Owner (bot)
    participant U as Buyer (Mini App)
    participant S as FastAPI server
    participant T as Telegram

    O->>S: add a beat (X-Owner-Key)
    U->>S: GET /api/beats, stream preview (HTTP Range)
    U->>S: demo checkout + signed initData
    S->>S: verify buyer, price the cart from the DB, claim the order once
    S->>T: files + PDF license summary to the buyer, sale report to the owner
```

- **Bot** (`bot/`, python-telegram-bot): owner panel to add, list and remove beats; entry point to the shop.
- **Web app** (`webapp/`, FastAPI + SQLite): catalogue API, media proxy, checkout, delivery, PDF licenses.
- **Mini App** (`webapp/static`, vanilla JS): catalogue, player, favourites, cart, license picker.

Media never leaves Telegram: covers, previews and license files are stored as Telegram
`file_id`s, and the server streams previews through a small proxy that supports HTTP `Range`,
so seeking in the player works.

## Design choices

| Rule | How |
|---|---|
| The browser is never trusted with money | every price is read from the database; the cart's own numbers are ignored |
| The buyer is who Telegram says | taken from the signed `initData` (HMAC with the bot token, checked for freshness) |
| An order is delivered once | claimed with one atomic `pending → processing` update |
| Only the owner changes the catalogue | `X-Owner-Key` shared between bot and server |
| License files stay private | the public catalogue uses a schema without file ids |
| Nothing shop-specific in the code | name, producer, contacts and owner ids come from `.env` |

Each rule has a test (`tests/`).

## Run it

```bash
cp .env.example .env     # BOT_TOKEN, WEBAPP_URL, OWNER_IDS, OWNER_API_KEY
docker compose up --build
```

or without Docker:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cd webapp && uvicorn server:app --reload --port 8000
cd bot && python bot.py
pytest
```

Telegram opens Mini Apps only over https, so put the web app behind a tunnel
(ngrok, Cloudflare Tunnel) for a quick try. For a look in a normal browser set
`REQUIRE_INIT_DATA=0` (never in production). `GET /health` checks the database.
