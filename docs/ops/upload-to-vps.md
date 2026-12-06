# How to Upload Files to Your VPS

## Method 1: Using WinSCP (Easiest - GUI Tool) ⭐ RECOMMENDED

### Step 1: Download WinSCP
1. Go to: https://winscp.net/eng/download.php
2. Download and install WinSCP

### Step 2: Connect to VPS
1. Open WinSCP
2. Click "New Site"
3. Fill in:
   - **File protocol**: SFTP
   - **Host name**: `<VPS_IP>`
   - **Port number**: `22`
   - **User name**: `root`
4. Click "Save" (optional - to save for next time)
5. Click "Login"
6. Accept the server fingerprint if prompted

### Step 3: Upload Files
1. **Left side**: Your local computer files (navigate to your project folder)
2. **Right side**: VPS files (navigate to `/opt/kennylab`)
3. **Create directory on VPS**:
   - Right-click on right side → "New" → "Directory"
   - Name it: `kennylab`
   - Navigate into it
4. **Upload files**:
   - Select all files/folders from left side (your project)
   - Drag and drop to right side (VPS)
   - OR right-click → "Upload"
5. Wait for upload to complete

### Step 4: Set Permissions
1. Right-click on `quick_deploy.sh` → "Properties" → "Permissions"
2. Check "Execute" for Owner, Group, Others
3. Click "OK"

---

## Method 2: Using PowerShell SCP (Command Line)

### Step 1: Open PowerShell
- Press `Win + X` → Select "Windows PowerShell" or "Terminal"

### Step 2: Navigate to Your Project
```powershell
cd C:\Users\incorporealfaith\Downloads\kennylab\kennylab
```

### Step 3: Create Directory on VPS First
```powershell
ssh root@<VPS_IP> "mkdir -p /opt/kennylab"
```

### Step 4: Upload All Files
```powershell
# Upload entire project
scp -r * root@<VPS_IP>:/opt/kennylab/

# Or upload specific folders
scp -r webapp root@<VPS_IP>:/opt/kennylab/
scp -r bot root@<VPS_IP>:/opt/kennylab/
scp requirements.txt root@<VPS_IP>:/opt/kennylab/
scp *.sh root@<VPS_IP>:/opt/kennylab/
scp *.md root@<VPS_IP>:/opt/kennylab/
```


---

## Method 3: Using FileZilla (Alternative GUI)

### Step 1: Download FileZilla
1. Go to: https://filezilla-project.org/download.php?type=client
2. Download and install FileZilla Client

### Step 2: Connect
1. Open FileZilla
2. At the top, enter:
   - **Host**: `sftp://<VPS_IP>`
   - **Username**: `root`
   - **Port**: `22`
3. Click "Quickconnect"

### Step 3: Upload
1. **Left side**: Local site (your project folder)
2. **Right side**: Remote site (navigate to `/opt/kennylab`)
3. Select files/folders on left
4. Drag to right side or right-click → "Upload"

---

## Method 4: Using Git (If You Have a Repository)

### On VPS:
```bash
ssh root@<VPS_IP>
cd /opt
git clone <your-repo-url> kennylab
cd kennylab
```

---

## Method 5: Manual Copy-Paste (For Small Files)

### Using SSH:
```bash
# Connect to VPS
ssh root@<VPS_IP>

# Create directory
mkdir -p /opt/kennylab
cd /opt/kennylab

# Create file
nano filename.py

# Paste content, then:
# Ctrl+X to exit
# Y to save
# Enter to confirm
```

---

## After Uploading - Next Steps

Once files are uploaded, connect via SSH and run:

```bash
ssh root@<VPS_IP>
cd /opt/kennylab
chmod +x quick_deploy.sh
./quick_deploy.sh
```

---

## Troubleshooting

### "Permission denied" error
```bash
# On VPS, fix permissions:
chmod -R 755 /opt/kennylab
```

### "Connection refused" or "Connection timeout"
- Check if VPS is running
- Check firewall settings
- Try: `ping <VPS_IP>`

### Files not showing up
- Make sure you're in the right directory: `ls -la /opt/kennylab`
- Check if upload completed successfully

### Can't connect via SCP
- Make sure SSH is enabled on VPS
- Try using WinSCP or FileZilla instead (GUI tools are easier)

---

## Quick Checklist

- [ ] Files uploaded to `/opt/kennylab`
- [ ] All folders present: `webapp/`, `bot/`, `requirements.txt`
- [ ] `quick_deploy.sh` is executable
- [ ] Connected via SSH
- [ ] Ran deployment script

