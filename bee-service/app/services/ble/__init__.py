from app.services.ble.client import BeeClient, scan_for_bee
from app.services.ble.manager import ble_manager
from app.services.ble.protocol import (
    AUDIO_CHAR_UUID,
    CONTROL_CHAR_UUID,
    SERVICE_UUID,
    SMP_CHAR_UUID,
    SMP_SERVICE_UUID,
    BatteryStatus,
    CodecType,
    Command,
    DeviceState,
    DeviceStatus,
    Event,
    FirmwareVersion,
)

__all__ = [
    # Client
    "BeeClient",
    "scan_for_bee",
    "ble_manager",
    # UUIDs
    "SERVICE_UUID",
    "CONTROL_CHAR_UUID",
    "AUDIO_CHAR_UUID",
    "SMP_SERVICE_UUID",
    "SMP_CHAR_UUID",
    # Enums
    "Command",
    "Event",
    "DeviceState",
    "CodecType",
    # Data classes
    "FirmwareVersion",
    "BatteryStatus",
    "DeviceStatus",
]
