# PowerShell script to upload files to VPS
# Run this from your project directory

Write-Host "🚀 KENNYLAB VPS Upload Script" -ForegroundColor Cyan
Write-Host ""

$VPS_IP = $env:VPS_HOST
$VPS_USER = "root"
$VPS_PATH = "/opt/kennylab"
$PROJECT_DIR = Get-Location

Write-Host "VPS Details:" -ForegroundColor Yellow
Write-Host "  IP: $VPS_IP"
Write-Host "  User: $VPS_USER"
Write-Host "  Remote Path: $VPS_PATH"
Write-Host "  Local Path: $PROJECT_DIR"
Write-Host ""

# Check if SCP is available
$scpAvailable = Get-Command scp -ErrorAction SilentlyContinue
if (-not $scpAvailable) {
    Write-Host "❌ SCP not found. Please use WinSCP or FileZilla instead." -ForegroundColor Red
    Write-Host ""
    Write-Host "Download WinSCP: https://winscp.net/eng/download.php" -ForegroundColor Yellow
    pause
    exit
}

Write-Host "📁 Creating directory on VPS..." -ForegroundColor Green
ssh "${VPS_USER}@${VPS_IP}" "mkdir -p $VPS_PATH" 2>&1 | Out-Null

Write-Host "📤 Uploading files..." -ForegroundColor Green
Write-Host ""

# Upload files
$filesToUpload = @(
    "webapp",
    "bot",
    "requirements.txt",
    "*.sh",
    "*.md",
    "*.bat",
    "*.ps1"
)

foreach ($item in $filesToUpload) {
    if (Test-Path $item) {
        Write-Host "   Uploading: $item" -ForegroundColor Gray
        scp -r $item "${VPS_USER}@${VPS_IP}:${VPS_PATH}/" 2>&1 | Out-Null
    }
}

Write-Host ""
Write-Host "✅ Upload complete!" -ForegroundColor Green
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Yellow
Write-Host "1. Connect to VPS: ssh ${VPS_USER}@${VPS_IP}"
Write-Host "2. Run: cd $VPS_PATH"
Write-Host "3. Run: chmod +x quick_deploy.sh"
Write-Host "4. Run: ./quick_deploy.sh"
Write-Host ""

pause

