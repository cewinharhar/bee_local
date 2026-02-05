"""Device API schemas."""

from typing import Optional

from pydantic import BaseModel


class DeviceConnectRequest(BaseModel):
    """Request to connect to a device."""

    address: Optional[str] = None  # Use default if not provided


class DeviceScanResponse(BaseModel):
    """Response from device scan."""

    found: bool
    address: Optional[str] = None
    name: Optional[str] = None


class FirmwareInfo(BaseModel):
    """Firmware version info."""

    major: int
    minor: int
    patch: int


class BatteryInfo(BaseModel):
    """Battery status info."""

    level: int
    charging: bool


class StatusInfo(BaseModel):
    """Device status info."""

    state: str
    state_value: int
    codec: str
    codec_value: int


class DeviceInfoResponse(BaseModel):
    """Full device information response."""

    connected: bool
    address: Optional[str] = None
    device_id: Optional[str] = None
    firmware: Optional[FirmwareInfo] = None
    battery: Optional[BatteryInfo] = None
    status: Optional[StatusInfo] = None
    bitrate: Optional[int] = None
    # Platform info
    platform: Optional[str] = None
    notifications_enabled: bool = False
    write_only_mode: bool = True  # True on macOS


class DeviceStatusResponse(BaseModel):
    """Simple device status response."""

    connected: bool
    address: Optional[str] = None
    battery_level: Optional[int] = None
    charging: Optional[bool] = None
    state: Optional[str] = None
