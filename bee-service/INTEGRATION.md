# Bee Service - Mobile Integration Guide

This guide covers integrating Bee Service with iOS, Android, and cross-platform mobile apps.

---

## ⚠️ Platform Limitations

### macOS: Write-Only Mode

On macOS, BLE notifications require pairing which CoreBluetooth doesn't support.
The service can **send commands** but **cannot receive responses**.

| Feature | macOS | Linux |
|---------|-------|-------|
| Scan for devices | ✅ | ✅ |
| Connect | ✅ | ✅ |
| Send commands (start/stop/poweroff) | ✅ | ✅ |
| Receive notifications | ❌ | ✅ |
| Get battery/status/device info | ❌ | ✅ |
| Audio streaming | ❌ | ✅ |

**Recommendation**: For full functionality, run Bee Service on Linux (Raspberry Pi, server, etc.)

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    Mobile App (UI)                          │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐ │
│  │   iOS App   │  │ Android App │  │ React Native/Flutter│ │
│  │   (Swift)   │  │  (Kotlin)   │  │   (TypeScript/Dart) │ │
│  └──────┬──────┘  └──────┬──────┘  └──────────┬──────────┘ │
│         │                │                    │             │
│         └────────────────┼────────────────────┘             │
│                          │                                  │
│                    BeeServiceClient                         │
│                    (REST + WebSocket)                       │
└──────────────────────────┼──────────────────────────────────┘
                           │ HTTP/WS
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                    Bee Service                              │
│                 (Python/FastAPI)                            │
│                                                             │
│  ┌──────────┐  ┌──────────────┐  ┌────────────────────────┐│
│  │   BLE    │  │ Transcription│  │    LLM Processing      ││
│  │  Device  │  │   (Whisper)  │  │ (Ollama/Remote/Cloud)  ││
│  └──────────┘  └──────────────┘  └────────────────────────┘│
└─────────────────────────────────────────────────────────────┘
```

## Quick Start

### 1. Start the Service

```bash
cd bee-service

# Option A: Local development
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000

# Option B: Docker
docker-compose up -d
```

### 2. Find Service IP

```bash
# macOS
ipconfig getifaddr en0

# Linux
hostname -I | awk '{print $1}'
```

### 3. Test Connection

```bash
curl http://YOUR_IP:8000/api/v1/health
```

---

## Client SDKs

### TypeScript (React Native / Web)

```typescript
import { BeeServiceClient } from './BeeServiceClient';

const client = new BeeServiceClient('http://192.168.1.100:8000');

// Connect to device
await client.device.connect();

// Start recording
const { recording_id } = await client.recordings.start();

// Stop recording
const result = await client.recordings.stop();

// Transcribe
const transcript = await client.transcripts.create(recording_id);

// Get AI summary
const summary = await client.llm.summarize(transcript.text);
```

### Swift (iOS)

```swift
let client = BeeServiceClient(baseURL: "http://192.168.1.100:8000")

// Connect to device
try await client.device.connect()

// Start recording
let result = try await client.recordings.start()

// Get summary
let summary = try await client.llm.summarize(text: transcriptText)
```

### Kotlin (Android)

```kotlin
val client = BeeServiceClient("http://192.168.1.100:8000")

// Connect to device
client.device.connect()

// Start recording
val result = client.recordings.start()

// Get insights
val insights = client.llm.insights(transcriptText)
```

---

## WebSocket Events

Connect to `ws://HOST:8000/ws/events` for real-time updates.

### TypeScript Example

```typescript
const client = new BeeServiceClient('http://192.168.1.100:8000');

// Connect to WebSocket
await client.connectEvents();

// Listen for events
client.onEvent((event) => {
  switch (event.type) {
    case 'battery_update':
      console.log(`Battery: ${event.data.level}%`);
      break;
    case 'device_state_change':
      console.log(`State: ${event.data.state}`);
      break;
    case 'button_double_press':
      console.log('Button pressed!');
      break;
  }
});
```

### Event Types

| Event | Data | Description |
|-------|------|-------------|
| `device_connected` | `{address}` | Device connected |
| `device_disconnected` | `{}` | Device disconnected |
| `battery_update` | `{level, charging}` | Battery changed |
| `button_double_press` | `{action}` | Button pressed |
| `button_hold` | `{pressed}` | Button held |
| `device_state_change` | `{state, codec}` | Recording state |
| `audio_chunk` | `{size}` | Audio received |

---

## Running LLM on Phone

You can run a local LLM on your phone and connect it to Bee Service.

### Setup Phone as LLM Provider

1. Install a local LLM app on your phone:
   - **iOS**: [MLC Chat](https://apps.apple.com/app/mlc-chat/id6448482937)
   - **Android**: [MLC LLM](https://github.com/mlc-ai/mlc-llm)

2. Start the LLM server on your phone (usually exposes port 8080)

3. Register the phone as a provider:

```bash
curl -X POST http://localhost:8000/api/v1/llm/providers \
  -H "Content-Type: application/json" \
  -d '{
    "type": "remote",
    "name": "my-phone",
    "base_url": "http://192.168.1.101:8080",
    "device_name": "iPhone",
    "set_active": true
  }'
```

### Phone LLM Server API

If building your own phone LLM server, implement these endpoints:

```
GET  /health
Response: {"status": "ok"}

GET  /info
Response: {"model": "llama-3.2-1b", "device": "iPhone 15"}

POST /generate
Request:  {"messages": [{"role": "user", "content": "..."}], "temperature": 0.7}
Response: {"content": "...", "model": "...", "usage": {...}}

POST /generate/stream
Request:  {"messages": [...], "temperature": 0.7}
Response: Server-Sent Events with text chunks
```

---

## Deployment Options

### Option 1: Run on Mac (Development)

```bash
cd bee-service
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### Option 2: Docker (Any Platform)

```bash
docker-compose up -d
```

### Option 3: Raspberry Pi (Always-On)

```bash
# Install dependencies
sudo apt-get install bluez bluetooth

# Run service
docker-compose up -d
```

### Option 4: Run Service on Phone

The service can also run directly on an Android phone using Termux:

```bash
# In Termux
pkg install python
pip install uvicorn fastapi sqlmodel bleak
cd bee-service
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

---

## Network Configuration

### Local Network

Both phone app and service must be on the same WiFi network.

```
Phone App ──── WiFi ──── Mac/Server running Bee Service
                              │
                         Bluetooth
                              │
                         Bee Device
```

### mDNS Discovery (Optional)

Register the service with Bonjour/mDNS:

```bash
# macOS
dns-sd -R "Bee Service" _bee._tcp local 8000
```

Then discover from mobile app using service type `_bee._tcp`.

---

## Security Considerations

### Local Network Only (Recommended)

Keep the service on your local network. Don't expose to the internet.

### API Key (Optional)

Add authentication if needed:

```python
# In app/core/config.py
API_KEY: str = "your-secret-key"
```

```python
# In app/api/deps.py
def verify_api_key(x_api_key: str = Header(...)):
    if x_api_key != settings.API_KEY:
        raise HTTPException(status_code=403)
```

### HTTPS (For Remote Access)

Use a reverse proxy like nginx or Caddy with SSL certificates.

---

## Troubleshooting

### Can't Connect from Phone

1. Check both devices are on same WiFi
2. Check firewall allows port 8000
3. Try `curl http://YOUR_IP:8000/api/v1/health` from another device

### BLE Not Working

1. Ensure Bluetooth is enabled on the server
2. Check the Bee device is in pairing mode (5x button press)
3. On Linux, ensure user is in `bluetooth` group

### LLM Provider Unavailable

1. Check Ollama is running: `curl http://localhost:11434/api/tags`
2. For remote LLM, ensure phone is on same network
3. Check provider health: `GET /api/v1/health/llm`

---

## API Reference

Full API documentation available at:
- **Swagger UI**: `http://HOST:8000/docs`
- **ReDoc**: `http://HOST:8000/redoc`
- **OpenAPI JSON**: `http://HOST:8000/api/v1/openapi.json`

Generate typed clients:
```bash
./scripts/generate_clients.sh
```
