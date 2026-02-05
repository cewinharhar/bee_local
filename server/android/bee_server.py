#!/usr/bin/env python3
"""
Bee Service - Android Standalone Server

A single-file FastAPI server for running on Android (Termux).
Full BLE support including notifications and audio streaming.

Usage:
    pip install fastapi uvicorn bleak pydantic-settings
    python bee_server.py

Access:
    http://PHONE_IP:8000/docs
"""

import asyncio
import json
import logging
import platform
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import IntEnum
from pathlib import Path
from typing import Callable, Optional
from uuid import uuid4

from bleak import BleakClient, BleakScanner
from bleak.backends.characteristic import BleakGATTCharacteristic
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

# =============================================================================
# Configuration
# =============================================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("bee-service")

# Data directory
DATA_DIR = Path.home() / "bee-data"
DATA_DIR.mkdir(exist_ok=True)
RECORDINGS_DIR = DATA_DIR / "recordings"
RECORDINGS_DIR.mkdir(exist_ok=True)

# =============================================================================
# BLE Protocol
# =============================================================================

SERVICE_UUID = "03d5d5c4-a86c-11ee-9d89-8f2089a49e7e"
CONTROL_CHAR_UUID = "05e1f93c-d8d0-5ed8-dd88-379e4c1a3e3e"
AUDIO_CHAR_UUID = "b189a505-a86c-11ee-a5fb-8f2089a49e7e"
MANUFACTURER_ID = 0xBEEE


class Command(IntEnum):
    GET_DEVICE_ID = 0xC00E
    GET_FIRMWARE_VERSION = 0xC005
    GET_BATTERY = 0xC00F
    GET_DEVICE_STATE = 0xC00A
    SET_DEVICE_STATE = 0xC006
    POWER_OFF = 0xC007
    GET_BITRATE = 0xC009


class Event(IntEnum):
    ERROR = 0x8000
    BUTTON_DOUBLE_PRESS = 0x8003
    BUTTON_HOLD = 0x8004
    DEVICE_STATE = 0x8005
    BATTERY_LEVEL = 0x8006
    CHARGING = 0x8007


class DeviceState(IntEnum):
    MUTE = 0
    RECORDING = 1
    SLEEP_HW_VAD = 2
    POWER_OFF = 3
    SLEEP_SW_VAD = 4


class CodecType(IntEnum):
    OPUS = 0
    AAC = 1


@dataclass
class DeviceInfo:
    device_id: Optional[str] = None
    firmware: Optional[str] = None
    battery_level: Optional[int] = None
    charging: Optional[bool] = None
    state: Optional[int] = None
    codec: Optional[int] = None
    bitrate: Optional[int] = None


# =============================================================================
# Audio Reassembler
# =============================================================================


class AudioReassembler:
    def __init__(self):
        self.buffer = bytearray()
        self.current_frame_id = -1
        self.expected_size = 0

    def process(self, data: bytes) -> Optional[bytes]:
        if len(data) < 2:
            return None
        frame_id = data[0] & 0x07
        frame_size = (data[0] >> 3) | (data[1] << 5)
        payload = data[2:]

        if frame_id != self.current_frame_id:
            self.buffer = bytearray()
            self.current_frame_id = frame_id
            self.expected_size = frame_size

        self.buffer.extend(payload)

        if len(self.buffer) >= self.expected_size:
            complete = bytes(self.buffer[: self.expected_size])
            self.buffer = bytearray()
            self.current_frame_id = -1
            return complete
        return None

    def reset(self):
        self.buffer = bytearray()
        self.current_frame_id = -1
        self.expected_size = 0


# =============================================================================
# BLE Client
# =============================================================================


class BeeClient:
    def __init__(self):
        self.client: Optional[BleakClient] = None
        self.address: Optional[str] = None
        self._connected = False
        self.notifications_enabled = False
        self.info = DeviceInfo()
        self.audio_reassembler = AudioReassembler()

        # Callbacks
        self._event_callbacks: list[Callable] = []
        self._audio_callbacks: list[Callable] = []
        self._response_event = asyncio.Event()
        self._last_response: Optional[bytes] = None

    @property
    def connected(self) -> bool:
        return self._connected and self.client and self.client.is_connected

    async def connect(self, address: str) -> bool:
        self.address = address
        logger.info(f"Connecting to {address}...")

        try:
            self.client = BleakClient(address, disconnected_callback=self._on_disconnect)
            await self.client.connect()

            if not self.client.is_connected:
                return False

            self._connected = True
            logger.info("Connected!")

            # Enable notifications
            try:
                await self.client.start_notify(CONTROL_CHAR_UUID, self._on_control)
                await self.client.start_notify(AUDIO_CHAR_UUID, self._on_audio)
                self.notifications_enabled = True
                logger.info("Notifications enabled")
            except Exception as e:
                logger.warning(f"Notifications failed: {e}")
                self.notifications_enabled = False

            return True

        except Exception as e:
            logger.error(f"Connection failed: {e}")
            self._connected = False
            return False

    async def disconnect(self):
        if self.client and self.client.is_connected:
            await self.client.disconnect()
        self._connected = False

    def _on_disconnect(self, client):
        logger.info("Disconnected")
        self._connected = False
        self.audio_reassembler.reset()
        self._emit_event("device_disconnected", {})

    def _on_control(self, sender: BleakGATTCharacteristic, data: bytes):
        if len(data) < 2:
            return
        msg_type = data[0] | (data[1] << 8)
        payload = data[2:]

        # Handle responses
        if msg_type == Command.GET_DEVICE_ID and len(payload) >= 8:
            self.info.device_id = payload[:8].hex().upper()
        elif msg_type == Command.GET_FIRMWARE_VERSION and len(payload) >= 3:
            self.info.firmware = f"{payload[0]}.{payload[1]}.{payload[2]}"
        elif msg_type == Command.GET_BATTERY and len(payload) >= 2:
            self.info.battery_level = payload[0]
            self.info.charging = payload[1] != 0
        elif msg_type == Command.GET_DEVICE_STATE and len(payload) >= 2:
            self.info.state = payload[0]
            self.info.codec = payload[1]
        elif msg_type == Command.GET_BITRATE and len(payload) >= 4:
            self.info.bitrate = int.from_bytes(payload[:4], "little")

        # Handle events
        elif msg_type == Event.BUTTON_DOUBLE_PRESS:
            self._emit_event("button_double_press", {})
        elif msg_type == Event.BUTTON_HOLD and len(payload) >= 1:
            self._emit_event("button_hold", {"pressed": payload[0] == 1})
        elif msg_type == Event.DEVICE_STATE and len(payload) >= 2:
            self.info.state = payload[0]
            self.info.codec = payload[1]
            self._emit_event("device_state", {"state": payload[0], "codec": payload[1]})
        elif msg_type == Event.BATTERY_LEVEL and len(payload) >= 1:
            self.info.battery_level = payload[0]
            self._emit_event("battery_update", {"level": payload[0]})
        elif msg_type == Event.CHARGING and len(payload) >= 1:
            self.info.charging = payload[0] != 0
            self._emit_event("charging", {"charging": payload[0] != 0})

        self._last_response = payload
        self._response_event.set()

    def _on_audio(self, sender: BleakGATTCharacteristic, data: bytes):
        frame = self.audio_reassembler.process(data)
        if frame:
            for cb in self._audio_callbacks:
                try:
                    cb(frame)
                except:
                    pass

    def _emit_event(self, event_type: str, data: dict):
        for cb in self._event_callbacks:
            try:
                cb(event_type, data)
            except:
                pass

    async def send_command(self, cmd: int, payload: bytes = b"") -> Optional[bytes]:
        if not self.connected:
            return None

        packet = bytes([cmd & 0xFF, (cmd >> 8) & 0xFF]) + payload
        self._response_event.clear()
        self._last_response = None

        await self.client.write_gatt_char(CONTROL_CHAR_UUID, packet, response=False)

        if self.notifications_enabled:
            try:
                await asyncio.wait_for(self._response_event.wait(), timeout=5.0)
                return self._last_response
            except asyncio.TimeoutError:
                return None
        return None

    async def initialize(self):
        await self.send_command(Command.GET_DEVICE_ID)
        await self.send_command(Command.GET_FIRMWARE_VERSION)
        await self.send_command(Command.GET_BATTERY)
        await self.send_command(Command.GET_DEVICE_STATE)
        await self.send_command(Command.GET_BITRATE)

    async def start_recording(self):
        return await self.send_command(Command.SET_DEVICE_STATE, b"\x01")

    async def stop_recording(self):
        return await self.send_command(Command.SET_DEVICE_STATE, b"\x00")

    async def power_off(self):
        await self.send_command(Command.POWER_OFF)

    def on_event(self, callback: Callable):
        self._event_callbacks.append(callback)

    def on_audio(self, callback: Callable):
        self._audio_callbacks.append(callback)


# Global client
bee = BeeClient()


# =============================================================================
# Scanner
# =============================================================================


async def scan_for_bee(timeout: float = 10.0) -> Optional[str]:
    logger.info(f"Scanning for Bee ({timeout}s)...")
    devices = await BleakScanner.discover(timeout=timeout)

    for device in devices:
        if device.name and device.name.lower() == "bee":
            logger.info(f"Found: {device.name} at {device.address}")
            return device.address

        if device.metadata:
            mfr = device.metadata.get("manufacturer_data", {})
            if MANUFACTURER_ID in mfr:
                logger.info(f"Found by mfr ID at {device.address}")
                return device.address

            uuids = device.metadata.get("uuids", []) or []
            for uuid in uuids:
                if "d5c4" in str(uuid).lower():
                    logger.info(f"Found by UUID at {device.address}")
                    return device.address

    logger.warning("Bee not found")
    return None


# =============================================================================
# FastAPI App
# =============================================================================


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Bee Service...")
    yield
    if bee.connected:
        await bee.disconnect()
    logger.info("Shutting down...")


app = FastAPI(
    title="Bee Service",
    description="Control your Bee Pioneer device",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================================
# API Models
# =============================================================================


class ConnectRequest(BaseModel):
    address: Optional[str] = None


# =============================================================================
# API Endpoints
# =============================================================================


@app.get("/")
async def root():
    return {
        "service": "Bee Service",
        "version": "1.0.0",
        "platform": platform.system(),
        "docs": "/docs",
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "connected": bee.connected,
        "notifications": bee.notifications_enabled,
        "platform": platform.system(),
    }


@app.post("/scan")
async def scan(timeout: float = 10.0):
    address = await scan_for_bee(timeout)
    return {"found": address is not None, "address": address}


@app.post("/connect")
async def connect(request: ConnectRequest):
    address = request.address
    if not address:
        address = await scan_for_bee()
        if not address:
            raise HTTPException(404, "Bee device not found")

    success = await bee.connect(address)
    if not success:
        raise HTTPException(500, "Connection failed")

    await bee.initialize()
    return {
        "status": "connected",
        "address": address,
        "notifications": bee.notifications_enabled,
    }


@app.post("/disconnect")
async def disconnect():
    await bee.disconnect()
    return {"status": "disconnected"}


@app.get("/status")
async def status():
    if not bee.connected:
        return {"connected": False}

    return {
        "connected": True,
        "address": bee.address,
        "device_id": bee.info.device_id,
        "firmware": bee.info.firmware,
        "battery_level": bee.info.battery_level,
        "charging": bee.info.charging,
        "state": DeviceState(bee.info.state).name if bee.info.state is not None else None,
        "codec": CodecType(bee.info.codec).name if bee.info.codec is not None else None,
        "bitrate": bee.info.bitrate,
        "notifications": bee.notifications_enabled,
    }


@app.post("/start")
async def start_recording():
    if not bee.connected:
        raise HTTPException(400, "Not connected")
    await bee.start_recording()
    return {"status": "recording"}


@app.post("/stop")
async def stop_recording():
    if not bee.connected:
        raise HTTPException(400, "Not connected")
    await bee.stop_recording()
    return {"status": "stopped"}


@app.post("/mute")
async def mute():
    return await stop_recording()


@app.post("/unmute")
async def unmute():
    return await start_recording()


@app.post("/poweroff")
async def poweroff():
    if not bee.connected:
        raise HTTPException(400, "Not connected")
    await bee.power_off()
    return {"status": "powering_off"}


@app.post("/refresh")
async def refresh():
    if not bee.connected:
        raise HTTPException(400, "Not connected")
    await bee.initialize()
    return await status()


# =============================================================================
# WebSocket for Events
# =============================================================================

connected_websockets: set[WebSocket] = set()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    connected_websockets.add(websocket)
    logger.info(f"WebSocket connected. Total: {len(connected_websockets)}")

    # Register event callback
    async def send_event(event_type: str, data: dict):
        msg = json.dumps({"type": event_type, "data": data})
        for ws in list(connected_websockets):
            try:
                await ws.send_text(msg)
            except:
                connected_websockets.discard(ws)

    def event_callback(event_type: str, data: dict):
        asyncio.create_task(send_event(event_type, data))

    bee.on_event(event_callback)

    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        pass
    finally:
        connected_websockets.discard(websocket)
        logger.info(f"WebSocket disconnected. Total: {len(connected_websockets)}")


# =============================================================================
# Main
# =============================================================================

if __name__ == "__main__":
    import uvicorn

    print("\n" + "=" * 50)
    print("BEE SERVICE - Android")
    print("=" * 50)
    print(f"Platform: {platform.system()}")
    print(f"Data dir: {DATA_DIR}")
    print("\nStarting server on http://0.0.0.0:8000")
    print("API docs: http://YOUR_IP:8000/docs")
    print("=" * 50 + "\n")

    uvicorn.run(app, host="0.0.0.0", port=8000)
