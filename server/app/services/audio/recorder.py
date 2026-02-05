"""
Audio Recorder

High-level recording management integrating BLE audio streaming
with file storage.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID, uuid4

from app.services.audio.storage import AudioStorage, OggOpusWriter
from app.services.ble.manager import ble_manager
from app.services.ble.protocol import CodecType

logger = logging.getLogger(__name__)


@dataclass
class RecordingSession:
    """Active recording session state."""

    id: UUID
    started_at: datetime
    codec: CodecType = CodecType.OPUS
    frames: list[bytes] = field(default_factory=list)
    total_bytes: int = 0

    @property
    def frame_count(self) -> int:
        return len(self.frames)

    @property
    def duration_seconds(self) -> float:
        # Assuming 20ms frames for OPUS
        return self.frame_count * 0.02


class AudioRecorder:
    """
    Manages audio recording from the Bee device.

    Coordinates BLE audio streaming with file storage.
    """

    def __init__(self):
        self._storage = AudioStorage()
        self._session: Optional[RecordingSession] = None
        self._writer: Optional[OggOpusWriter] = None
        self._lock = asyncio.Lock()

    @property
    def is_recording(self) -> bool:
        return self._session is not None

    @property
    def current_session(self) -> Optional[RecordingSession]:
        return self._session

    async def start(self) -> Optional[UUID]:
        """
        Start a new recording session.

        Returns:
            Recording ID if started successfully, None otherwise
        """
        async with self._lock:
            if self._session:
                logger.warning("Recording already in progress")
                return self._session.id

            if not ble_manager.connected:
                logger.error("Device not connected")
                return None

            # Create new session
            recording_id = uuid4()
            self._session = RecordingSession(
                id=recording_id,
                started_at=datetime.now(timezone.utc),
                codec=ble_manager.status.codec if ble_manager.status else CodecType.OPUS,
            )

            # Create file writer
            self._writer = self._storage.create_writer(recording_id)
            self._writer.open()

            # Subscribe to audio events
            ble_manager.subscribe("audio_frame", self._on_audio_frame)

            # Start recording on device
            await ble_manager.start_recording()

            logger.info(f"Started recording: {recording_id}")
            return recording_id

    async def stop(self) -> Optional[RecordingSession]:
        """
        Stop the current recording session.

        Returns:
            Completed recording session, or None if not recording
        """
        async with self._lock:
            if not self._session:
                logger.warning("No recording in progress")
                return None

            # Stop recording on device
            await ble_manager.stop_recording()

            # Unsubscribe from audio events
            ble_manager.unsubscribe("audio_frame", self._on_audio_frame)

            # Close file writer
            if self._writer:
                self._writer.close()
                self._writer = None

            # Get completed session
            session = self._session
            self._session = None

            logger.info(
                f"Stopped recording: {session.id} "
                f"({session.frame_count} frames, {session.duration_seconds:.1f}s)"
            )
            return session

    def _on_audio_frame(self, event: str, data: dict):
        """Handle incoming audio frame."""
        if not self._session or not self._writer:
            return

        frame = data.get("frame")
        if not frame:
            return

        # Store frame
        self._session.frames.append(frame)
        self._session.total_bytes += len(frame)

        # Write to file
        try:
            self._writer.write_frame(frame)
        except Exception as e:
            logger.error(f"Error writing audio frame: {e}")

    async def get_session_info(self) -> Optional[dict]:
        """Get current recording session info."""
        if not self._session:
            return None

        return {
            "id": str(self._session.id),
            "started_at": self._session.started_at.isoformat(),
            "codec": self._session.codec.name,
            "frame_count": self._session.frame_count,
            "total_bytes": self._session.total_bytes,
            "duration_seconds": self._session.duration_seconds,
        }


# Singleton instance
audio_recorder = AudioRecorder()
