"""
Audio Storage

OGG Opus file writer and audio file storage management.
"""

import logging
import struct
import zlib
from pathlib import Path
from typing import Optional
from uuid import UUID

from app.core.config import settings

logger = logging.getLogger(__name__)


class OggOpusWriter:
    """
    Write OPUS audio frames to an OGG container.

    Implements the OGG page structure with proper headers for OPUS codec.
    """

    def __init__(self, path: Path):
        self.path = path
        self.file = None
        self.page_sequence = 0
        self.granule_position = 0
        self.serial_number = 0x42454520  # "BEE "

        # OPUS parameters (48kHz mono is typical for BLE audio)
        self.sample_rate = 48000
        self.channels = 1
        self.frame_duration_ms = 20  # 20ms frames typical for OPUS

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def open(self):
        """Open file and write headers."""
        self.file = open(self.path, "wb")
        self._write_id_header()
        self._write_comment_header()

    def close(self):
        """Close the file."""
        if self.file:
            self.file.close()
            self.file = None

    def write_frame(self, frame: bytes):
        """Write an OPUS frame as an OGG page."""
        if not self.file:
            raise RuntimeError("File not open")

        # Calculate granule position (samples)
        samples_per_frame = (self.sample_rate * self.frame_duration_ms) // 1000
        self.granule_position += samples_per_frame

        self._write_page(frame, granule=self.granule_position)

    def _write_page(
        self,
        data: bytes,
        granule: int = 0,
        bos: bool = False,
        eos: bool = False,
    ):
        """Write an OGG page."""
        # Header type flag
        header_type = 0
        if bos:
            header_type |= 0x02
        if eos:
            header_type |= 0x04

        # Segment table
        segments = []
        remaining = len(data)
        while remaining > 0:
            seg_size = min(255, remaining)
            segments.append(seg_size)
            remaining -= seg_size
        if not segments or segments[-1] == 255:
            segments.append(0)

        # Build header
        header = struct.pack(
            "<4sBBqIIIB",
            b"OggS",  # Capture pattern
            0,  # Version
            header_type,  # Header type
            granule,  # Granule position
            self.serial_number,  # Serial number
            self.page_sequence,  # Page sequence
            0,  # Checksum (placeholder)
            len(segments),  # Number of segments
        )
        header += bytes(segments)

        # Calculate CRC
        page = header + data
        crc = self._crc32(page)
        page = page[:22] + struct.pack("<I", crc) + page[26:]

        self.file.write(page)
        self.page_sequence += 1

    def _write_id_header(self):
        """Write OpusHead identification header."""
        # OpusHead structure
        head = struct.pack(
            "<8sBBHIhB",
            b"OpusHead",  # Magic signature
            1,  # Version
            self.channels,  # Channel count
            0,  # Pre-skip
            self.sample_rate,  # Input sample rate
            0,  # Output gain
            0,  # Channel mapping family
        )
        self._write_page(head, bos=True)

    def _write_comment_header(self):
        """Write OpusTags comment header."""
        vendor = b"Bee Service"
        tags = struct.pack("<8sI", b"OpusTags", len(vendor)) + vendor
        tags += struct.pack("<I", 0)  # No user comments
        self._write_page(tags)

    @staticmethod
    def _crc32(data: bytes) -> int:
        """Calculate OGG CRC32."""
        # OGG uses a custom CRC polynomial
        crc = 0
        for byte in data:
            crc ^= byte << 24
            for _ in range(8):
                if crc & 0x80000000:
                    crc = (crc << 1) ^ 0x04C11DB7
                else:
                    crc <<= 1
                crc &= 0xFFFFFFFF
        return crc


class AudioStorage:
    """Manage audio file storage."""

    def __init__(self, base_dir: Optional[Path] = None):
        self.base_dir = base_dir or settings.RECORDINGS_DIR
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def get_recording_path(self, recording_id: UUID, extension: str = ".opus") -> Path:
        """Get path for a recording file."""
        return self.base_dir / f"{recording_id}{extension}"

    def create_writer(self, recording_id: UUID) -> OggOpusWriter:
        """Create a new OGG Opus writer for a recording."""
        path = self.get_recording_path(recording_id)
        return OggOpusWriter(path)

    def delete_recording(self, recording_id: UUID) -> bool:
        """Delete a recording file."""
        path = self.get_recording_path(recording_id)
        if path.exists():
            path.unlink()
            return True
        return False

    def get_file_size(self, recording_id: UUID) -> int:
        """Get size of a recording file in bytes."""
        path = self.get_recording_path(recording_id)
        return path.stat().st_size if path.exists() else 0

    def recording_exists(self, recording_id: UUID) -> bool:
        """Check if recording file exists."""
        return self.get_recording_path(recording_id).exists()
