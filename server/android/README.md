# Bee Service on Android

Run Bee Service directly on your Android phone for **full BLE functionality**.

## Why Android?

| Feature | Android | macOS |
|---------|---------|-------|
| Connect to Bee | ✅ | ✅ |
| Send commands | ✅ | ✅ |
| Receive notifications | ✅ | ❌ |
| Get battery/status | ✅ | ❌ |
| Audio streaming | ✅ | ❌ |
| WebSocket events | ✅ | ❌ |

## Quick Start (5 minutes)

### 1. Install Termux

Download from **F-Droid** (recommended):
https://f-droid.org/packages/com.termux/

### 2. Open Termux and Run

```bash
# One-liner setup
pkg update -y && pkg install -y python && pip install fastapi uvicorn bleak && curl -O https://raw.githubusercontent.com/YOUR_REPO/bee-service/main/android/bee_server.py && python bee_server.py
```

### Or Step by Step

```bash
# Update packages
pkg update && pkg upgrade -y

# Install Python
pkg install python -y

# Install dependencies
pip install fastapi uvicorn bleak pydantic-settings

# Download the server
curl -O https://raw.githubusercontent.com/YOUR_REPO/bee-service/main/android/bee_server.py

# Run it
python bee_server.py
```

### 3. Find Your Phone's IP

```bash
ip addr show wlan0 | grep "inet "
```

Look for something like `192.168.1.105`

### 4. Access the API

From your computer's browser:
```
http://192.168.1.105:8000/docs
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Service info |
| `/health` | GET | Health check |
| `/scan` | POST | Scan for Bee device |
| `/connect` | POST | Connect to Bee |
| `/disconnect` | POST | Disconnect |
| `/status` | GET | Get device status |
| `/start` | POST | Start recording |
| `/stop` | POST | Stop recording |
| `/poweroff` | POST | Power off device |
| `/ws` | WS | Real-time events |

## Usage Examples

### From Command Line (on your computer)

```bash
# Scan for device
curl -X POST http://PHONE_IP:8000/scan

# Connect
curl -X POST http://PHONE_IP:8000/connect

# Get status
curl http://PHONE_IP:8000/status

# Start recording
curl -X POST http://PHONE_IP:8000/start

# Stop recording
curl -X POST http://PHONE_IP:8000/stop
```

### From Python

```python
import requests

BASE = "http://192.168.1.105:8000"

# Connect to Bee
requests.post(f"{BASE}/connect")

# Get status
status = requests.get(f"{BASE}/status").json()
print(f"Battery: {status['battery_level']}%")

# Start recording
requests.post(f"{BASE}/start")
```

### WebSocket Events

```javascript
const ws = new WebSocket('ws://192.168.1.105:8000/ws');

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  console.log('Event:', data.type, data.data);
};

// Events: button_double_press, button_hold, device_state, battery_update, charging
```

## Keep Server Running

### Option 1: Termux Wake Lock

```bash
termux-wake-lock
python bee_server.py
```

### Option 2: Run in Background

```bash
nohup python bee_server.py > bee.log 2>&1 &
```

### Option 3: Termux:Boot (Auto-start)

1. Install Termux:Boot from F-Droid
2. Create startup script:
```bash
mkdir -p ~/.termux/boot
echo "python ~/bee_server.py" > ~/.termux/boot/start-bee.sh
chmod +x ~/.termux/boot/start-bee.sh
```

## Troubleshooting

### "Permission denied" for Bluetooth

Grant Termux Bluetooth permission:
```bash
# In Termux
termux-setup-storage
```
Then go to Android Settings → Apps → Termux → Permissions → enable Nearby devices

### Can't find Bee device

1. Make sure Bee is in pairing mode (press button 5x)
2. LED should flash blue-green
3. Try scanning again

### Connection drops

- Keep phone screen on
- Use `termux-wake-lock`
- Disable battery optimization for Termux

### Can't connect from computer

1. Both devices must be on same WiFi
2. Check phone IP: `ip addr show wlan0`
3. Check firewall isn't blocking port 8000

## Architecture

```
┌─────────────────────────────────────┐
│           Your Computer              │
│  ┌─────────────────────────────────┐│
│  │   Browser / App / Script        ││
│  │   http://PHONE_IP:8000          ││
│  └──────────────┬──────────────────┘│
└─────────────────┼───────────────────┘
                  │ WiFi
                  ▼
┌─────────────────────────────────────┐
│          Android Phone               │
│  ┌─────────────────────────────────┐│
│  │   Bee Service (FastAPI)         ││
│  │   - Full BLE support            ││
│  │   - Notifications ✓             ││
│  │   - Audio streaming ✓           ││
│  └──────────────┬──────────────────┘│
└─────────────────┼───────────────────┘
                  │ Bluetooth
                  ▼
┌─────────────────────────────────────┐
│          Bee Pioneer                 │
│  - Recording                         │
│  - Audio capture                     │
└─────────────────────────────────────┘
```

## Next Steps

Once the server is running, you can:

1. **Build a mobile app** that connects to the API
2. **Add transcription** with Whisper (requires more setup)
3. **Run local LLM** on the phone for summaries
4. **Stream to your computer** for processing

## Files

- `bee_server.py` - Single-file server (copy this to your phone)
- `setup.sh` - Setup script for Termux
