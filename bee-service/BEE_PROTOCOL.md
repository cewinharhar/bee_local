# Bee Pioneer FastAPI Server - Implementation Contract

**Date**: 2026-02-05
**Status**: Protocol reverse-engineered, write-only mode working on macOS
**Source**: Decompiled Android APK v1.0.1 + live device testing

---

## Executive Summary

Build a FastAPI server that provides HTTP endpoints for controlling a Bee Pioneer BLE device. The server will use the `bleak` Python library for BLE communication.

**Important Limitation**: On macOS, BLE notifications require pairing which CoreBluetooth doesn't properly support. The server can **send commands** but **cannot receive responses/notifications**. For full functionality, run on Linux.

---

## Device Information

| Property | Value |
|----------|-------|
| Device Name | `Bee` |
| macOS Address | `FC3C1693-3BCC-5558-1311-BF2C84B8BA11` (UUID format) |
| Android Address | `C4:3E:05:F6:F8:91` (MAC format) |
| Manufacturer ID | `0xBEEE` |
| Device ID | `DBAE5EC0627A261B` |
| Advertised Service | `0xD5C4` (16-bit short form) |

---

## BLE UUIDs

```python
# Primary Service
SERVICE_UUID = "03d5d5c4-a86c-11ee-9d89-8f2089a49e7e"

# Control Characteristic - Commands and Responses
# Properties: write-without-response, write, notify
CONTROL_CHAR_UUID = "05e1f93c-d8d0-5ed8-dd88-379e4c1a3e3e"

# Audio Characteristic - Audio Stream Data
# Properties: notify
AUDIO_CHAR_UUID = "b189a505-a86c-11ee-a5fb-8f2089a49e7e"

# Client Characteristic Configuration Descriptor (for enabling notifications)
CCCD_UUID = "00002902-0000-1000-8000-00805f9b34fb"

# Nordic DFU Service (for firmware updates - not needed for normal operation)
DFU_SERVICE_UUID = "8d53dc1d-1db7-4cd3-868b-8a527460aa84"
```

---

## Command Protocol

### Packet Format

**Request (Client → Device)**:
```
[CMD_LO][CMD_HI][PAYLOAD...]
```
- Bytes 0-1: Command code (16-bit little-endian)
- Bytes 2+: Optional payload

**Response (Device → Client)** via notifications:
```
[MSG_LO][MSG_HI][PAYLOAD...]
```
- Bytes 0-1: Message type (16-bit little-endian)
- Bytes 2+: Response data

### Command Codes

| Command | Code (Hex) | Code (Bytes LE) | Payload | Description |
|---------|------------|-----------------|---------|-------------|
| GetDeviceID | `0xC00E` | `0E C0` | None | Returns 8-byte device ID |
| GetFirmwareVersion | `0xC005` | `05 C0` | None | Returns version (3 bytes) |
| GetBatteryAndChargeState | `0xC00F` | `0F C0` | None | Returns level + charging |
| GetDeviceState | `0xC00A` | `0A C0` | None | Returns state + codec |
| SetDeviceState | `0xC006` | `06 C0 XX` | 1 byte | 0x00=mute, 0x01=unmute |
| PowerOff | `0xC007` | `07 C0` | None | Powers off device |
| GetBitrate | `0xC009` | `09 C0` | None | Returns audio bitrate |
| GetTxLevel | `0xC002` | `02 C0` | None | Returns TX power level |
| GetChargingSpeed | `0xC004` | `04 C0` | None | Returns charging speed |

### Response Codes (same as command codes)

| Response | Code | Payload | Description |
|----------|------|---------|-------------|
| DeviceID | `0xC00E` | 8 bytes | Hex device identifier |
| FirmwareVersion | `0xC005` | 3 bytes | major, minor, patch |
| BatteryAndLevel | `0xC00F` | 2 bytes | level (0-100), charging (0/1) |
| DeviceState | `0xC00A` | 2 bytes | state enum, codec enum |
| SetDeviceStateResponse | `0xC006` | 1 byte | 0x00=muted, other=unmuted |
| Bitrate | `0xC009` | 4 bytes | Little-endian uint32 |

### Event Codes (unsolicited notifications)

| Event | Code (Hex) | Payload | Trigger |
|-------|------------|---------|---------|
| Error | `0x8000` | None | Generic error |
| InvalidParam | `0x8001` | None | Invalid parameter |
| UnknownMessage | `0x8002` | None | Unknown command |
| ButtonDoublePress | `0x8003` | None | User double-pressed button |
| ButtonHold | `0x8004` | 1 byte | 0x01=pressed, 0x00=released |
| DeviceState | `0x8005` | 2 bytes | State changed (state, codec) |
| BatteryLevel | `0x8006` | 1 byte | Battery level changed |
| Charging | `0x8007` | 1 byte | Charging state changed |

### Enumerations

**DeviceState**:
```python
class DeviceState(IntEnum):
    MUTE = 0           # Not recording
    RECORDING = 1      # Actively recording
    SLEEP_HW_VAD = 2   # Hardware voice activity detection sleep
    POWER_OFF = 3      # Powered off
    SLEEP_SW_VAD = 4   # Software voice activity detection sleep
```

**CodecType**:
```python
class CodecType(IntEnum):
    OPUS = 0
    AAC = 1
```

---

## Audio Streaming Protocol

Audio data arrives on the Audio Characteristic as fragmented frames.

### Audio Frame Header (2 bytes)
```
Byte 0: [Frame ID (bits 0-2)] [Frame Size bits 0-4 (bits 3-7)]
Byte 1: [Frame Size bits 5-12]
```

**Decoding**:
```python
def decode_audio_header(data: bytes) -> tuple[int, int]:
    frame_id = data[0] & 0x07           # Bits 0-2
    frame_size = (data[0] >> 3) | (data[1] << 5)  # 13 bits
    return frame_id, frame_size
```

### Frame Reassembly
- Frames may span multiple BLE notifications
- Use `frame_id` to track fragments (0-7, wraps around)
- Accumulate data until `frame_size` bytes received
- Audio is OPUS or AAC encoded (check DeviceState.codec)

---

## Python Code Examples

### Encoding Commands

```python
def encode_command(code: int, payload: bytes = b'') -> bytes:
    """Encode a command for sending to the device"""
    return bytes([code & 0xFF, (code >> 8) & 0xFF]) + payload

# Examples
CMD_GET_DEVICE_ID = encode_command(0xC00E)           # b'\x0e\xc0'
CMD_GET_BATTERY = encode_command(0xC00F)             # b'\x0f\xc0'
CMD_MUTE = encode_command(0xC006, b'\x00')           # b'\x06\xc0\x00'
CMD_UNMUTE = encode_command(0xC006, b'\x01')         # b'\x06\xc0\x01'
CMD_POWER_OFF = encode_command(0xC007)               # b'\x07\xc0'
```

### Decoding Responses

```python
def decode_response(data: bytes) -> dict | None:
    """Decode a notification from the device"""
    if len(data) < 2:
        return None

    msg_type = data[0] | (data[1] << 8)
    payload = data[2:]

    if msg_type == 0xC00E and len(payload) >= 8:  # DeviceID
        return {"type": "device_id", "id": payload[:8].hex().upper()}

    elif msg_type == 0xC005 and len(payload) >= 3:  # FirmwareVersion
        return {
            "type": "firmware",
            "version": f"{payload[0]}.{payload[1]}.{payload[2]}"
        }

    elif msg_type == 0xC00F and len(payload) >= 2:  # Battery
        return {
            "type": "battery",
            "level": payload[0],
            "charging": payload[1] != 0
        }

    elif msg_type == 0xC00A and len(payload) >= 2:  # DeviceState
        return {
            "type": "state",
            "state": payload[0],  # See DeviceState enum
            "codec": payload[1]   # See CodecType enum
        }

    elif msg_type == 0x8003:  # ButtonDoublePress
        return {"type": "event", "event": "double_press"}

    elif msg_type == 0x8004 and len(payload) >= 1:  # ButtonHold
        return {"type": "event", "event": "button_hold", "pressed": payload[0] == 1}

    elif msg_type == 0x8005 and len(payload) >= 2:  # DeviceState event
        return {
            "type": "event",
            "event": "state_change",
            "state": payload[0],
            "codec": payload[1]
        }

    elif msg_type == 0x8006 and len(payload) >= 1:  # BatteryLevel event
        return {"type": "event", "event": "battery", "level": payload[0]}

    elif msg_type == 0x8007 and len(payload) >= 1:  # Charging event
        return {"type": "event", "event": "charging", "charging": payload[0] != 0}

    return {"type": "unknown", "code": hex(msg_type), "payload": payload.hex()}
```

### BLE Connection with Bleak

```python
from bleak import BleakClient, BleakScanner

SERVICE_UUID = "03d5d5c4-a86c-11ee-9d89-8f2089a49e7e"
CONTROL_CHAR_UUID = "05e1f93c-d8d0-5ed8-dd88-379e4c1a3e3e"
AUDIO_CHAR_UUID = "b189a505-a86c-11ee-a5fb-8f2089a49e7e"

async def connect_and_control(address: str):
    async with BleakClient(address, timeout=30.0) as client:
        # Write command (works on macOS)
        cmd = bytes([0x06, 0xC0, 0x01])  # Unmute/Start recording
        await client.write_gatt_char(CONTROL_CHAR_UUID, cmd, response=False)

        # Enable notifications (FAILS on macOS without pairing)
        # Works on Linux
        try:
            await client.start_notify(CONTROL_CHAR_UUID, notification_handler)
        except Exception as e:
            if "Encryption" in str(e):
                print("Notifications require pairing - use Linux for full support")

def notification_handler(sender, data: bytes):
    response = decode_response(data)
    print(f"Received: {response}")
```

### Scanning for Device

```python
async def find_bee() -> str | None:
    """Scan for Bee device and return address"""
    devices = await BleakScanner.discover(timeout=10.0)

    for device in devices:
        # Check by name
        if device.name and device.name.lower() == "bee":
            return device.address

        # Check by manufacturer ID
        if device.metadata:
            mfr_data = device.metadata.get('manufacturer_data', {})
            if 0xBEEE in mfr_data:
                return device.address

        # Check by service UUID
        if device.metadata:
            uuids = device.metadata.get('uuids', []) or []
            for uuid in uuids:
                if 'd5c4' in str(uuid).lower():
                    return device.address

    return None
```

---

## FastAPI Server Specification

### Suggested Endpoints

```
GET  /bee/scan              - Scan for Bee devices
GET  /bee/status            - Get connection status
POST /bee/connect           - Connect to device
POST /bee/disconnect        - Disconnect from device

POST /bee/command/start     - Start recording (unmute)
POST /bee/command/stop      - Stop recording (mute)
POST /bee/command/poweroff  - Power off device

GET  /bee/device-id         - Get device ID (requires notifications)
GET  /bee/battery           - Get battery status (requires notifications)
GET  /bee/firmware          - Get firmware version (requires notifications)
GET  /bee/state             - Get device state (requires notifications)

WS   /bee/events            - WebSocket for real-time events (requires notifications)
WS   /bee/audio             - WebSocket for audio stream (requires notifications)
```

### Request/Response Models

```python
from pydantic import BaseModel
from enum import IntEnum

class DeviceState(IntEnum):
    MUTE = 0
    RECORDING = 1
    SLEEP_HW_VAD = 2
    POWER_OFF = 3
    SLEEP_SW_VAD = 4

class CodecType(IntEnum):
    OPUS = 0
    AAC = 1

class BeeDevice(BaseModel):
    address: str
    name: str | None
    rssi: int | None

class ScanResponse(BaseModel):
    devices: list[BeeDevice]

class ConnectionStatus(BaseModel):
    connected: bool
    address: str | None
    notifications_enabled: bool  # False on macOS

class ConnectRequest(BaseModel):
    address: str

class DeviceInfo(BaseModel):
    device_id: str | None
    firmware: str | None
    battery_level: int | None
    charging: bool | None
    state: DeviceState | None
    codec: CodecType | None

class CommandResponse(BaseModel):
    success: bool
    message: str
```

### Architecture Suggestion

```python
from fastapi import FastAPI, WebSocket, HTTPException
from contextlib import asynccontextmanager
from bleak import BleakClient, BleakScanner
import asyncio

class BeeManager:
    """Singleton manager for BLE connection"""
    def __init__(self):
        self.client: BleakClient | None = None
        self.address: str | None = None
        self.notifications_enabled = False
        self.device_info = DeviceInfo()
        self.event_subscribers: list[WebSocket] = []
        self.audio_subscribers: list[WebSocket] = []

    async def connect(self, address: str) -> bool:
        self.client = BleakClient(address, timeout=30.0)
        await self.client.connect()
        self.address = address

        # Try to enable notifications (will fail on macOS)
        try:
            await self.client.start_notify(CONTROL_CHAR_UUID, self._on_control)
            await self.client.start_notify(AUDIO_CHAR_UUID, self._on_audio)
            self.notifications_enabled = True
        except Exception:
            self.notifications_enabled = False

        return self.client.is_connected

    async def send_command(self, cmd: bytes) -> bool:
        if not self.client or not self.client.is_connected:
            return False
        await self.client.write_gatt_char(CONTROL_CHAR_UUID, cmd, response=False)
        return True

    def _on_control(self, sender, data: bytes):
        response = decode_response(data)
        # Update device_info and notify subscribers
        asyncio.create_task(self._broadcast_event(response))

    def _on_audio(self, sender, data: bytes):
        # Process audio frame and send to subscribers
        asyncio.create_task(self._broadcast_audio(data))

bee_manager = BeeManager()

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    if bee_manager.client:
        await bee_manager.client.disconnect()

app = FastAPI(lifespan=lifespan)
```

---

## Platform Considerations

### macOS Limitations

| Feature | Status | Reason |
|---------|--------|--------|
| Scan for devices | ✅ Works | - |
| Connect | ✅ Works | - |
| Service discovery | ✅ Works | - |
| Write commands | ✅ Works | Uses write-without-response |
| Enable notifications | ❌ Fails | CoreBluetooth encryption issue |
| Receive responses | ❌ Fails | Requires notifications |
| Pair/Bond | ❌ Fails | "Pairing is not available in Core Bluetooth" |

**Workaround**: On macOS, the server can only send commands (start/stop recording, power off). Status queries will not return data.

### Linux (Recommended)

Full functionality available. Use `bluetoothctl` for pairing if needed:
```bash
bluetoothctl
> scan on
> pair <address>
> connect <address>
```

### Android (via nRF Connect - Verified Working)

All features work including:
- Bonding/pairing
- Notifications
- Command responses
- Audio streaming

---

## Existing Code Reference

The following files in this repository contain working implementations:

| File | Description |
|------|-------------|
| `bee_client.py` | Full BLE client with protocol implementation |
| `bee_audio.py` | Audio frame reassembly and OGG Opus export |
| `bee_cli.py` | Interactive CLI for device control |
| `bee_nonotify.py` | Write-only client (works on macOS) |
| `bee_scan.py` | Device scanner with Bee detection |
| `bee_bond.py` | Pairing/bonding helper |
| `BEE_PROTOCOL_SPEC.md` | Complete protocol documentation |

---

## Testing Checklist

- [ ] Scan for Bee device
- [ ] Connect to device by address
- [ ] Send start recording command
- [ ] Send stop recording command
- [ ] Send power off command
- [ ] (Linux only) Receive notifications
- [ ] (Linux only) Get device ID
- [ ] (Linux only) Get battery status
- [ ] (Linux only) Stream audio via WebSocket

---

## Dependencies

```toml
[project]
dependencies = [
    "fastapi>=0.109.0",
    "uvicorn>=0.27.0",
    "bleak>=0.21.0",
    "pydantic>=2.0.0",
    "websockets>=12.0",
]
```

---

## Notes for Implementation

1. **Connection Management**: BLE connections can drop. Implement reconnection logic.

2. **Single Connection**: Only one client can connect to the Bee at a time. The FastAPI server should be the sole connection manager.

3. **Command Queuing**: BLE operations are asynchronous. Queue commands to prevent race conditions.

4. **Audio Buffering**: Audio frames arrive at ~50fps. Buffer appropriately for WebSocket transmission.

5. **Graceful Shutdown**: Disconnect from BLE device when server shuts down.

6. **Error Handling**: BLE operations frequently timeout or fail. Handle gracefully.

---

## Contact / Resources

- Protocol Spec: `BEE_PROTOCOL_SPEC.md`
- Decompiled APK: `./decompiled/sources/com/bee/background/protocols/`
- Hardware Guide: https://bee-computer.notion.site/guide-pioneer-hardware-interactions
