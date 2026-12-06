# KENNYLAB VPS - Quick Commands Guide

## 🚀 First Time Launch

```bash
# Connect to VPS
ssh root@<VPS_IP>

# Navigate to app directory
cd /opt/kennylab

# Make scripts executable (if not already)
chmod +x quick_deploy.sh launch.sh update_vps.sh

# Launch the app
./launch.sh
```

Or manually:
```bash
cd /opt/kennylab
./quick_deploy.sh
```

---

## 📊 Check Status

```bash
# Check if service is running
systemctl status kennylab

# View live logs
journalctl -u kennylab -f

# Check last 50 lines of logs
journalctl -u kennylab -n 50
```

---

## 🔄 Update After Code Changes

### Step 1: Upload New Files
Use WinSCP or SCP to upload updated files to `/opt/kennylab`

### Step 2: Update on VPS
```bash
# Connect to VPS
ssh root@<VPS_IP>

# Navigate to app
cd /opt/kennylab

# Run update script
./update_vps.sh
```

Or manually:
```bash
cd /opt/kennylab
systemctl restart kennylab
systemctl status kennylab
```

---

## 🛠️ Common Commands

### Restart Service
```bash
systemctl restart kennylab
```

### Stop Service
```bash
systemctl stop kennylab
```

### Start Service
```bash
systemctl start kennylab
```

### View Logs
```bash
# Live logs (press Ctrl+C to exit)
journalctl -u kennylab -f

# Last 100 lines
journalctl -u kennylab -n 100

# Logs from today
journalctl -u kennylab --since today
```

### Check if App is Running
```bash
# Check service
systemctl is-active kennylab

# Test HTTP endpoint
curl http://localhost:8000

# Check from browser
# http://<VPS_IP>
```

---

## 🔧 Update Workflow

### When I Fix Something:

1. **I update files** (CSS, JS, Python, etc.)

2. **You upload new files** to VPS:
   - Use WinSCP
   - Upload to `/opt/kennylab`
   - Replace old files with new ones

3. **Run update script**:
   ```bash
   ssh root@<VPS_IP>
   cd /opt/kennylab
   ./update_vps.sh
   ```

4. **Done!** Changes are live

---

## 📝 Quick Update Checklist

- [ ] Files uploaded to `/opt/kennylab`
- [ ] Connected via SSH
- [ ] Ran `./update_vps.sh` or `systemctl restart kennylab`
- [ ] Checked status: `systemctl status kennylab`
- [ ] Tested in browser: `http://<VPS_IP>`

---

## 🐛 Troubleshooting

### Service won't start
```bash
# Check logs for errors
journalctl -u kennylab -n 50

# Test manually
cd /opt/kennylab/webapp
source ../venv/bin/activate
uvicorn server:app --host 0.0.0.0 --port 8000
```

### Changes not showing
```bash
# Hard restart
systemctl stop kennylab
systemctl start kennylab
systemctl status kennylab

# Clear browser cache (Ctrl+F5)
```

### Port already in use
```bash
# Find what's using port 8000
netstat -tulpn | grep 8000

# Kill process if needed
kill -9 <PID>
```

---

## 🌐 Access Your App

- **Local (on VPS)**: `http://localhost:8000`
- **External**: `http://<VPS_IP>`
- **With domain**: `https://yourdomain.com` (if SSL configured)

---

## 💡 Pro Tips

1. **Always check logs after updates**: `journalctl -u kennylab -n 20`
2. **Test before uploading**: Make sure files work locally first
3. **Backup before major updates**: `cp -r /opt/kennylab /opt/kennylab.backup`
4. **Use `-f` flag for live logs**: `journalctl -u kennylab -f` (great for debugging)

