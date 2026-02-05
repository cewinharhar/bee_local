"""
Bee Pioneer BLE Protocol Constants

BLE UUIDs, command codes, event codes, and data structures for
communicating with the Bee Pioneer device.

Based on reverse-engineered Android APK v1.0.1.
"""

from dataclasses import dataclass
from enum import IntEnum


# =============================================================================
# BLE UUIDs (APK v1.0.1 - VERIFIED WORKING)
# =============================================================================

# Primary Bee service
SERVICE_UUID = "03d5d5c4-a86c-11ee-9d89-8f2089a49e7e"
SERVICE_UUID_SHORT = "0xD5C4"  # 16-bit short form for advertising

# Control characteristic - commands and events (Notify, Write, Write NR)
CONTROL_CHAR_UUID = "05e1f93c-d8d0-5ed8-dd88-379e4c1a3e3e"

# Audio characteristic - audio stream (Notify only)
AUDIO_CHAR_UUID = "b189a505-a86c-11ee-a5fb-8f2089a49e7e"

# Client Characteristic Configuration Descriptor (for enabling notifications)
CCCD_UUID = "00002902-0000-1000-8000-00805f9b34fb"

# SMP Service (MCUmgr / firmware updates)
SMP_SERVICE_UUID = "8d53dc1d-1db7-4cd3-868b-8a527460aa84"
SMP_CHAR_UUID = "da2e7828-fbce-4e01-ae9e-261174997c48"

# Manufacturer ID for scanning
MANUFACTURER_ID = 0xBEEE


# =============================================================================
# Command Codes (sent to device)
# =============================================================================


class Command(IntEnum):
    """BLE command codes sent to device via control characteristic."""

    GET_TX_LEVEL = 0xC002
    GET_CHARGING_SPEED = 0xC004
    GET_FIRMWARE_VERSION = 0xC005
    SET_DEVICE_STATE = 0xC006
    POWER_OFF = 0xC007
    GET_BITRATE = 0xC009
    GET_DEVICE_STATE = 0xC00A
    GET_DEVICE_ID = 0xC00E
    GET_BATTERY = 0xC00F


# =============================================================================
# Event Codes (received from device)
# =============================================================================


class Event(IntEnum):
    """BLE event notification codes received from device."""

    ERROR = 0x8000
    INVALID_PARAM = 0x8001
    UNKNOWN_MESSAGE = 0x8002
    BUTTON_DOUBLE_PRESS = 0x8003
    BUTTON_HOLD = 0x8004
    DEVICE_STATE = 0x8005
    BATTERY_LEVEL = 0x8006
    CHARGING = 0x8007


# =============================================================================
# Device State Enum
# =============================================================================


class DeviceState(IntEnum):
    """Device operational states."""

    MUTE = 0
    RECORDING = 1
    SLEEP_HW_VAD = 2
    POWER_OFF = 3
    SLEEP_SW_VAD = 4
    UNKNOWN = 255

    @classmethod
    def from_byte(cls, value: int) -> "DeviceState":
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
            255: "UNKNOWN",
        }
        return names.get(self.value, f"UNKNOWN({self.value})")


# =============================================================================
# Codec Type Enum
# =============================================================================


class CodecType(IntEnum):
    """Audio codec types."""

    OPUS = 0
    AAC = 1
    UNKNOWN = 255

    @classmethod
    def from_byte(cls, value: int) -> "CodecType":
        try:
            return cls(value)
        except ValueError:
            return cls.UNKNOWN

    def __str__(self) -> str:
        names = {0: "OPUS", 1: "AAC", 255: "UNKNOWN"}
        return names.get(self.value, f"UNKNOWN({self.value})")


# =============================================================================
# Response Data Classes
# =============================================================================


@dataclass
class FirmwareVersion:
    """Device firmware version."""

    major: int
    minor: int
    patch: int

    def __str__(self) -> str:
        return f"v{self.major}.{self.minor}.{self.patch}"

    def to_dict(self) -> dict:
        return {"major": self.major, "minor": self.minor, "patch": self.patch}


@dataclass
class BatteryStatus:
    """Battery level and charging status."""

    level: int  # 0-100%
    charging: bool

    def __str__(self) -> str:
        charging_str = " (charging)" if self.charging else ""
        return f"{self.level}%{charging_str}"

    def to_dict(self) -> dict:
        return {"level": self.level, "charging": self.charging}


@dataclass
class DeviceStatus:
    """Device state and codec information."""

    state: DeviceState
    codec: CodecType

    def __str__(self) -> str:
        return f"State: {self.state}, Codec: {self.codec}"

    def to_dict(self) -> dict:
        return {
            "state": self.state.name,
            "state_value": self.state.value,
            "codec": self.codec.name,
            "codec_value": self.codec.value,
        }
