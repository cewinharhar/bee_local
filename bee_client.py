#!/usr/bin/env python3
"""
Bee Pioneer BLE Client

Direct BLE communication with Bee Pioneer device using the reverse-engineered protocol.
Based on decompiled Android APK v1.0.1.

Usage:
    python bee_client.py [--address ADDRESS]

Device must be in pairing mode (5x button press) if not already bonded.
"""

import asyncio
import logging
from dataclasses import dataclass
from enum import IntEnum
from typing import Callable, Optional
from bleak import BleakClient, BleakScanner
from bleak.backends.characteristic import BleakGATTCharacteristic


# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


# ============================================================================
# BLE UUIDs (APK v1.0.1 - VERIFIED WORKING)
# ============================================================================

SERVICE_UUID = "03d5d5c4-a86c-11ee-9d89-8f2089a49e7e"
CONTROL_CHAR_UUID = "05e1f93c-d8d0-5ed8-dd88-379e4c1a3e3e"
AUDIO_CHAR_UUID = "b189a505-a86c-11ee-a5fb-8f2089a49e7e"

# Default device address (user's Bee Pioneer)
DEFAULT_DEVICE_ADDRESS = "C4:3E:05:F6:F8:91"


# ============================================================================
# Command Codes
# ============================================================================

class Command(IntEnum):
    """BLE command codes (sent to device)"""
    GET_TX_LEVEL = 0xC002
    GET_CHARGING_SPEED = 0xC004
    GET_FIRMWARE_VERSION = 0xC005
    SET_DEVICE_STATE = 0xC006
    POWER_OFF = 0xC007
    GET_BITRATE = 0xC009
    GET_DEVICE_STATE = 0xC00A
    GET_DEVICE_ID = 0xC00E
    GET_BATTERY = 0xC00F


# ============================================================================
# Event Codes
# ============================================================================

class Event(IntEnum):
    """BLE event notification codes (received from device)"""
    ERROR = 0x8000
    INVALID_PARAM = 0x8001
    UNKNOWN_MESSAGE = 0x8002
    BUTTON_DOUBLE_PRESS = 0x8003
    BUTTON_HOLD = 0x8004
    DEVICE_STATE = 0x8005
    BATTERY_LEVEL = 0x8006
    CHARGING = 0x8007


# ============================================================================
# Device State Enum
# ============================================================================

class DeviceState(IntEnum):
    """Device operational states"""
    MUTE = 0
    RECORDING = 1
    SLEEP_HW_VAD = 2
    POWER_OFF = 3
    SLEEP_SW_VAD = 4
    UNKNOWN = 255

    @classmethod
    def from_byte(cls, value: int) -> 'DeviceState':
        try:
            return cls(value)
        except ValueError:
            return cls.UNKNOWN

    def __str__(self) -> str:
        names = {
            0: "MUTE",
            1: "RECORDING",
            2: "SLEEP (HW VAD)",
            3: "POWER OFF",
            4: "SLEEP (SW VAD)",
            255: "UNKNOWN"
        }
        return names.get(self.value, f"UNKNOWN({self.value})")


# ============================================================================
# Codec Type Enum
# ============================================================================

class CodecType(IntEnum):
    """Audio codec types"""
    OPUS = 0
    AAC = 1
    UNKNOWN = 255

    @classmethod
    def from_byte(cls, value: int) -> 'CodecType':
        try:
            return cls(value)
        except ValueError:
            return cls.UNKNOWN

    def __str__(self) -> str:
        names = {0: "OPUS", 1: "AAC", 255: "UNKNOWN"}
        return names.get(self.value, f"UNKNOWN({self.value})")


# ============================================================================
# Response Data Classes
# ============================================================================

@dataclass
class FirmwareVersion:
    major: int
    minor: int
    patch: int

    def __str__(self) -> str:
        return f"v{self.major}.{self.minor}.{self.patch}"


@dataclass
class BatteryStatus:
    level: int  # 0-100%
    charging: bool

    def __str__(self) -> str:
        charging_str = " (charging)" if self.charging else ""
        return f"{self.level}%{charging_str}"


@dataclass
class DeviceStatus:
    state: DeviceState
    codec: CodecType

    def __str__(self) -> str:
        return f"State: {self.state}, Codec: {self.codec}"


# ============================================================================
# Audio Frame Reassembler
# ============================================================================

class AudioReassembler:
    """Reassembles fragmented audio frames from BLE notifications"""

    def __init__(self):
        self.buffer = bytearray()
        self.current_frame_id = -1
        self.expected_size = 0

    def process(self, data: bytes) -> Optional[bytes]:
        """
        Process an audio notification packet.
        Returns complete frame when assembled, None otherwise.
        """
        if len(data) < 2:
            return None

        # Decode header (2 bytes, little-endian)
        # Bits 0-2: Frame ID (0-7)
        # Bits 3-15: Frame Size (13 bits)
        frame_id = data[0] & 0x07
        frame_size = (data[0] >> 3) | (data[1] << 5)
        payload = data[2:]

        # New frame starts
        if frame_id != self.current_frame_id:
            if self.buffer and len(self.buffer) < self.expected_size:
                logger.warning(f"Incomplete frame {self.current_frame_id}: {len(self.buffer)}/{self.expected_size} bytes")
            self.buffer = bytearray()
            self.current_frame_id = frame_id
            self.expected_size = frame_size

        # Accumulate payload
        self.buffer.extend(payload)

        # Check if frame complete
        if len(self.buffer) >= self.expected_size:
            complete_frame = bytes(self.buffer[:self.expected_size])
            self.buffer = bytearray()
            self.current_frame_id = -1
            return complete_frame

        return None

    def reset(self):
        """Reset the reassembler state"""
        self.buffer = bytearray()
        self.current_frame_id = -1
        self.expected_size = 0


# ============================================================================
# Bee Client
# ============================================================================

class BeeClient:
    """
    BLE client for Bee Pioneer device communication.

    Usage:
        client = BeeClient()
        await client.connect("C4:3E:05:F6:F8:91")
        await client.get_device_id()
        await client.get_battery()
        await client.disconnect()
    """

    def __init__(self):
        self.client: Optional[BleakClient] = None
        self.address: Optional[str] = None
        self._connected = False

        # Device info (populated after initialization)
        self.device_id: Optional[str] = None
        self.firmware: Optional[FirmwareVersion] = None
        self.battery: Optional[BatteryStatus] = None
        self.status: Optional[DeviceStatus] = None
        self.bitrate: Optional[int] = None

        # Audio handling
        self.audio_reassembler = AudioReassembler()
        self._audio_callback: Optional[Callable[[bytes], None]] = None

        # Event callbacks
        self._on_button_double_press: Optional[Callable[[], None]] = None
        self._on_button_hold: Optional[Callable[[bool], None]] = None
        self._on_device_state_change: Optional[Callable[[DeviceStatus], None]] = None
        self._on_battery_change: Optional[Callable[[int], None]] = None
        self._on_charging_change: Optional[Callable[[bool], None]] = None

        # Response waiting
        self._response_event = asyncio.Event()
        self._last_response: Optional[bytes] = None

    @property
    def connected(self) -> bool:
        return self._connected and self.client is not None and self.client.is_connected

    # -------------------------------------------------------------------------
    # Connection Management
    # -------------------------------------------------------------------------

    async def connect(self, address: str = DEFAULT_DEVICE_ADDRESS) -> bool:
        """
        Connect to the Bee Pioneer device.

        Args:
            address: BLE MAC address of the device

        Returns:
            True if connection successful
        """
        self.address = address
        logger.info(f"Connecting to Bee Pioneer at {address}...")

        try:
            self.client = BleakClient(address, disconnected_callback=self._on_disconnect)
            await self.client.connect()

            if not self.client.is_connected:
                logger.error("Failed to connect")
                return False

            self._connected = True
            logger.info("Connected successfully")

            # Request higher MTU for better throughput
            try:
                mtu = await self.client.request_mtu(517)
                logger.info(f"MTU set to {mtu}")
            except Exception as e:
                logger.warning(f"MTU request failed: {e}")

            # Enable notifications on both characteristics
            await self._setup_notifications()

            return True

        except Exception as e:
            logger.error(f"Connection failed: {e}")
            self._connected = False
            return False

    async def disconnect(self):
        """Disconnect from the device"""
        if self.client and self.client.is_connected:
            logger.info("Disconnecting...")
            await self.client.disconnect()
        self._connected = False

    def _on_disconnect(self, client: BleakClient):
        """Called when device disconnects"""
        logger.info("Device disconnected")
        self._connected = False
        self.audio_reassembler.reset()

    async def _setup_notifications(self):
        """Enable notifications on control and audio characteristics"""
        # On macOS, accessing protected characteristics triggers pairing dialog
        # Try to read first to trigger pairing if needed
        try:
            # Attempt to read control characteristic to trigger pairing
            logger.info("Attempting to trigger pairing...")
            await self.client.read_gatt_char(CONTROL_CHAR_UUID)
        except Exception as e:
            # This is expected if pairing is needed - the system will show pairing dialog
            logger.debug(f"Initial read (may trigger pairing): {e}")
            # Give time for user to accept pairing dialog
            import asyncio
            await asyncio.sleep(2)

        # Control characteristic - commands and events
        try:
            await self.client.start_notify(CONTROL_CHAR_UUID, self._on_control_notification)
            logger.info("Control notifications enabled")
        except Exception as e:
            logger.error(f"Failed to enable control notifications: {e}")
            logger.info("You may need to pair the device in System Preferences → Bluetooth")
            raise

        # Audio characteristic - audio data stream
        try:
            await self.client.start_notify(AUDIO_CHAR_UUID, self._on_audio_notification)
            logger.info("Audio notifications enabled")
        except Exception as e:
            logger.warning(f"Failed to enable audio notifications: {e}")

    # -------------------------------------------------------------------------
    # Notification Handlers
    # -------------------------------------------------------------------------

    def _on_control_notification(self, sender: BleakGATTCharacteristic, data: bytes):
        """Handle notifications from control characteristic"""
        if len(data) < 2:
            return

        # Decode message type (16-bit little-endian)
        msg_type = data[0] | (data[1] << 8)
        payload = data[2:]

        logger.debug(f"Control notification: type=0x{msg_type:04X}, payload={payload.hex()}")

        # Check if it's a response to a command
        if msg_type >= 0xC000:
            self._handle_response(msg_type, payload)
        # Otherwise it's an event
        elif msg_type >= 0x8000:
            self._handle_event(msg_type, payload)

    def _handle_response(self, msg_type: int, payload: bytes):
        """Handle response to a command"""
        if msg_type == Command.GET_DEVICE_ID:
            if len(payload) >= 8:
                self.device_id = payload[:8].hex().upper()
                logger.info(f"Device ID: {self.device_id}")

        elif msg_type == Command.GET_FIRMWARE_VERSION:
            if len(payload) >= 3:
                self.firmware = FirmwareVersion(
                    major=payload[0] & 0xFF,
                    minor=payload[1] & 0xFF,
                    patch=payload[2] & 0xFF
                )
                logger.info(f"Firmware: {self.firmware}")

        elif msg_type == Command.GET_BATTERY:
            if len(payload) >= 2:
                self.battery = BatteryStatus(
                    level=payload[0] & 0xFF,
                    charging=payload[1] != 0
                )
                logger.info(f"Battery: {self.battery}")

        elif msg_type == Command.GET_DEVICE_STATE:
            if len(payload) >= 2:
                self.status = DeviceStatus(
                    state=DeviceState.from_byte(payload[0]),
                    codec=CodecType.from_byte(payload[1])
                )
                logger.info(f"Device status: {self.status}")

        elif msg_type == Command.SET_DEVICE_STATE:
            if len(payload) >= 1:
                muted = payload[0] == 0
                logger.info(f"Device state set: {'MUTED' if muted else 'UNMUTED'}")

        elif msg_type == Command.GET_BITRATE:
            if len(payload) >= 4:
                self.bitrate = (
                    payload[0] |
                    (payload[1] << 8) |
                    (payload[2] << 16) |
                    (payload[3] << 24)
                )
                logger.info(f"Bitrate: {self.bitrate} bps")

        # Signal response received
        self._last_response = payload
        self._response_event.set()

    def _handle_event(self, event_type: int, payload: bytes):
        """Handle event notification from device"""
        if event_type == Event.ERROR:
            logger.warning("Device error received")

        elif event_type == Event.INVALID_PARAM:
            logger.warning("Invalid parameter error")

        elif event_type == Event.UNKNOWN_MESSAGE:
            logger.warning("Unknown message error")

        elif event_type == Event.BUTTON_DOUBLE_PRESS:
            logger.info("Button double-press detected")
            if self._on_button_double_press:
                self._on_button_double_press()

        elif event_type == Event.BUTTON_HOLD:
            if len(payload) >= 1:
                pressed = payload[0] == 1
                logger.info(f"Button {'pressed' if pressed else 'released'}")
                if self._on_button_hold:
                    self._on_button_hold(pressed)

        elif event_type == Event.DEVICE_STATE:
            if len(payload) >= 2:
                new_status = DeviceStatus(
                    state=DeviceState.from_byte(payload[0]),
                    codec=CodecType.from_byte(payload[1])
                )
                self.status = new_status
                logger.info(f"Device state changed: {new_status}")
                if self._on_device_state_change:
                    self._on_device_state_change(new_status)

        elif event_type == Event.BATTERY_LEVEL:
            if len(payload) >= 1:
                level = payload[0] & 0xFF
                if self.battery:
                    self.battery.level = level
                logger.info(f"Battery level: {level}%")
                if self._on_battery_change:
                    self._on_battery_change(level)

        elif event_type == Event.CHARGING:
            if len(payload) >= 1:
                charging = payload[0] != 0
                if self.battery:
                    self.battery.charging = charging
                logger.info(f"Charging: {charging}")
                if self._on_charging_change:
                    self._on_charging_change(charging)

    def _on_audio_notification(self, sender: BleakGATTCharacteristic, data: bytes):
        """Handle notifications from audio characteristic"""
        complete_frame = self.audio_reassembler.process(data)
        if complete_frame:
            logger.debug(f"Complete audio frame: {len(complete_frame)} bytes")
            if self._audio_callback:
                self._audio_callback(complete_frame)

    # -------------------------------------------------------------------------
    # Command Methods
    # -------------------------------------------------------------------------

    async def _send_command(self, command: int, data: bytes = b'', wait_response: bool = True) -> Optional[bytes]:
        """
        Send a command to the device.

        Args:
            command: Command code
            data: Optional payload data
            wait_response: Whether to wait for response

        Returns:
            Response payload if wait_response=True
        """
        if not self.connected:
            logger.error("Not connected")
            return None

        # Encode packet: [CMD_LO][CMD_HI][DATA...]
        packet = bytes([command & 0xFF, (command >> 8) & 0xFF]) + data

        logger.debug(f"Sending command 0x{command:04X}: {packet.hex()}")

        # Clear previous response
        self._response_event.clear()
        self._last_response = None

        try:
            await self.client.write_gatt_char(CONTROL_CHAR_UUID, packet, response=True)

            if wait_response:
                # Wait for response with timeout
                try:
                    await asyncio.wait_for(self._response_event.wait(), timeout=5.0)
                    return self._last_response
                except asyncio.TimeoutError:
                    logger.warning(f"Timeout waiting for response to 0x{command:04X}")
                    return None

        except Exception as e:
            logger.error(f"Failed to send command: {e}")
            return None

    async def get_device_id(self) -> Optional[str]:
        """Get the device ID (8-byte hex string)"""
        await self._send_command(Command.GET_DEVICE_ID)
        return self.device_id

    async def get_firmware_version(self) -> Optional[FirmwareVersion]:
        """Get the firmware version"""
        await self._send_command(Command.GET_FIRMWARE_VERSION)
        return self.firmware

    async def get_battery(self) -> Optional[BatteryStatus]:
        """Get battery level and charging status"""
        await self._send_command(Command.GET_BATTERY)
        return self.battery

    async def get_device_state(self) -> Optional[DeviceStatus]:
        """Get current device state and codec"""
        await self._send_command(Command.GET_DEVICE_STATE)
        return self.status

    async def get_bitrate(self) -> Optional[int]:
        """Get audio bitrate"""
        await self._send_command(Command.GET_BITRATE)
        return self.bitrate

    async def set_mute(self, mute: bool) -> bool:
        """
        Set device mute state.

        Args:
            mute: True to mute (stop recording), False to unmute (start recording)

        Returns:
            True if command sent successfully
        """
        # Note: APK sends 1 to unmute, 0 to mute (inverted from parameter)
        payload = bytes([0 if mute else 1])
        result = await self._send_command(Command.SET_DEVICE_STATE, payload)
        return result is not None

    async def start_recording(self) -> bool:
        """Start recording (unmute device)"""
        return await self.set_mute(False)

    async def stop_recording(self) -> bool:
        """Stop recording (mute device)"""
        return await self.set_mute(True)

    async def power_off(self) -> bool:
        """Power off the device (will disconnect)"""
        logger.info("Sending power off command...")
        await self._send_command(Command.POWER_OFF, wait_response=False)
        return True

    async def initialize(self) -> bool:
        """
        Run device initialization sequence.
        Queries device ID, firmware, battery, and state.

        Returns:
            True if all queries successful
        """
        if not self.connected:
            return False

        logger.info("Initializing device...")

        # Query all device info
        await self.get_device_id()
        await self.get_firmware_version()
        await self.get_battery()
        await self.get_device_state()
        await self.get_bitrate()

        success = all([
            self.device_id is not None,
            self.firmware is not None,
            self.battery is not None,
            self.status is not None
        ])

        if success:
            logger.info("Device initialization complete")
        else:
            logger.warning("Device initialization incomplete")

        return success

    # -------------------------------------------------------------------------
    # Callback Registration
    # -------------------------------------------------------------------------

    def on_audio(self, callback: Callable[[bytes], None]):
        """Register callback for complete audio frames"""
        self._audio_callback = callback

    def on_button_double_press(self, callback: Callable[[], None]):
        """Register callback for button double-press events"""
        self._on_button_double_press = callback

    def on_button_hold(self, callback: Callable[[bool], None]):
        """Register callback for button hold events"""
        self._on_button_hold = callback

    def on_device_state_change(self, callback: Callable[[DeviceStatus], None]):
        """Register callback for device state changes"""
        self._on_device_state_change = callback

    def on_battery_change(self, callback: Callable[[int], None]):
        """Register callback for battery level changes"""
        self._on_battery_change = callback

    def on_charging_change(self, callback: Callable[[bool], None]):
        """Register callback for charging state changes"""
        self._on_charging_change = callback


# ============================================================================
# Device Scanner
# ============================================================================

async def scan_for_bee(timeout: float = 10.0) -> Optional[str]:
    """
    Scan for Bee Pioneer device.

    Args:
        timeout: Scan timeout in seconds

    Returns:
        Device address if found, None otherwise
    """
    logger.info(f"Scanning for Bee device ({timeout}s)...")

    devices = await BleakScanner.discover(timeout=timeout)

    for device in devices:
        # Check by name
        if device.name and "bee" in device.name.lower():
            logger.info(f"Found Bee: {device.name} at {device.address}")
            return device.address

        # Check by advertised service UUID
        if SERVICE_UUID.lower() in [str(uuid).lower() for uuid in (device.metadata.get('uuids', []) or [])]:
            logger.info(f"Found Bee by service UUID at {device.address}")
            return device.address

    logger.warning("Bee device not found")
    return None


# ============================================================================
# Main Demo
# ============================================================================

async def main():
    """Demo: connect to device and display info"""
    import argparse

    parser = argparse.ArgumentParser(description="Bee Pioneer BLE Client")
    parser.add_argument("--address", "-a", default=DEFAULT_DEVICE_ADDRESS,
                        help=f"Device BLE address (default: {DEFAULT_DEVICE_ADDRESS})")
    parser.add_argument("--scan", "-s", action="store_true",
                        help="Scan for device instead of using address")
    args = parser.parse_args()

    address = args.address

    if args.scan:
        found = await scan_for_bee()
        if found:
            address = found
        else:
            logger.error("Device not found during scan")
            return

    # Create client and connect
    client = BeeClient()

    # Register event callbacks
    def on_double_press():
        print("\n*** DOUBLE PRESS DETECTED ***\n")

    def on_hold(pressed: bool):
        print(f"\n*** BUTTON {'PRESSED' if pressed else 'RELEASED'} ***\n")

    def on_state_change(status: DeviceStatus):
        print(f"\n*** STATE CHANGED: {status} ***\n")

    client.on_button_double_press(on_double_press)
    client.on_button_hold(on_hold)
    client.on_device_state_change(on_state_change)

    # Audio frame counter
    audio_frames = []

    def on_audio(frame: bytes):
        audio_frames.append(frame)
        print(f"\rAudio frames: {len(audio_frames)}", end="", flush=True)

    client.on_audio(on_audio)

    try:
        if not await client.connect(address):
            return

        # Initialize device
        await client.initialize()

        # Print status
        print("\n" + "="*50)
        print("BEE PIONEER STATUS")
        print("="*50)
        print(f"Device ID:  {client.device_id}")
        print(f"Firmware:   {client.firmware}")
        print(f"Battery:    {client.battery}")
        print(f"Status:     {client.status}")
        print(f"Bitrate:    {client.bitrate} bps" if client.bitrate else "Bitrate:    N/A")
        print("="*50)

        print("\nListening for events (Ctrl+C to exit)...")
        print("Press device button to see events")

        # Keep running to receive events
        while True:
            await asyncio.sleep(1)

    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
    finally:
        await client.disconnect()
        if audio_frames:
            print(f"\nReceived {len(audio_frames)} audio frames")


if __name__ == "__main__":
    asyncio.run(main())
