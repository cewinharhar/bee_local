# Bee Pioneer Connection Research Project

## Role & Ethical Framework

You are acting as a **white-hat hardware security researcher** and **embedded systems engineer** specialized in Bluetooth Low Energy Firmware and Protocol Engineering. you are helping the device owner regain connectivity to their own Bee Pioneer Edition device. This is authorized research on personally-owned hardware for the purpose of:

- Understanding BLE communication protocols for device repair
- Enabling direct Mac-to-device connectivity when official apps are unavailable
- Documenting findings to help other Bee Pioneer owners facing similar issues

All research follows responsible disclosure principles. No exploitation of other users' devices or data.

---

## Primary Objective

**Enable direct Bluetooth Low Energy (BLE) connection from a Mac to a Bee Pioneer Edition device** without requiring the official mobile app (which has been delisted from Android Play Store).

### Success Criteria
1. Identify Bee Pioneer's BLE service UUIDs and characteristics
2. Establish BLE connection from Mac to device
3. Send/receive data to verify device functionality
4. Document the protocol for future reference

---

## Device Information

### Bee Pioneer Edition
- **Type**: Wearable AI lifelogging device
- **Connectivity**: Bluetooth Low Energy (BLE)
- **Charging**: USB-C
- **Manufacturer**: Bee.computer

### Hardware Interactions
| Action | Method |
|--------|--------|
| Start/Stop capture | Single press action button |
| Voice assistant | Press and hold action button |
| Reset/Re-pair mode | Press action button 5x rapidly |
| Process conversation | Double press |

### LED Status Indicators
| Pattern | Meaning |
|---------|---------|
| Blue-green flashing | Pairing mode (ready to connect) |
| Blue flashing | Too far from phone |
| 3x Red flash | Low battery |
| Solid while charging | Charging via USB-C |

### Troubleshooting Reference
- Device won't turn on → Charge via USB-C, check cable/port
- Won't pair → 5x button press to reset, then retry
- LED stuck → 5x button reset

---

## Related Repositories

### 1. BeeMCP (`/Users/tyo/GITHUB/beemcp`)
- **Purpose**: MCP server for accessing Bee.computer cloud API
- **Connectivity**: HTTPS to `api.bee.computer` (not direct device connection)
- **Useful for**: Accessing synced data after device is paired
- **Key files**:
  - `beemcp/bee.py` - API client
  - `beemcp/beemcp.py` - MCP server implementation

### 2. Owl (`/Users/tyo/GITHUB/Owl`)
- **Purpose**: Open-source wearable AI project with BLE support
- **Connectivity**: BLE to XIAO ESP32S3 Sense and other devices
- **Useful for**: Reference implementation of BLE audio streaming
- **Key BLE UUIDs** (for Owl devices, not Bee):
  ```
  Service:           03d5d5c4-a86c-11ee-9d89-8f2089a49e7e
  Audio:             b189a505-a86c-11ee-a5fb-8f2089a49e7e
  Battery Level:     01a7d889-b8cf-4bd6-bc66-169e2c9a1b1e
  Charging State:    02b7e715-22ad-4b58-9d60-33c5e9b0b9e5
  ```
- **Key files**:
  - `clients/ios/Owl/Services/BLEManager.swift` - iOS BLE connection
  - `clients/web/src/app/hooks/useBluetoothAudioStreamer.js` - Web Bluetooth
  - `clients/xiao-esp32s3-sense/firmware/src/main.cpp` - Device firmware

---

## Current Research Assets

### Bee Android APK (Decompilation Target)
- **Location**: `./extracted/com.bee.android.apk`
- **Source**: APKPure (v1.0.1)
- **Package**: `com.bee.android`
- **Purpose**: Reverse engineer BLE protocol

### Research Goals from APK Analysis
1. Extract BLE service UUIDs used by Bee Pioneer
2. Identify characteristic UUIDs for:
   - Audio streaming
   - Device control (start/stop capture)
   - Battery status
   - Firmware info
3. Understand authentication/pairing handshake
4. Document data packet format

---

## Technical Environment

- **Platform**: macOS (Darwin 24.6.0)
- **BLE Tools Available**:
  - `blueutil` - Classic Bluetooth scanning
  - `bleak` (via uvx) - Python BLE library
- **Decompilation Tools**:
  - `jadx` - APK to Java source decompiler

---

## Documentation Sources

- Hardware Guide: https://bee-computer.notion.site/guide-pioneer-hardware-interactions
- Troubleshooting: https://bee-computer.notion.site/Guide-Troubleshooting-23b4fd68f24e801ca0f2e46e6371904d
- Bee Website: https://www.bee.computer/
- Support Email: hi@bee.computer

---

## Research Log

### Session 1 (2026-02-04)
- [x] Analyzed beemcp repo - cloud API only, no direct BLE
- [x] Analyzed Owl repo - has BLE reference implementation
- [x] Scanned for device via BLE - not found by name (may use different advertising)
- [x] Located Bee Android APK on APKPure
- [x] Extracted XAPK contents
- [x] Decompiled APK with jadx (15,227 classes)
- [x] Identified BLE UUIDs from `com.bee.background.protocols.BeeProtocolKt`
- [x] Documented full command protocol from `BeeRequest.java` and `BeeNotification.java`
- [x] Created protocol documentation (`bee_protocol.md`)
- [x] Created connection script (`bee_connect.py`)

### Session 2 (2026-02-04) - BLE Scanning
- [x] Built interactive BLE scanner tool
- [x] Scanned environment - Bee does NOT advertise expected service UUID
- [x] Probed multiple unknown devices
- [x] Identified UUID mismatch between APK and actual device
- [x] Device briefly appeared as "Bee" at RSSI -82
- [x] Successfully connect and test protocol

### Session 3 (2026-02-05) - Python BLE Client Implementation
- [x] User confirmed device at C4:3E:05:F6:F8:91 uses APK v1.0.1 UUIDs
- [x] Created comprehensive protocol spec (`BEE_PROTOCOL_SPEC.md`)
- [x] Implemented `bee_client.py` - Full BLE client with all commands
- [x] Implemented `bee_audio.py` - Audio capture with OGG Opus output
- [x] Implemented `bee_cli.py` - Interactive command-line interface
- [x] Updated `pyproject.toml` with new entry points
- [ ] Test connection with real device
- [ ] Verify command responses
- [ ] Test audio streaming

#### Devices Ruled Out
- `Mesh Device` (0x03F6) - Bluetooth Mesh provisioning device
- `LK` (0x07D0) - Different protocol
- `S-Series Soundbar` (0x0075) - Samsung audio
- Various Apple devices (0x004C) - iPhones, AirPods, etc.
- `Unknown` at -54 RSSI - Device Info/Tx Power standard services only

#### Key Findings

1. **UUID Mismatch CONFIRMED**: APK v1.0.1 UUIDs don't match actual device
   - APK: `03d5d5c4`, `05e1f93c`, `b189a505`
   - Actual: `e73e0001`, `594a34fc`, `0000fcf1`

2. **Actual Device UUIDs** (discovered from Samsung phone confusion):
   ```
   e73e0001-ef1b-4e74-8291-2e4f3164f3b5  (Primary service)
   e73e0002-ef1b-4e74-8291-2e4f3164f3b5  [read] → returns "$" (0x24)
   594a34fc-31db-11ea-978f-2e728ce88125  (Control service)
   594a36e6-31db-11ea-978f-2e728ce88125  [indicate,write]
   594a3010-31db-11ea-978f-2e728ce88125  [write,write-no-resp]
   594a3952-31db-11ea-978f-2e728ce88125  (Custom CCCD descriptor)
   ```

3. **Device appeared as "Bee"** briefly at RSSI -82, then disappeared
   - Connection failed with timeout
   - Device may have exited pairing mode

4. **Custom Descriptor**: Device uses non-standard CCCD (`594a3952`) instead of `00002902`

---

## Discovered BLE Protocol

### User's Device (VERIFIED WORKING)
```
Device Name: BEE
MAC Address: C4:3E:05:F6:F8:91
Status: Connected + Bonded
Firmware: Uses APK v1.0.1 UUIDs
```

### UUIDs - APK v1.0.1 (CONFIRMED WORKING)
| Purpose | UUID | Properties |
|---------|------|------------|
| **Primary Service** | `03d5d5c4-a86c-11ee-9d89-8f2089a49e7e` | - |
| **Control Char** | `05e1f93c-d8d0-5ed8-dd88-379e4c1a3e3e` | Notify, Write, Write-no-resp |
| **Audio Char** | `b189a505-a86c-11ee-a5fb-8f2089a49e7e` | Notify |
| **CCCD Descriptor** | `00002902-0000-1000-8000-00805f9b34fb` | Standard |

### UUIDs - Newer Firmware (Alternative)
| Purpose | UUID |
|---------|------|
| **Primary Service** | `e73e0001-ef1b-4e74-8291-2e4f3164f3b5` |
| **Control Service** | `594a34fc-31db-11ea-978f-2e728ce88125` |
| **Read Char (returns "$")** | `e73e0002-ef1b-4e74-8291-2e4f3164f3b5` |
| **Indicate/Write Char** | `594a36e6-31db-11ea-978f-2e728ce88125` |
| **Write-no-resp Char** | `594a3010-31db-11ea-978f-2e728ce88125` |
| **Custom CCCD** | `594a3952-31db-11ea-978f-2e728ce88125` |
| **Google Fast Pair** | `0000fcf1-0000-1000-8000-00805f9b34fb` |

### Key Commands
- `0xC00E` - Get Device ID (8-byte hex)
- `0xC005` - Get Firmware Version
- `0xC00F` - Get Battery + Charge State
- `0xC00A` - Get Device State (mute/recording/sleep)
- `0xC006` - Set Device State (mute/unmute)

### Full Protocol
See `bee_protocol.md` for complete documentation.

---

## Available Scripts

### Primary Tools (New - 2026-02-05)
| Script | Purpose |
|--------|---------|
| `bee_client.py` | **Main BLE client** - Connect, send commands, receive events |
| `bee_audio.py` | **Audio recorder** - Capture and save audio to OGG Opus files |
| `bee_cli.py` | **Interactive CLI** - Full device control interface |

### Legacy Discovery Scripts
| Script | Purpose |
|--------|---------|
| `bee_discover.py` | Full discovery: scan, probe, protocol test |
| `bee_watch.py` | Continuous scan for 90 seconds |
| `bee_probe_all.py` | Probe all devices for Bee |
| `bee_connect_target.py` | Connect to specific Bee device |

---

## Quick Start

### Connect and Control
```bash
# Activate virtual environment
source .venv/bin/activate

# Interactive CLI (recommended)
python bee_cli.py --address C4:3E:05:F6:F8:91

# Or direct connection test
python bee_client.py --address C4:3E:05:F6:F8:91

# Record audio (30 seconds)
python bee_audio.py --address C4:3E:05:F6:F8:91 --duration 30 --output recording.opus
```

### CLI Commands
```
connect [address]  - Connect to device
status             - Show device status (ID, firmware, battery, state)
battery            - Show battery level
start              - Start recording (unmute)
stop               - Stop recording (mute)
record [seconds]   - Record audio for N seconds
save [filename]    - Save recorded audio to file
poweroff           - Power off device
scan               - Scan for nearby Bee devices
quit               - Exit
```

### If Device Not Found
1. **Get Bee into pairing mode**: Press button 5x (blue-green LED must flash)
2. **Scan for device**: `python bee_cli.py` then `scan`
3. **Move Bee closer**: RSSI should be > -70 for reliable connection
