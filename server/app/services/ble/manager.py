"""
BLE Connection Manager

Singleton manager for BLE device connection state.
Provides a shared client instance across the application.
"""

import asyncio
import logging
from typing import Optional

from app.services.ble.client import BeeClient, scan_for_bee
from app.services.ble.protocol import BatteryStatus, DeviceStatus, FirmwareVersion

logger = logging.getLogger(__name__)


class BLEManager:
    """
    Singleton manager for BLE device connection.

    Maintains a single BeeClient instance and provides
    thread-safe access to connection state.
    """

    def __init__(self):
        self._client: Optional[BeeClient] = None
        self._lock = asyncio.Lock()
        self._event_callbacks: dict[str, list] = {
            "device_connected": [],
            "device_disconnected": [],
            "battery_update": [],
            "charging_update": [],
            "button_double_press": [],
            "button_hold": [],
            "device_state_change": [],
            "audio_frame": [],
        }

    @property
    def client(self) -> Optional[BeeClient]:
        """Get the current BLE client instance."""
        return self._client

    @property
    def connected(self) -> bool:
        """Check if device is connected."""
        return self._client is not None and self._client.connected

    @property
    def notifications_enabled(self) -> bool:
        """Check if notifications are enabled (False on macOS)."""
        return self._client.notifications_enabled if self._client else False

    @property
    def write_only_mode(self) -> bool:
        """Check if in write-only mode (True on macOS)."""
        return self._client.write_only_mode if self._client else True

    @property
    def device_id(self) -> Optional[str]:
        """Get connected device ID."""
        return self._client.device_id if self._client else None

    @property
    def firmware(self) -> Optional[FirmwareVersion]:
        """Get connected device firmware version."""
        return self._client.firmware if self._client else None

    @property
    def battery(self) -> Optional[BatteryStatus]:
        """Get connected device battery status."""
        return self._client.battery if self._client else None

    @property
    def status(self) -> Optional[DeviceStatus]:
        """Get connected device status."""
        return self._client.status if self._client else None

    async def scan(self, timeout: Optional[float] = None) -> Optional[str]:
        """Scan for Bee device."""
        return await scan_for_bee(timeout)

    async def connect(self, address: Optional[str] = None) -> bool:
        """
        Connect to Bee device.

        Args:
            address: Device address (uses default if not provided)

        Returns:
            True if connection successful
        """
        async with self._lock:
            # Disconnect existing connection
            if self._client and self._client.connected:
                await self._client.disconnect()

            # Create new client
            self._client = BeeClient()

            # Register internal callbacks
            self._setup_callbacks()

            # Connect
            success = await self._client.connect(address)

            if success:
                # Initialize device
                await self._client.initialize()
                # Notify listeners
                await self._emit("device_connected", {"address": self._client.address})

            return success

    async def disconnect(self) -> bool:
        """Disconnect from device."""
        async with self._lock:
            if self._client:
                await self._client.disconnect()
                await self._emit("device_disconnected", {})
                return True
            return False

    def _setup_callbacks(self):
        """Set up internal callbacks on the client."""
        if not self._client:
            return

        def on_disconnect():
            asyncio.create_task(self._emit("device_disconnected", {}))

        def on_battery_change(level: int):
            asyncio.create_task(
                self._emit(
                    "battery_update",
                    {
                        "level": level,
                        "charging": (
                            self._client.battery.charging if self._client.battery else False
                        ),
                    },
                )
            )

        def on_charging_change(charging: bool):
            asyncio.create_task(self._emit("charging_update", {"charging": charging}))

        def on_button_double_press():
            asyncio.create_task(
                self._emit("button_double_press", {"action": "double"})
            )

        def on_button_hold(pressed: bool):
            asyncio.create_task(
                self._emit("button_hold", {"pressed": pressed})
            )

        def on_device_state_change(status: DeviceStatus):
            asyncio.create_task(
                self._emit("device_state_change", status.to_dict())
            )

        def on_audio(frame: bytes):
            asyncio.create_task(
                self._emit("audio_frame", {"size": len(frame), "frame": frame})
            )

        self._client.on_disconnect(on_disconnect)
        self._client.on_battery_change(on_battery_change)
        self._client.on_charging_change(on_charging_change)
        self._client.on_button_double_press(on_button_double_press)
        self._client.on_button_hold(on_button_hold)
        self._client.on_device_state_change(on_device_state_change)
        self._client.on_audio(on_audio)

    # -------------------------------------------------------------------------
    # Device Commands
    # -------------------------------------------------------------------------

    async def get_device_info(self) -> dict:
        """Get all device information."""
        import platform

        if not self._client or not self._client.connected:
            return {"connected": False}

        return {
            "connected": True,
            "address": self._client.address,
            "device_id": self._client.device_id,
            "firmware": self._client.firmware.to_dict() if self._client.firmware else None,
            "battery": self._client.battery.to_dict() if self._client.battery else None,
            "status": self._client.status.to_dict() if self._client.status else None,
            "bitrate": self._client.bitrate,
            # Platform info
            "platform": platform.system(),
            "notifications_enabled": self._client.notifications_enabled,
            "write_only_mode": self._client.write_only_mode,
        }

    async def refresh_status(self) -> Optional[dict]:
        """Refresh device status from device."""
        if not self._client or not self._client.connected:
            return None

        await self._client.get_battery()
        await self._client.get_device_state()

        return await self.get_device_info()

    async def start_recording(self) -> bool:
        """Start recording on device."""
        if not self._client or not self._client.connected:
            return False
        return await self._client.start_recording()

    async def stop_recording(self) -> bool:
        """Stop recording on device."""
        if not self._client or not self._client.connected:
            return False
        return await self._client.stop_recording()

    async def mute(self) -> bool:
        """Mute device."""
        if not self._client or not self._client.connected:
            return False
        return await self._client.set_mute(True)

    async def unmute(self) -> bool:
        """Unmute device."""
        if not self._client or not self._client.connected:
            return False
        return await self._client.set_mute(False)

    async def power_off(self) -> bool:
        """Power off device."""
        if not self._client or not self._client.connected:
            return False
        return await self._client.power_off()

    # -------------------------------------------------------------------------
    # Event System
    # -------------------------------------------------------------------------

    def subscribe(self, event: str, callback):
        """Subscribe to an event."""
        if event in self._event_callbacks:
            self._event_callbacks[event].append(callback)

    def unsubscribe(self, event: str, callback):
        """Unsubscribe from an event."""
        if event in self._event_callbacks and callback in self._event_callbacks[event]:
            self._event_callbacks[event].remove(callback)

    async def _emit(self, event: str, data: dict):
        """Emit an event to all subscribers."""
        if event not in self._event_callbacks:
            return

        for callback in self._event_callbacks[event]:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(event, data)
                else:
                    callback(event, data)
            except Exception as e:
                logger.error(f"Error in event callback for {event}: {e}")


# Singleton instance
ble_manager = BLEManager()
