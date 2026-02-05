#!/data/data/com.termux/files/usr/bin/bash
# Bee Service - Android Setup Script
# Run this in Termux to set up everything

set -e

echo "=================================="
echo "Bee Service - Android Setup"
echo "=================================="
echo ""

# Update packages
echo "[1/5] Updating packages..."
pkg update -y
pkg upgrade -y

# Install dependencies
echo "[2/5] Installing dependencies..."
pkg install -y python git clang libffi openssl

# Install Python packages
echo "[3/5] Installing Python packages..."
pip install --upgrade pip
pip install fastapi uvicorn bleak pydantic-settings aiosqlite

# Request storage permission
echo "[4/5] Setting up storage..."
termux-setup-storage

# Create data directory
echo "[5/5] Creating data directory..."
mkdir -p ~/bee-data/recordings

echo ""
echo "=================================="
echo "Setup complete!"
echo "=================================="
echo ""
echo "To start the server:"
echo "  python bee_server.py"
echo ""
echo "Then access from your computer:"
echo "  http://YOUR_PHONE_IP:8000/docs"
echo ""
echo "Find your IP with:"
echo "  ip addr show wlan0 | grep inet"
echo ""
