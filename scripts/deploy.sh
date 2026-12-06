#!/bin/bash
# KENNYLAB VPS Deployment Script

set -e

echo "🚀 Starting KENNYLAB deployment..."

# Update system
echo "📦 Updating system packages..."
apt-get update
apt-get upgrade -y

# Install Python and dependencies
echo "🐍 Installing Python and dependencies..."
apt-get install -y python3 python3-pip python3-venv nginx certbot python3-certbot-nginx git

# Create app directory
APP_DIR="/opt/kennylab"
echo "📁 Creating app directory at $APP_DIR..."
mkdir -p $APP_DIR
cd $APP_DIR

# Copy project files (assuming we're running from project root)
echo "📋 Copying project files..."
# This will be run from the project directory
cp -r webapp $APP_DIR/
cp -r bot $APP_DIR/
cp requirements.txt $APP_DIR/

# Create virtual environment
echo "🔧 Setting up Python virtual environment..."
python3 -m venv venv
source venv/bin/activate

# Install Python dependencies
echo "📦 Installing Python packages..."
pip install --upgrade pip
pip install -r requirements.txt

# Create systemd service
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

# Configure Nginx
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
        
        # WebSocket support (if needed)
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
EOF

# Enable site
ln -sf /etc/nginx/sites-available/kennylab /etc/nginx/sites-enabled/
rm -f /etc/nginx/sites-enabled/default

# Test and reload Nginx
nginx -t
systemctl reload nginx

# Start and enable service
echo "🚀 Starting services..."
systemctl daemon-reload
systemctl enable kennylab
systemctl start kennylab

echo "✅ Deployment complete!"
echo ""
echo "📝 Next steps:"
echo "1. Update webapp/config.py with your domain name"
echo "2. Set up SSL with: certbot --nginx -d your-domain.com"
echo "3. Check service status: systemctl status kennylab"
echo "4. View logs: journalctl -u kennylab -f"

