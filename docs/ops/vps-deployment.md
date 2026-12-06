# KENNYLAB VPS Deployment Guide

## Quick Start

### 1. Connect to your VPS
```bash
ssh root@<VPS_IP>
```

### 2. Upload your project files

**Option A: Using SCP (from your local machine)**
```bash
# From your local machine, in the project directory
scp -r . root@<VPS_IP>:/opt/kennylab
```

**Option B: Using Git (recommended)**
```bash
# On VPS
cd /opt
git clone <your-repo-url> kennylab
cd kennylab
```

**Option C: Manual upload via SFTP**
- Use FileZilla or similar
- Connect to: `<VPS_IP>`
- Upload entire project to `/opt/kennylab`

### 3. Run deployment script
```bash
cd /opt/kennylab
chmod +x deploy.sh
./deploy.sh
```

### 4. Configure your app

Edit the config file:
```bash
nano /opt/kennylab/webapp/config.py
```

Update:
- `WEBAPP_URL` - Your domain or IP (e.g., `http://<VPS_IP>` or `https://yourdomain.com`)
- `BOT_TOKEN` - Your Telegram bot token (already set)
- `ADMIN_IDS` - Your Telegram user IDs (already set)

### 5. Set up SSL (Optional but recommended)

If you have a domain name:
```bash
certbot --nginx -d yourdomain.com
```

If you only have IP address, skip SSL for now.

### 6. Restart the service
```bash
systemctl restart kennylab
systemctl status kennylab
```

## Useful Commands

### Check service status
```bash
systemctl status kennylab
```

### View logs
```bash
journalctl -u kennylab -f
```

### Restart service
```bash
systemctl restart kennylab
```

### Stop service
```bash
systemctl stop kennylab
```

### Update code
```bash
cd /opt/kennylab
# Pull latest changes or upload new files
systemctl restart kennylab
```

### Check Nginx status
```bash
systemctl status nginx
nginx -t
```

## Firewall Setup

If you have a firewall, allow HTTP/HTTPS:
```bash
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 22/tcp  # SSH
ufw enable
```

## Troubleshooting

### Service won't start
```bash
# Check logs
journalctl -u kennylab -n 50

# Check if port is in use
netstat -tulpn | grep 8000

# Test manually
cd /opt/kennylab/webapp
source ../venv/bin/activate
uvicorn server:app --host 0.0.0.0 --port 8000
```

### Nginx errors
```bash
# Test config
nginx -t

# Check error log
tail -f /var/log/nginx/error.log
```

### Can't access from browser
1. Check firewall: `ufw status`
2. Check service: `systemctl status kennylab`
3. Check Nginx: `systemctl status nginx`
4. Test locally: `curl http://localhost:8000`

## Environment Variables

If you need to set environment variables (for CryptoBot, PayPal, etc.):
```bash
# Edit service file
nano /etc/systemd/system/kennylab.service

# Add under [Service]:
Environment="CRYPTOBOT_TOKEN=your_token"
Environment="PAYPAL_CLIENT_ID=your_id"
Environment="PAYPAL_CLIENT_SECRET=your_secret"

# Reload and restart
systemctl daemon-reload
systemctl restart kennylab
```

## Access Your App

- **HTTP**: `http://<VPS_IP>`
- **HTTPS** (if SSL configured): `https://yourdomain.com`

Update your Telegram bot's webapp URL in BotFather to point to your VPS!

