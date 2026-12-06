#!/bin/bash
# Update script - run this on VPS after uploading new files

APP_DIR="/opt/kennylab"
cd $APP_DIR

echo "🔄 Updating KENNYLAB..."
echo ""

# Update Python dependencies if requirements.txt changed
echo "📦 Checking dependencies..."
source venv/bin/activate
pip install -r requirements.txt --quiet

# Restart service
echo "🔄 Restarting service..."
systemctl restart kennylab

# Wait a moment
sleep 2

# Check status
echo ""
echo "📊 Service status:"
if systemctl is-active --quiet kennylab; then
    echo "✅ Service is running!"
    echo ""
    systemctl status kennylab --no-pager -l | head -15
else
    echo "❌ Service failed to start!"
    echo ""
    echo "Check logs:"
    journalctl -u kennylab -n 30 --no-pager
fi

echo ""
echo "🌐 App should be available at: http://$VPS_HOST"

