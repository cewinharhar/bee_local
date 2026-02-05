# Bee Pioneer BLE Protocol Specification v1.0

**Source**: Decompiled Android APK v1.0.1 (`com.bee.android`)
**Date**: 2026-02-05
**Status**: Complete reverse engineering specification

---

## Table of Contents

1. [Overview](#1-overview)
2. [BLE Service & Characteristic UUIDs](#2-ble-service--characteristic-uuids)
3. [Connection Sequence](#3-connection-sequence)
4. [Packet Format](#4-packet-format)
5. [Command Reference](#5-command-reference)
6. [Response Reference](#6-response-reference)
7. [Event Notifications](#7-event-notifications)
8. [Audio Streaming Protocol](#8-audio-streaming-protocol)
9. [Enumerations](#9-enumerations)
10. [Implementation Examples](#10-implementation-examples)
11. [Known Firmware Variations](#11-known-firmware-variations)

---

## 1. Overview

The Bee Pioneer is a wearable AI lifelogging device that communicates over Bluetooth Low Energy (BLE). The protocol uses:

- **16-bit little-endian command codes**
- **Binary packet format** (no JSON/text)
- **Two characteristics**: Control (bidirectional) and Audio (notifications only)
- **OPUS or AAC** audio codecs

---

## 2. BLE Service & Characteristic UUIDs

### APK v1.0.1 UUIDs (Original Firmware)

| Component | UUID | Properties |
|-----------|------|------------|
| **Primary Service** | `03D5D5C4-A86C-11EE-9D89-8F2089A49E7E` | - |
| **Advertised Service** | `0000D5C4-0000-1000-8000-00805F9B34FB` | Scan filter |
| **Control Characteristic** | `05E1F93C-D8D0-5ED8-DD88-379E4C1A3E3E` | Write, Notify |
| **Audio Characteristic** | `B189A505-A86C-11EE-A5FB-8F2089A49E7E` | Notify |
| **CCCD Descriptor** | `00002902-0000-1000-8000-00805F9B34FB` | Standard |

### Newer Firmware UUIDs (Discovered via Live Scanning)

| Component | UUID | Properties |
|-----------|------|------------|
| **Primary Service** | `E73E0001-EF1B-4E74-8291-2E4F3164F3B5` | - |
| **Control Service** | `594A34FC-31DB-11EA-978F-2E728CE88125` | - |
| **Read Characteristic** | `E73E0002-EF1B-4E74-8291-2E4F3164F3B5` | Read (returns "$") |
| **Indicate/Write Char** | `594A36E6-31DB-11EA-978F-2E728CE88125` | Indicate, Write |
| **Write Char (no resp)** | `594A3010-31DB-11EA-978F-2E728CE88125` | Write |
| **Custom CCCD** | `594A3952-31DB-11EA-978F-2E728CE88125` | Non-standard |
| **Google Fast Pair** | `0000FCF1-0000-1000-8000-00805F9B34FB` | - |

---

## 3. Connection Sequence

### Step-by-Step Flow

```
1. DEVICE DISCOVERY
   ├─ Scan for advertised service UUID (0000D5C4... or E73E0001...)
   ├─ Device name may be "Bee" (not guaranteed)
   └─ Ensure device is in pairing mode (5x button press → blue-green LED)

2. GATT CONNECTION
   ├─ connectGatt(autoConnect=true, transport=LE)
   ├─ Request MTU: gatt.requestMtu(517)
   └─ Wait for onConnectionStateChange(state=CONNECTED)

3. SERVICE DISCOVERY
   ├─ gatt.discoverServices()
   ├─ Find primary service by UUID
   ├─ Extract Control and Audio characteristics
   └─ Validate both exist (fail if missing)

4. ENABLE NOTIFICATIONS
   ├─ Control Characteristic:
   │   ├─ setCharacteristicNotification(controlChar, true)
   │   ├─ Get CCCD descriptor (00002902...)
   │   └─ Write 0x0100 (enable notifications)
   └─ Audio Characteristic:
       ├─ setCharacteristicNotification(audioChar, true)
       └─ Write CCCD to enable

5. DEVICE INITIALIZATION
   ├─ Send GetDeviceID (0xC00E)
   ├─ Send GetDeviceState (0xC00A)
   ├─ Send GetFirmwareVersion (0xC005)
   ├─ Send GetBatteryAndChargeState (0xC00F)
   └─ Send GetBitrate (0xC009)

6. READY FOR OPERATION
   └─ Device streams events and audio when recording
```

### Device Identification

To confirm a device is a valid Bee Pioneer:

**Method 1 (Original firmware):** Check advertised service UUID
**Method 2 (New firmware):** Read characteristic `E73E0002...` → returns `0x24` ("$")

---

## 4. Packet Format

### Request Packet (App → Device)

```
+--------+--------+--------+-------...-------+
| Byte 0 | Byte 1 | Byte 2 | Byte 3+         |
+--------+--------+--------+-------...-------+
| CMD_LO | CMD_HI | DATA[0]| DATA[1...]      |
+--------+--------+--------+-------...-------+
```

- **Bytes 0-1**: Command code (16-bit little-endian)
- **Bytes 2+**: Command-specific payload (0+ bytes)

### Response/Notification Packet (Device → App)

```
+--------+--------+--------+-------...-------+
| Byte 0 | Byte 1 | Byte 2 | Byte 3+         |
+--------+--------+--------+-------...-------+
| MSG_LO | MSG_HI | DATA[0]| DATA[1...]      |
+--------+--------+--------+-------...-------+
```

- **Bytes 0-1**: Message type code (16-bit little-endian)
- **Bytes 2+**: Message-specific payload

### Encoding Example

```python
def encode_command(command_code: int, data: bytes = b'') -> bytes:
    packet = bytearray(2 + len(data))
    packet[0] = command_code & 0xFF        # Low byte
    packet[1] = (command_code >> 8) & 0xFF # High byte
    packet[2:] = data
    return bytes(packet)

# Example: GetDeviceID
packet = encode_command(0xC00E)  # Result: b'\x0E\xC0'
```

---

## 5. Command Reference

### Complete Command Table

| Command | Code (Hex) | Code (Dec) | Payload | Description |
|---------|------------|------------|---------|-------------|
| GetTxLevel | `0xC002` | 49154 | None | Query TX power level |
| GetChargingSpeed | `0xC004` | 49156 | None | Query charging speed |
| GetFirmwareVersion | `0xC005` | 49157 | None | Query firmware version |
| SetDeviceState | `0xC006` | 49158 | 1 byte | Set mute state |
| PowerOff | `0xC007` | 49159 | None | Power off device |
| GetBitrate | `0xC009` | 49161 | None | Query audio bitrate |
| GetDeviceState | `0xC00A` | 49162 | None | Query device state |
| GetDeviceID | `0xC00E` | 49166 | None | Query 8-byte device ID |
| GetBatteryAndChargeState | `0xC00F` | 49167 | None | Query battery + charging |

### Command Details

#### GetFirmwareVersion (0xC005)
```
Request:  05 C0
Response: 05 C0 [major] [minor] [patch]
Example:  05 C0 02 01 05  →  Firmware v2.1.5
```

#### SetDeviceState (0xC006)
```
Request:  06 C0 [mute_flag]
  - mute_flag: 0x00 = mute (stop recording)
  - mute_flag: 0x01 = unmute (start recording)

Response: 06 C0 [current_state]
  - 0x00 = muted
  - other = unmuted
```

#### GetDeviceID (0xC00E)
```
Request:  0E C0
Response: 0E C0 [8 bytes hex ID]
Example:  0E C0 12 34 56 78 9A BC DE F0
  →  Device ID: "123456789ABCDEF0"
```

#### GetBatteryAndChargeState (0xC00F)
```
Request:  0F C0
Response: 0F C0 [battery_level] [charging_flag]
  - battery_level: 0-100 (percentage)
  - charging_flag: 0x00 = not charging, other = charging

Example:  0F C0 55 01  →  85% battery, charging
```

#### GetDeviceState (0xC00A)
```
Request:  0A C0
Response: 0A C0 [state] [codec]
  - state: DeviceState enum (0-4)
  - codec: CodecType enum (0-1)

Example:  0A C0 01 00  →  RECORDING, OPUS codec
```

---

## 6. Response Reference

### Response Type Mapping

| Response Code (Hex) | Response Code (Dec) | Type | Min Payload |
|---------------------|---------------------|------|-------------|
| `0xC005` | 49157 | FirmwareVersion | 3 bytes |
| `0xC006` | 49158 | SetDeviceStateResponse | 1 byte |
| `0xC009` | 49161 | Bitrate | 4 bytes |
| `0xC00A` | 49162 | DeviceState | 2 bytes |
| `0xC00E` | 49166 | DeviceID | 8 bytes |
| `0xC00F` | 49167 | BatteryAndLevel | 2 bytes |

### Response Decoding

```python
def decode_response(data: bytes) -> dict:
    if len(data) < 2:
        return None

    msg_type = data[0] | (data[1] << 8)
    payload = data[2:]

    if msg_type == 0xC005:  # FirmwareVersion
        return {"major": payload[0], "minor": payload[1], "patch": payload[2]}

    elif msg_type == 0xC00F:  # BatteryAndLevel
        return {"level": payload[0], "charging": payload[1] != 0}

    elif msg_type == 0xC00A:  # DeviceState
        return {"state": payload[0], "codec": payload[1]}

    elif msg_type == 0xC00E:  # DeviceID
        return {"id": payload[:8].hex().upper()}

    elif msg_type == 0xC009:  # Bitrate
        bitrate = payload[0] | (payload[1] << 8) | (payload[2] << 16) | (payload[3] << 24)
        return {"bitrate": bitrate}

    return None
```

---

## 7. Event Notifications

### Event Code Table

| Event | Code (Hex) | Code (Dec) | Payload | Trigger |
|-------|------------|------------|---------|---------|
| Error | `0x8000` | 32768 | None | Generic error |
| InvalidParam | `0x8001` | 32769 | None | Invalid parameter |
| UnknownMessage | `0x8002` | 32770 | None | Unknown message |
| EventButtonDoublePress | `0x8003` | 32771 | None | Double-press detected |
| EventButtonHold | `0x8004` | 32772 | 1 byte | Button hold state |
| EventDeviceState | `0x8005` | 32773 | 2 bytes | State changed |
| EventBatteryLevel | `0x8006` | 32774 | 1 byte | Battery changed |
| EventCharging | `0x8007` | 32775 | 1 byte | Charging state changed |

### Event Details

#### EventButtonHold (0x8004)
```
Payload: 1 byte
  - 0x00 = button released
  - 0x01 = button pressed (held down)
```

#### EventDeviceState (0x8005)
```
Payload: 2 bytes
  - Byte 0: DeviceState enum
  - Byte 1: CodecType enum
```

#### EventBatteryLevel (0x8006)
```
Payload: 1 byte
  - Battery percentage (0-100)
```

#### EventCharging (0x8007)
```
Payload: 1 byte
  - 0x00 = not charging
  - other = charging
```

---

## 8. Audio Streaming Protocol

### Audio Characteristic

| Property | Value |
|----------|-------|
| UUID | `B189A505-A86C-11EE-A5FB-8F2089A49E7E` |
| Properties | Notify |
| Data Type | Compressed audio frames |

### Audio Packet Header (2 bytes)

```
+--------+--------+--------+-------...-------+
| Byte 0 | Byte 1 | Byte 2+                  |
+--------+--------+--------+-------...-------+
| Header | Header | Audio Payload            |
| (LSB)  | (MSB)  |                          |
+--------+--------+--------------------------+

Header Bits:
  Bits 0-2:  Frame ID (0-7)
  Bits 3-15: Frame Size (13 bits, max ~8KB)
```

### Header Decoding

```python
def decode_audio_header(header: bytes) -> tuple:
    frame_id = header[0] & 0x07
    frame_size = (header[0] >> 3) | (header[1] << 5)
    return frame_id, frame_size
```

### Frame Reassembly

Audio frames may be fragmented across multiple BLE notifications:

```python
class AudioReassembler:
    def __init__(self):
        self.buffer = bytearray()
        self.current_frame_id = -1

    def process_notification(self, data: bytes) -> bytes | None:
        if len(data) < 2:
            return None

        frame_id, frame_size = decode_audio_header(data[:2])
        payload = data[2:]

        # New frame starts
        if frame_id != self.current_frame_id:
            self.buffer = bytearray()
            self.current_frame_id = frame_id

        # Accumulate payload
        self.buffer.extend(payload)

        # Check if frame complete
        if len(self.buffer) >= frame_size:
            complete_frame = bytes(self.buffer[:frame_size])
            self.buffer = bytearray()
            self.current_frame_id = -1
            return complete_frame

        return None
```

### Supported Codecs

| Codec | Value | Description |
|-------|-------|-------------|
| OPUS | 0 | Primary codec, optimized for speech |
| AAC | 1 | Secondary codec, general audio |

### Session Management

- **Session Start**: When device enters RECORDING state
- **Session Timeout**: 15 seconds of no audio data
- **Mute State**: No audio transmitted when muted

---

## 9. Enumerations

### DeviceState

| Value | Name | Description |
|-------|------|-------------|
| 0 | MUTE | Recording disabled |
| 1 | RECORDING | Actively recording audio |
| 2 | SLEEP_HW_VAD | Hardware voice activity detection sleep |
| 3 | POWER_OFF | Device powered off |
| 4 | SLEEP_SW_VAD | Software voice activity detection sleep |
| 5+ | UNKNOWN | Unrecognized state |

### CodecType

| Value | Name | Description |
|-------|------|-------------|
| 0 | OPUS | Opus audio codec |
| 1 | AAC | AAC audio codec |
| 2+ | UNKNOWN | Unrecognized codec |

---

## 10. Implementation Examples

### Python BLE Client (using bleak)

```python
import asyncio
from bleak import BleakClient, BleakScanner

# UUIDs (APK v1.0.1)
SERVICE_UUID = "03d5d5c4-a86c-11ee-9d89-8f2089a49e7e"
CONTROL_CHAR = "05e1f93c-d8d0-5ed8-dd88-379e4c1a3e3e"
AUDIO_CHAR = "b189a505-a86c-11ee-a5fb-8f2089a49e7e"

class BeeClient:
    def __init__(self):
        self.client = None
        self.device_id = None
        self.audio_buffer = bytearray()
        self.frame_id = -1

    async def connect(self, address: str):
        self.client = BleakClient(address)
        await self.client.connect()

        # Enable notifications
        await self.client.start_notify(CONTROL_CHAR, self.on_control)
        await self.client.start_notify(AUDIO_CHAR, self.on_audio)

        # Initialize device
        await self.get_device_id()
        await self.get_device_state()
        await self.get_battery()

    async def send_command(self, code: int, data: bytes = b''):
        packet = bytes([code & 0xFF, (code >> 8) & 0xFF]) + data
        await self.client.write_gatt_char(CONTROL_CHAR, packet)

    async def get_device_id(self):
        await self.send_command(0xC00E)

    async def get_device_state(self):
        await self.send_command(0xC00A)

    async def get_battery(self):
        await self.send_command(0xC00F)

    async def set_mute(self, mute: bool):
        await self.send_command(0xC006, bytes([0 if mute else 1]))

    def on_control(self, sender, data: bytes):
        if len(data) < 2:
            return
        msg_type = data[0] | (data[1] << 8)
        payload = data[2:]

        if msg_type == 0xC00E:  # DeviceID
            self.device_id = payload[:8].hex().upper()
            print(f"Device ID: {self.device_id}")

        elif msg_type == 0xC00A:  # DeviceState
            state = ["MUTE", "RECORDING", "SLEEP_HW_VAD", "POWER_OFF", "SLEEP_SW_VAD"][payload[0]]
            codec = ["OPUS", "AAC"][payload[1]] if payload[1] < 2 else "UNKNOWN"
            print(f"State: {state}, Codec: {codec}")

        elif msg_type == 0xC00F:  # Battery
            print(f"Battery: {payload[0]}%, Charging: {payload[1] != 0}")

        elif msg_type == 0x8003:  # Double press
            print("Double press detected!")

        elif msg_type == 0x8004:  # Button hold
            print(f"Button {'pressed' if payload[0] else 'released'}")

    def on_audio(self, sender, data: bytes):
        if len(data) < 2:
            return

        frame_id = data[0] & 0x07
        frame_size = (data[0] >> 3) | (data[1] << 5)
        payload = data[2:]

        if frame_id != self.frame_id:
            self.audio_buffer = bytearray()
            self.frame_id = frame_id

        self.audio_buffer.extend(payload)

        if len(self.audio_buffer) >= frame_size:
            audio_frame = bytes(self.audio_buffer[:frame_size])
            print(f"Complete audio frame: {len(audio_frame)} bytes")
            self.audio_buffer = bytearray()
            self.frame_id = -1

# Usage
async def main():
    # Scan for Bee device
    devices = await BleakScanner.discover()
    bee_device = None
    for d in devices:
        if d.name and "Bee" in d.name:
            bee_device = d
            break

    if bee_device:
        client = BeeClient()
        await client.connect(bee_device.address)
        # Keep running
        await asyncio.sleep(60)

asyncio.run(main())
```

---

## 11. Known Firmware Variations

### Firmware Differences

| Feature | APK v1.0.1 | Newer Firmware |
|---------|------------|----------------|
| Service UUID | `03D5D5C4...` | `E73E0001...` |
| Control Characteristic | `05E1F93C...` | `594A36E6...` |
| CCCD | Standard `00002902` | Custom `594A3952` |
| Device Identification | Service UUID match | Read char returns "$" |

### Compatibility Notes

1. **UUID Mismatch**: If original UUIDs fail, try newer firmware UUIDs
2. **Custom CCCD**: Newer firmware may require writing to custom descriptor
3. **Command Codes**: Appear consistent across firmware versions
4. **Audio Format**: Same header structure in both versions

---

## Appendix: Quick Reference Card

### Common Operations

| Operation | Command | Response |
|-----------|---------|----------|
| Get battery | `0F C0` | `0F C0 [level] [charging]` |
| Start recording | `06 C0 01` | `06 C0 [state]` |
| Stop recording | `06 C0 00` | `06 C0 [state]` |
| Get firmware | `05 C0` | `05 C0 [maj] [min] [patch]` |
| Power off | `07 C0` | (device disconnects) |

### Byte Order

- **All multi-byte values**: Little-endian (LSB first)
- **Command codes**: 2 bytes, little-endian
- **Bitrate**: 4 bytes, little-endian
- **Device ID**: 8 bytes, MSB first (hex string)

### Physical Button Actions

| Action | Device Behavior |
|--------|-----------------|
| Single press | Toggle recording (EventDeviceState) |
| Double press | Process command (EventButtonDoublePress) |
| Hold | Voice assistant (EventButtonHold) |
| 5x press | Enter pairing mode (blue-green LED) |

---

*This specification was reverse engineered from the Bee Android APK v1.0.1 for the purpose of enabling direct device connectivity for device owners.*
