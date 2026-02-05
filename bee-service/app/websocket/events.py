"""WebSocket event broadcasting."""

import asyncio
import json
import logging
from typing import Set

from fastapi import WebSocket, WebSocketDisconnect

from app.services.ble.manager import ble_manager

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Manages WebSocket connections and broadcasts events."""

    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
        self._subscribed = False

    async def connect(self, websocket: WebSocket):
        """Accept a new WebSocket connection."""
        await websocket.accept()
        self.active_connections.add(websocket)
        logger.info(f"WebSocket connected. Total: {len(self.active_connections)}")

        # Subscribe to BLE events on first connection
        if not self._subscribed:
            self._subscribe_to_events()
            self._subscribed = True

    def disconnect(self, websocket: WebSocket):
        """Remove a WebSocket connection."""
        self.active_connections.discard(websocket)
        logger.info(f"WebSocket disconnected. Total: {len(self.active_connections)}")

    async def broadcast(self, event_type: str, data: dict):
        """Broadcast an event to all connected clients."""
        if not self.active_connections:
            return

        message = json.dumps({"type": event_type, "data": data})

        # Send to all connections, removing any that fail
        disconnected = set()
        for connection in self.active_connections:
            try:
                await connection.send_text(message)
            except Exception as e:
                logger.warning(f"Failed to send to WebSocket: {e}")
                disconnected.add(connection)

        # Clean up disconnected clients
        self.active_connections -= disconnected

    def _subscribe_to_events(self):
        """Subscribe to BLE manager events."""

        async def on_event(event: str, data: dict):
            # Filter out raw audio frames from broadcast (too large)
            if event == "audio_frame":
                data = {"size": data.get("size", 0)}
            await self.broadcast(event, data)

        # Subscribe to all event types
        event_types = [
            "device_connected",
            "device_disconnected",
            "battery_update",
            "charging_update",
            "button_double_press",
            "button_hold",
            "device_state_change",
            "audio_frame",
        ]

        for event_type in event_types:
            ble_manager.subscribe(event_type, on_event)


# Singleton connection manager
connection_manager = ConnectionManager()


async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint handler."""
    await connection_manager.connect(websocket)

    try:
        while True:
            # Keep connection alive, handle any incoming messages
            data = await websocket.receive_text()

            # Echo back for ping/pong
            if data == "ping":
                await websocket.send_text("pong")

    except WebSocketDisconnect:
        connection_manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        connection_manager.disconnect(websocket)
