# Launch Guide - Cloudflare Tunnel

Your project is now configured to use the Cloudflare tunnel URL:
**https://feat-influences-ons-distinguished.trycloudflare.com**

## Prerequisites

1. **Cloudflare Tunnel running** - Make sure your Cloudflare tunnel is active and pointing to `localhost:8000`
2. **Python dependencies installed** - Run `pip install -r requirements.txt` if not already done

## Launch Steps

### Step 1: Start the Webapp Server

Open a terminal and run:

```bash
cd webapp
python -m uvicorn server:app --reload --host 0.0.0.0 --port 8000
```

**Or use the startup script:**
- Windows: `start_webapp.bat`
- Linux/Mac: `./start_webapp.sh`

The server should start on `http://localhost:8000`

### Step 2: Ensure Cloudflare Tunnel is Running

Make sure your Cloudflare tunnel is active and forwarding to `localhost:8000`.

**If using Cloudflare Tunnel CLI:**
```bash
cloudflared tunnel --url http://localhost:8000
```

**If using a different method**, ensure the tunnel is active and pointing to port 8000.

### Step 3: Start the Telegram Bot

Open a **second terminal** and run:

```bash
cd bot
python bot.py
```

**Or use the startup script:**
- Windows: `start_bot.bat`
- Linux/Mac: `./start_bot.sh`

### Step 4: Test

1. **Test the webapp directly:**
   - Open browser: https://feat-influences-ons-distinguished.trycloudflare.com
   - You should see the KENNYLAB interface

2. **Test the Telegram bot:**
   - Send `/start` to your bot
   - You should see the welcome message with "Open KENNYLAB" button
   - The button should work and open the webapp in Telegram

## Configuration Files Updated

✅ `webapp/config.py` - Updated with Cloudflare URL
✅ `bot/config.py` - Updated with Cloudflare URL

## Important Notes

### Cloudflare Tunnel URL Changes

⚠️ **Note:** Cloudflare tunnel URLs (trycloudflare.com) are **temporary** and change when:
- You restart the tunnel
- The tunnel session expires
- You create a new tunnel

**If your URL changes:**
1. Update `webapp/config.py` with the new URL
2. Update `bot/config.py` with the new URL
3. Restart both services

### For Permanent Solution

For a permanent URL, consider:
1. **Named Cloudflare Tunnel** - Set up a named tunnel with a custom domain
2. **Production deployment** - Deploy to a server with a permanent domain
3. **Keep-alive script** - Use a script to keep the tunnel active

## Troubleshooting

### Webapp Not Accessible

- Check that the webapp server is running on port 8000
- Verify Cloudflare tunnel is active and forwarding correctly
- Check tunnel logs for errors

### Bot Button Not Working

- Verify the URL in both config files matches your Cloudflare URL
- Make sure the URL starts with `https://`
- Restart the bot after changing config

### Tunnel Disconnected

If the tunnel disconnects:
1. Restart the Cloudflare tunnel
2. Get the new URL
3. Update both config files
4. Restart both services

## Quick Launch Commands

**Terminal 1 (Webapp):**
```bash
cd webapp && python -m uvicorn server:app --reload --host 0.0.0.0 --port 8000
```

**Terminal 2 (Cloudflare Tunnel - if using CLI):**
```bash
cloudflared tunnel --url http://localhost:8000
```

**Terminal 3 (Bot):**
```bash
cd bot && python bot.py
```

## Current Configuration

- **Webapp URL:** https://feat-influences-ons-distinguished.trycloudflare.com
- **Local Server:** http://localhost:8000
- **Bot Token:** Configured in both config files

Everything is ready to launch! 🚀

