# Fix: ngrok Warning Still Showing

If you're still seeing the ngrok warning page, follow these steps:

## Step 1: Stop All Running Servers

**Windows:**
- Press `Ctrl+C` in all terminal windows running the server/bot
- Or close the terminal windows

**Check if anything is still running:**
```bash
# Windows PowerShell
netstat -ano | findstr :8000
```

## Step 2: Clear Browser Cache

**Chrome/Edge:**
1. Press `Ctrl+Shift+Delete`
2. Select "Cached images and files"
3. Click "Clear data"

**Or use Incognito/Private mode:**
- Press `Ctrl+Shift+N` (Chrome) or `Ctrl+Shift+P` (Firefox)
- This bypasses cache completely

## Step 3: Verify Config Files

Make sure both config files show `http://localhost:8000`:

**webapp/config.py:**
```python
WEBAPP_URL = "http://localhost:8000"
```

**bot/config.py:**
```python
WEBAPP_URL = "http://localhost:8000"
```

## Step 4: Restart the Server

1. **Start the webapp:**
   ```bash
   cd webapp
   python -m uvicorn server:app --reload --host 0.0.0.0 --port 8000
   ```

2. **Wait for it to start** (you should see "Uvicorn running on http://0.0.0.0:8000")

## Step 5: Access Directly via Localhost

**IMPORTANT:** Don't use the Telegram bot link yet. Access directly:

1. Open a **new browser window** (or incognito mode)
2. Go to: **http://localhost:8000**
3. You should see the KENNYLAB interface (no ngrok warning)

## Step 6: If Still Seeing ngrok Warning

If you're accessing through Telegram:
- The bot button still has the old ngrok URL cached
- You need to restart the bot with the new config
- Or update the bot's webapp URL manually

**To update bot webapp URL:**
1. Stop the bot (if running)
2. Make sure `bot/config.py` has `WEBAPP_URL = "http://localhost:8000"`
3. Restart the bot: `python bot/bot.py`

**Note:** Telegram Web Apps require HTTPS. For local testing:
- Use `http://localhost:8000` in a regular browser
- For Telegram testing, you'll need ngrok or another HTTPS tunnel

## Quick Test

After restarting, test the API directly:
```
http://localhost:8000/api/beats
```

You should get JSON data, not an ngrok error page.

