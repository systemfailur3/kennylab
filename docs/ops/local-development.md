# Local Development Guide - KENNYLAB

## Understanding the HTTPS Requirement

**Important:** Telegram Web Apps **require HTTPS**. This means:
- ✅ The webapp works fine at `http://localhost:8000` in a regular browser
- ❌ Telegram bot buttons cannot use `http://localhost:8000` (Telegram rejects it)

## Solution Options

### Option 1: Test Webapp Directly in Browser (Recommended for Local Dev)

1. **Start the webapp:**
   ```bash
   cd webapp
   python -m uvicorn server:app --reload --host 0.0.0.0 --port 8000
   ```

2. **Open in browser:**
   - Go to: **http://localhost:8000**
   - All features work except Telegram Web App integration

3. **Bot will show a message** instead of a button (since HTTP isn't allowed)

### Option 2: Use ngrok for Telegram Testing Only

If you need to test the Telegram Web App button:

1. **Install ngrok:**
   - Download from: https://ngrok.com/
   - Or: `choco install ngrok` (Windows) / `brew install ngrok` (Mac)

2. **Start your webapp:**
   ```bash
   cd webapp
   python -m uvicorn server:app --reload --host 0.0.0.0 --port 8000
   ```

3. **In a new terminal, start ngrok:**
   ```bash
   ngrok http 8000
   ```

4. **Copy the HTTPS URL** (e.g., `https://xxxx.ngrok-free.app`)

5. **Temporarily update config files:**
   - `webapp/config.py`: `WEBAPP_URL = "https://xxxx.ngrok-free.app"`
   - `bot/config.py`: `WEBAPP_URL = "https://xxxx.ngrok-free.app"`

6. **Restart both services:**
   - Restart webapp
   - Restart bot

7. **Test in Telegram** - the button will work now

8. **After testing, revert to localhost:**
   - Change both configs back to `http://localhost:8000`
   - Restart services

### Option 3: Use Local HTTPS (Advanced)

You can set up local HTTPS with self-signed certificates, but this is more complex and Telegram may still reject self-signed certs.

## Current Bot Behavior

The bot has been updated to handle HTTP URLs gracefully:
- If `WEBAPP_URL` starts with `https://` → Shows Web App button
- If `WEBAPP_URL` starts with `http://` → Shows text message with URL

## Quick Start for Local Development

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Start webapp:**
   ```bash
   cd webapp
   python -m uvicorn server:app --reload --host 0.0.0.0 --port 8000
   ```

3. **Start bot (optional, for admin commands):**
   ```bash
   cd bot
   python bot.py
   ```

4. **Access webapp:**
   - Browser: **http://localhost:8000**
   - All features work except Telegram Web App button

## Testing Checklist

- [ ] Webapp loads at `http://localhost:8000`
- [ ] API endpoints work: `http://localhost:8000/api/beats`
- [ ] No ngrok warnings in browser
- [ ] Bot responds to commands (if running)
- [ ] Bot shows URL message instead of button (expected for HTTP)

## Production Deployment

For production, you'll need:
1. A domain with SSL certificate (HTTPS)
2. Update `WEBAPP_URL` in both configs to your production URL
3. Deploy webapp to a server (e.g., Heroku, DigitalOcean, AWS)
4. Set up proper webhooks for CryptoBot/PayPal

