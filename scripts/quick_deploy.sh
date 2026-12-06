#!/bin/bash
# Quick deployment script - run this ON the VPS after uploading files

set -e

APP_DIR="/opt/kennylab"
cd $APP_DIR

echo "🔧 Setting up virtual environment..."
if [ ! -d "venv" ]; then
    python3 -m venv venv
fi
source venv/bin/activate

echo "📦 Installing dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

echo "⚙️  Creating systemd service..."
cat > /etc/systemd/system/kennylab.service <<EOF
[Unit]
Description=KENNYLAB WebApp
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=$APP_DIR/webapp
Environment="PATH=$APP_DIR/venv/bin"
ExecStart=$APP_DIR/venv/bin/uvicorn server:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

echo "🌐 Configuring Nginx..."
cat > /etc/nginx/sites-available/kennylab <<EOF
server {
    listen 80;
    server_name _;

    client_max_body_size 100M;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
EOF

ln -sf /etc/nginx/sites-available/kennylab /etc/nginx/sites-enabled/
rm -f /etc/nginx/sites-enabled/default 2>/dev/null || true

echo "🚀 Starting services..."
systemctl daemon-reload
systemctl enable kennylab
systemctl restart kennylab
systemctl restart nginx

echo "✅ Deployment complete!"
echo ""
echo "📊 Service status:"
systemctl status kennylab --no-pager -l

echo ""
echo "🌐 Your app should be available at: http://$VPS_HOST"
echo "📝 Update webapp/config.py with your domain/IP in WEBAPP_URL"

