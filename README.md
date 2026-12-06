# KENNYLAB

A beat store that lives inside Telegram. Producers upload beats through a bot,
buyers browse and listen in a Mini App, pay in crypto, and get their files plus a
generated PDF license in the chat a minute later.

> The live shop is paused for now; the code is kept up to date here.

<p>
  <img src="docs/screenshots/shop.png" width="300" alt="Catalogue">
  &nbsp;&nbsp;
  <img src="docs/screenshots/license.png" width="300" alt="License picker">
</p>

<sub>Covers in the screenshots are placeholders.</sub>

## How it works

```mermaid
sequenceDiagram
    participant A as Admin (bot)
    participant U as Buyer (Mini App)
    participant S as FastAPI server
    participant P as CryptoBot / NOWPayments
    participant T as Telegram

    A->>S: /addbeat (X-Admin-Key)
    U->>S: GET /api/beats, stream preview (HTTP Range)
    U->>S: checkout + signed initData
    S->>S: verify buyer, price the cart from the DB
    S->>P: create invoice
    U->>P: pay
    P->>S: webhook (signed)
    S->>S: claim order once
    S->>T: files + PDF license to the buyer, sale report to admins
```

- **Bot** (`bot/`, python-telegram-bot): admin commands to add and remove beats, entry point to the shop.
- **Web app** (`webapp/`, FastAPI + SQLite): catalogue API, media proxy, checkout, webhooks, delivery.
- **Mini App** (`webapp/static`, vanilla JS): catalogue, player, favourites, cart, license picker.

Media never leaves Telegram: covers, previews and license files are stored as Telegram
`file_id`s, and the server streams previews through a small proxy that supports HTTP `Range`,
so seeking in the player works.

## Security

The first version worked, but trusted the browser too much. What changed:

| Problem | Fix |
|---|---|
| The cart total came from the client, so the price could be edited | every price is read from the database; the client's numbers are ignored |
| The buyer ID came from the client | the buyer is taken from Telegram's signed `initData` (HMAC with the bot token, checked for freshness) |
| Payment webhooks were not authenticated | CryptoBot: HMAC-SHA256 over the raw body; NOWPayments: HMAC-SHA512 with the IPN secret |
| A retried webhook could deliver twice | the order is claimed with one atomic `pending → processing` update |
| `POST/DELETE /api/beats` were open | shared `X-Admin-Key` between bot and server |
| The public catalogue exposed license file ids | separate public schema without them |
| Tokens and server credentials in the code | everything in `.env`, see `.env.example` |

Each of these has a test that sends the forged request (`tests/test_security.py`).

## Run it locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # fill in BOT_TOKEN, ADMIN_API_KEY, payment keys

cd webapp && uvicorn server:app --reload --port 8000
cd bot && python bot.py
```

For a quick look in a normal browser, set `REQUIRE_INIT_DATA=0` (never in production).

```bash
pytest
```

## Deploy

`scripts/deploy.sh` sets up a systemd service behind Nginx on a fresh VPS. Server address
comes from `VPS_HOST`. Notes from running it on a real server, including the Telegram 409
conflict, Cloudflare tunnels and ngrok warnings, are in [`docs/ops`](docs/ops).

## Roadmap

- Alembic migrations instead of `create_all`
- Retry button for orders stuck in `failed`
- PayPal checkout
