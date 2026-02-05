"""
Bee Pioneer BLE Client

Async BLE client for communicating with the Bee Pioneer device.
Handles connection, commands, events, and audio streaming.

IMPORTANT: macOS Limitations
----------------------------
On macOS, BLE notifications require pairing which CoreBluetooth doesn't
properly support. The client can SEND commands but CANNOT receive
responses/notifications. For full functionality, run on Linux.

- Write commands: ✅ Works on macOS
- Receive notifications: ❌ Fails on macOS (requires pairing)
- Full functionality: ✅ Works on Linux
"""

import asyncio
import logging
import platform
from typing import Callable, Optional

from bleak import BleakClient, BleakScanner
from bleak.backends.characteristic import BleakGATTCharacteristic

from app.core.config import settings
from app.services.ble.protocol import (
    AUDIO_CHAR_UUID,
    CONTROL_CHAR_UUID,
    MANUFACTURER_ID,
    SERVICE_UUID,
    BatteryStatus,
    CodecType,
    Command,
    DeviceState,
    DeviceStatus,
    Event,
    FirmwareVersion,
)

logger = logging.getLogger(__name__)

# Platform detection
IS_MACOS = platform.system() == "Darwin"


class AudioReassembler:
    """Reassembles fragmented audio frames from BLE notifications."""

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
                logger.warning(
                    f"Incomplete frame {self.current_frame_id}: "
                    f"{len(self.buffer)}/{self.expected_size} bytes"
                )
            self.buffer = bytearray()
            self.current_frame_id = frame_id
            self.expected_size = frame_size

        # Accumulate payload
        self.buffer.extend(payload)

        # Check if frame complete
        if len(self.buffer) >= self.expected_size:
            complete_frame = bytes(self.buffer[: self.expected_size])
            self.buffer = bytearray()
            self.current_frame_id = -1
            return complete_frame

        return None

    def reset(self):
        """Reset the reassembler state."""
        self.buffer = bytearray()
        self.current_frame_id = -1
        self.expected_size = 0


class BeeClient:
    """
    BLE client for Bee Pioneer device communication.

    Usage:
        async with BeeClient() as client:
            await client.connect("C4:3E:05:F6:F8:91")
            await client.initialize()
            # Use client...

    Note: On macOS, notifications are not available. Use write_only mode
    for sending commands without expecting responses.
    """

    def __init__(self):
        self.client: Optional[BleakClient] = None
        self.address: Optional[str] = None
        self._connected = False

        # Platform limitations
        self.notifications_enabled = False
        self.write_only_mode = IS_MACOS  # macOS can only write, not receive

        # Device info (populated after initialization - only on Linux)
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
        self._on_disconnect_callback: Optional[Callable[[], None]] = None

        # Response waiting
        self._response_event = asyncio.Event()
        self._last_response: Optional[bytes] = None

    async def __aenter__(self) -> "BeeClient":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.disconnect()

    @property
    def connected(self) -> bool:
        return (
            self._connected
            and self.client is not None
            and self.client.is_connected
        )

    # -------------------------------------------------------------------------
    # Connection Management
    # -------------------------------------------------------------------------

    async def connect(self, address: Optional[str] = None) -> bool:
        """
        Connect to the Bee Pioneer device.

        Args:
            address: BLE MAC address of the device (uses default if not provided)

        Returns:
            True if connection successful
        """
        self.address = address or settings.BEE_DEVICE_ADDRESS
        logger.info(f"Connecting to Bee Pioneer at {self.address}...")

        try:
            self.client = BleakClient(
                self.address, disconnected_callback=self._on_disconnect
            )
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
        """Disconnect from the device."""
        if self.client and self.client.is_connected:
            logger.info("Disconnecting...")
            await self.client.disconnect()
        self._connected = False

    def _on_disconnect(self, client: BleakClient):
        """Called when device disconnects."""
        logger.info("Device disconnected")
        self._connected = False
        self.audio_reassembler.reset()
        if self._on_disconnect_callback:
            self._on_disconnect_callback()

    async def _setup_notifications(self):
        """
        Enable notifications on control and audio characteristics.

        On macOS, this will fail due to CoreBluetooth encryption requirements.
        The client will fall back to write-only mode.
        """
        if not self.client:
            return

        try:
            # Control characteristic - commands and events
            await self.client.start_notify(
                CONTROL_CHAR_UUID, self._on_control_notification
            )
            logger.info("Control notifications enabled")

            # Audio characteristic - audio data stream
            await self.client.start_notify(AUDIO_CHAR_UUID, self._on_audio_notification)
            logger.info("Audio notifications enabled")

            self.notifications_enabled = True
            self.write_only_mode = False

        except Exception as e:
            error_str = str(e)
            if "Encryption" in error_str or "pairing" in error_str.lower():
                logger.warning(
                    "Notifications require pairing (not supported on macOS). "
                    "Running in write-only mode. For full functionality, use Linux."
                )
            else:
                logger.warning(f"Failed to enable notifications: {e}")

            self.notifications_enabled = False
            self.write_only_mode = True

    # -------------------------------------------------------------------------
    # Notification Handlers
    # -------------------------------------------------------------------------

    def _on_control_notification(
        self, sender: BleakGATTCharacteristic, data: bytes
    ):
        """Handle notifications from control characteristic."""
        if len(data) < 2:
            return

        # Decode message type (16-bit little-endian)
        msg_type = data[0] | (data[1] << 8)
        payload = data[2:]

        logger.debug(
            f"Control notification: type=0x{msg_type:04X}, payload={payload.hex()}"
        )

        # Check if it's a response to a command
        if msg_type >= 0xC000:
            self._handle_response(msg_type, payload)
        # Otherwise it's an event
        elif msg_type >= 0x8000:
            self._handle_event(msg_type, payload)

    def _handle_response(self, msg_type: int, payload: bytes):
        """Handle response to a command."""
        if msg_type == Command.GET_DEVICE_ID:
            if len(payload) >= 8:
                self.device_id = payload[:8].hex().upper()
                logger.info(f"Device ID: {self.device_id}")

        elif msg_type == Command.GET_FIRMWARE_VERSION:
            if len(payload) >= 3:
                self.firmware = FirmwareVersion(
                    major=payload[0] & 0xFF,
                    minor=payload[1] & 0xFF,
                    patch=payload[2] & 0xFF,
                )
                logger.info(f"Firmware: {self.firmware}")

        elif msg_type == Command.GET_BATTERY:
            if len(payload) >= 2:
                self.battery = BatteryStatus(
                    level=payload[0] & 0xFF, charging=payload[1] != 0
                )
                logger.info(f"Battery: {self.battery}")

        elif msg_type == Command.GET_DEVICE_STATE:
            if len(payload) >= 2:
                self.status = DeviceStatus(
                    state=DeviceState.from_byte(payload[0]),
                    codec=CodecType.from_byte(payload[1]),
                )
                logger.info(f"Device status: {self.status}")

        elif msg_type == Command.SET_DEVICE_STATE:
            if len(payload) >= 1:
                muted = payload[0] == 0
                logger.info(f"Device state set: {'MUTED' if muted else 'UNMUTED'}")

        elif msg_type == Command.GET_BITRATE:
            if len(payload) >= 4:
                self.bitrate = (
                    payload[0]
                    | (payload[1] << 8)
                    | (payload[2] << 16)
                    | (payload[3] << 24)
                )
                logger.info(f"Bitrate: {self.bitrate} bps")

        # Signal response received
        self._last_response = payload
        self._response_event.set()

    def _handle_event(self, event_type: int, payload: bytes):
        """Handle event notification from device."""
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
                    codec=CodecType.from_byte(payload[1]),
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
        """Handle notifications from audio characteristic."""
        complete_frame = self.audio_reassembler.process(data)
        if complete_frame:
            logger.debug(f"Complete audio frame: {len(complete_frame)} bytes")
            if self._audio_callback:
                self._audio_callback(complete_frame)

    # -------------------------------------------------------------------------
    # Command Methods
    # -------------------------------------------------------------------------

    async def _send_command(
        self, command: int, data: bytes = b"", wait_response: bool = True
    ) -> Optional[bytes]:
        """
        Send a command to the device.

        Args:
            command: Command code
            data: Optional payload data
            wait_response: Whether to wait for response

        Returns:
            Response payload if wait_response=True
        """
        if not self.connected or not self.client:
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
                    await asyncio.wait_for(
                        self._response_event.wait(),
                        timeout=settings.BLE_COMMAND_TIMEOUT,
                    )
                    return self._last_response
                except asyncio.TimeoutError:
                    logger.warning(f"Timeout waiting for response to 0x{command:04X}")
                    return None

        except Exception as e:
            logger.error(f"Failed to send command: {e}")
            return None

        return None

    async def get_device_id(self) -> Optional[str]:
        """Get the device ID (8-byte hex string)."""
        await self._send_command(Command.GET_DEVICE_ID)
        return self.device_id

    async def get_firmware_version(self) -> Optional[FirmwareVersion]:
        """Get the firmware version."""
        await self._send_command(Command.GET_FIRMWARE_VERSION)
        return self.firmware

    async def get_battery(self) -> Optional[BatteryStatus]:
        """Get battery level and charging status."""
        await self._send_command(Command.GET_BATTERY)
        return self.battery

    async def get_device_state(self) -> Optional[DeviceStatus]:
        """Get current device state and codec."""
        await self._send_command(Command.GET_DEVICE_STATE)
        return self.status

    async def get_bitrate(self) -> Optional[int]:
        """Get audio bitrate."""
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
        """Start recording (unmute device)."""
        return await self.set_mute(False)

    async def stop_recording(self) -> bool:
        """Stop recording (mute device)."""
        return await self.set_mute(True)

    async def power_off(self) -> bool:
        """Power off the device (will disconnect)."""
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

        success = all(
            [
                self.device_id is not None,
                self.firmware is not None,
                self.battery is not None,
                self.status is not None,
            ]
        )

        if success:
            logger.info("Device initialization complete")
        else:
            logger.warning("Device initialization incomplete")

        return success

    # -------------------------------------------------------------------------
    # Callback Registration
    # -------------------------------------------------------------------------

    def on_audio(self, callback: Callable[[bytes], None]):
        """Register callback for complete audio frames."""
        self._audio_callback = callback

    def on_button_double_press(self, callback: Callable[[], None]):
        """Register callback for button double-press events."""
        self._on_button_double_press = callback

    def on_button_hold(self, callback: Callable[[bool], None]):
        """Register callback for button hold events."""
        self._on_button_hold = callback

    def on_device_state_change(self, callback: Callable[[DeviceStatus], None]):
        """Register callback for device state changes."""
        self._on_device_state_change = callback

    def on_battery_change(self, callback: Callable[[int], None]):
        """Register callback for battery level changes."""
        self._on_battery_change = callback

    def on_charging_change(self, callback: Callable[[bool], None]):
        """Register callback for charging state changes."""
        self._on_charging_change = callback

    def on_disconnect(self, callback: Callable[[], None]):
        """Register callback for disconnect events."""
        self._on_disconnect_callback = callback


# =============================================================================
# Device Scanner
# =============================================================================


async def scan_for_bee(timeout: Optional[float] = None) -> Optional[str]:
    """
    Scan for Bee Pioneer device.

    Args:
        timeout: Scan timeout in seconds (uses settings default if not provided)

    Returns:
        Device address if found, None otherwise
    """
    scan_timeout = timeout or settings.BLE_SCAN_TIMEOUT
    logger.info(f"Scanning for Bee device ({scan_timeout}s)...")

    devices = await BleakScanner.discover(timeout=scan_timeout)

    for device in devices:
        # Check by name
        if device.name and device.name.lower() == "bee":
            logger.info(f"Found Bee by name: {device.name} at {device.address}")
            return device.address

        # Check by manufacturer ID (0xBEEE)
        if device.metadata:
            mfr_data = device.metadata.get("manufacturer_data", {})
            if MANUFACTURER_ID in mfr_data:
                logger.info(f"Found Bee by manufacturer ID at {device.address}")
                return device.address

        # Check by advertised service UUID (short form d5c4)
        if device.metadata:
            uuids = device.metadata.get("uuids", []) or []
            for uuid in uuids:
                uuid_str = str(uuid).lower()
                if "d5c4" in uuid_str or SERVICE_UUID.lower() in uuid_str:
                    logger.info(f"Found Bee by service UUID at {device.address}")
                    return device.address

    logger.warning("Bee device not found")
    return None
