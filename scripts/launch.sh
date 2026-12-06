#!/bin/bash
# Launch script for KENNYLAB on VPS

APP_DIR="/opt/kennylab"

echo "🚀 Launching KENNYLAB..."
echo ""

# Check if service exists
if systemctl is-active --quiet kennylab; then
    echo "✅ Service is already running!"
    echo ""
    echo "Status:"
    systemctl status kennylab --no-pager -l | head -10
    echo ""
    echo "View logs: journalctl -u kennylab -f"
    echo "Restart: systemctl restart kennylab"
    echo "Stop: systemctl stop kennylab"
else
    echo "⚠️  Service not found. Running deployment..."
    cd $APP_DIR
    chmod +x quick_deploy.sh
    ./quick_deploy.sh
fi

