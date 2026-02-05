"""Device control endpoints."""

from fastapi import APIRouter, HTTPException

from app.schemas.device import (
    DeviceConnectRequest,
    DeviceInfoResponse,
    DeviceScanResponse,
    DeviceStatusResponse,
)
from app.services.ble.manager import ble_manager

router = APIRouter(prefix="/device", tags=["device"])


@router.get("/status", response_model=DeviceStatusResponse)
async def get_device_status():
    """Get current device connection status."""
    if not ble_manager.connected:
        return DeviceStatusResponse(connected=False)

    battery = ble_manager.battery
    status = ble_manager.status

    return DeviceStatusResponse(
        connected=True,
        address=ble_manager.client.address if ble_manager.client else None,
        battery_level=battery.level if battery else None,
        charging=battery.charging if battery else None,
        state=status.state.name if status else None,
    )


@router.get("/info", response_model=DeviceInfoResponse)
async def get_device_info():
    """Get full device information."""
    info = await ble_manager.get_device_info()
    return DeviceInfoResponse(**info)


@router.post("/scan", response_model=DeviceScanResponse)
async def scan_for_device(timeout: float = 10.0):
    """Scan for Bee device."""
    address = await ble_manager.scan(timeout)

    if address:
        return DeviceScanResponse(found=True, address=address, name="BEE")
    return DeviceScanResponse(found=False)


@router.post("/connect")
async def connect_to_device(request: DeviceConnectRequest):
    """Connect to Bee device."""
    if ble_manager.connected:
        return {"status": "already_connected", "address": ble_manager.client.address}

    success = await ble_manager.connect(request.address)

    if not success:
        raise HTTPException(status_code=500, detail="Failed to connect to device")

    return {
        "status": "connected",
        "address": ble_manager.client.address if ble_manager.client else None,
        "device_id": ble_manager.device_id,
    }


@router.post("/disconnect")
async def disconnect_from_device():
    """Disconnect from device."""
    if not ble_manager.connected:
        return {"status": "not_connected"}

    await ble_manager.disconnect()
    return {"status": "disconnected"}


@router.post("/mute")
async def mute_device():
    """Mute device (stop recording)."""
    if not ble_manager.connected:
        raise HTTPException(status_code=400, detail="Device not connected")

    success = await ble_manager.mute()
    if not success:
        raise HTTPException(status_code=500, detail="Failed to mute device")

    return {"status": "muted"}


@router.post("/unmute")
async def unmute_device():
    """Unmute device (start recording)."""
    if not ble_manager.connected:
        raise HTTPException(status_code=400, detail="Device not connected")

    success = await ble_manager.unmute()
    if not success:
        raise HTTPException(status_code=500, detail="Failed to unmute device")

    return {"status": "unmuted"}


@router.post("/power-off")
async def power_off_device():
    """Power off the device."""
    if not ble_manager.connected:
        raise HTTPException(status_code=400, detail="Device not connected")

    await ble_manager.power_off()
    return {"status": "powering_off"}


@router.post("/refresh")
async def refresh_device_status():
    """Refresh device status from device."""
    if not ble_manager.connected:
        raise HTTPException(status_code=400, detail="Device not connected")

    info = await ble_manager.refresh_status()
    return info
