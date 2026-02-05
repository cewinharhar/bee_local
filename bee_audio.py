#!/usr/bin/env python3
"""
Bee Pioneer Audio Capture

Audio streaming and file saving for Bee Pioneer device.
Supports OPUS and AAC codecs.

Usage:
    python bee_audio.py [--address ADDRESS] [--duration SECONDS] [--output FILE]
"""

import asyncio
import logging
import os
import struct
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import BinaryIO, Callable, List, Optional

from bee_client import BeeClient, CodecType, DeviceState, DEFAULT_DEVICE_ADDRESS


logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


# ============================================================================
# Audio Session
# ============================================================================

@dataclass
class AudioSession:
    """Represents a recording session"""
    start_time: float = field(default_factory=time.time)
    codec: CodecType = CodecType.OPUS
    frames: List[bytes] = field(default_factory=list)
    total_bytes: int = 0

    @property
    def duration(self) -> float:
        return time.time() - self.start_time

    @property
    def frame_count(self) -> int:
        return len(self.frames)

    def add_frame(self, frame: bytes):
        self.frames.append(frame)
        self.total_bytes += len(frame)


# ============================================================================
# OGG Opus Writer
# ============================================================================

class OggOpusWriter:
    """
    Writes OPUS audio frames to an OGG container file.

    OGG container format is required for most players to recognize OPUS audio.
    """

    def __init__(self, file_path: str, sample_rate: int = 16000, channels: int = 1):
        self.file_path = file_path
        self.sample_rate = sample_rate
        self.channels = channels
        self.file: Optional[BinaryIO] = None
        self.granule_pos = 0
        self.page_sequence = 0
        self.serial_number = int(time.time()) & 0xFFFFFFFF

    def open(self):
        """Open file and write OGG headers"""
        self.file = open(self.file_path, 'wb')
        self._write_id_header()
        self._write_comment_header()

    def _write_ogg_page(self, data: bytes, header_type: int = 0, granule_pos: int = 0):
        """Write an OGG page"""
        # OGG page header
        header = bytearray()
        header.extend(b'OggS')  # Capture pattern
        header.append(0)  # Version
        header.append(header_type)  # Header type
        header.extend(struct.pack('<Q', granule_pos))  # Granule position
        header.extend(struct.pack('<I', self.serial_number))  # Serial number
        header.extend(struct.pack('<I', self.page_sequence))  # Page sequence
        header.extend(struct.pack('<I', 0))  # CRC (placeholder)

        # Segment table
        segments = []
        remaining = len(data)
        offset = 0
        while remaining > 0:
            seg_size = min(255, remaining)
            segments.append(seg_size)
            remaining -= seg_size
            offset += seg_size
        if len(data) % 255 == 0 and len(data) > 0:
            segments.append(0)  # Indicate continuation

        header.append(len(segments))
        header.extend(segments)

        # Calculate CRC
        page = bytes(header) + data
        crc = self._crc32(page)
        header[22:26] = struct.pack('<I', crc)

        # Write page
        self.file.write(bytes(header) + data)
        self.page_sequence += 1

    def _crc32(self, data: bytes) -> int:
        """Calculate OGG CRC32"""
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

    def _write_id_header(self):
        """Write OpusHead identification header"""
        header = bytearray()
        header.extend(b'OpusHead')  # Magic signature
        header.append(1)  # Version
        header.append(self.channels)  # Channel count
        header.extend(struct.pack('<H', 0))  # Pre-skip
        header.extend(struct.pack('<I', self.sample_rate))  # Input sample rate
        header.extend(struct.pack('<h', 0))  # Output gain
        header.append(0)  # Channel mapping family

        self._write_ogg_page(bytes(header), header_type=0x02)  # BOS flag

    def _write_comment_header(self):
        """Write OpusTags comment header"""
        vendor = b'Bee Pioneer Client'
        header = bytearray()
        header.extend(b'OpusTags')
        header.extend(struct.pack('<I', len(vendor)))
        header.extend(vendor)
        header.extend(struct.pack('<I', 0))  # No user comments

        self._write_ogg_page(bytes(header))

    def write_frame(self, frame: bytes, duration_samples: int = 960):
        """
        Write an OPUS audio frame.

        Args:
            frame: OPUS encoded audio frame
            duration_samples: Frame duration in samples (typically 960 for 20ms @ 48kHz)
        """
        if not self.file:
            raise RuntimeError("File not opened")

        self.granule_pos += duration_samples
        self._write_ogg_page(frame, granule_pos=self.granule_pos)

    def close(self):
        """Close the file and write final page"""
        if self.file:
            # Write empty EOS page
            self._write_ogg_page(b'', header_type=0x04, granule_pos=self.granule_pos)
            self.file.close()
            self.file = None

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


# ============================================================================
# Raw Audio Writer
# ============================================================================

class RawAudioWriter:
    """
    Writes raw audio frames to a file without container format.

    Useful for debugging or when codec is unknown.
    """

    def __init__(self, file_path: str):
        self.file_path = file_path
        self.file: Optional[BinaryIO] = None
        self.frame_count = 0

    def open(self):
        self.file = open(self.file_path, 'wb')

    def write_frame(self, frame: bytes):
        if not self.file:
            raise RuntimeError("File not opened")
        # Write frame length prefix (4 bytes) + frame data
        self.file.write(struct.pack('<I', len(frame)))
        self.file.write(frame)
        self.frame_count += 1

    def close(self):
        if self.file:
            self.file.close()
            self.file = None

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


# ============================================================================
# Audio Recorder
# ============================================================================

class AudioRecorder:
    """
    High-level audio recording from Bee Pioneer device.

    Usage:
        recorder = AudioRecorder()
        await recorder.start("C4:3E:05:F6:F8:91")
        await asyncio.sleep(10)  # Record for 10 seconds
        await recorder.stop()
        recorder.save("recording.opus")
    """

    def __init__(self):
        self.client = BeeClient()
        self.session: Optional[AudioSession] = None
        self._recording = False
        self._on_frame: Optional[Callable[[bytes, int], None]] = None

    @property
    def recording(self) -> bool:
        return self._recording

    def on_frame(self, callback: Callable[[bytes, int], None]):
        """Register callback for each audio frame (frame_data, frame_number)"""
        self._on_frame = callback

    async def connect(self, address: str = DEFAULT_DEVICE_ADDRESS) -> bool:
        """Connect to device"""
        return await self.client.connect(address)

    async def start(self, address: Optional[str] = None) -> bool:
        """
        Start recording audio.

        Args:
            address: Device address (optional if already connected)

        Returns:
            True if recording started
        """
        # Connect if needed
        if not self.client.connected:
            if address:
                if not await self.client.connect(address):
                    return False
            else:
                logger.error("Not connected and no address provided")
                return False

        # Initialize device
        await self.client.initialize()

        # Create new session
        codec = self.client.status.codec if self.client.status else CodecType.OPUS
        self.session = AudioSession(codec=codec)

        # Register audio callback
        def on_audio(frame: bytes):
            if self.session and self._recording:
                self.session.add_frame(frame)
                if self._on_frame:
                    self._on_frame(frame, self.session.frame_count)

        self.client.on_audio(on_audio)

        # Start recording
        self._recording = True
        await self.client.start_recording()

        logger.info(f"Recording started (codec: {codec})")
        return True

    async def stop(self) -> Optional[AudioSession]:
        """
        Stop recording.

        Returns:
            The completed AudioSession
        """
        if not self._recording:
            return None

        self._recording = False

        # Stop device recording
        if self.client.connected:
            await self.client.stop_recording()

        logger.info(f"Recording stopped: {self.session.frame_count} frames, "
                    f"{self.session.total_bytes} bytes, {self.session.duration:.1f}s")

        return self.session

    async def disconnect(self):
        """Disconnect from device"""
        await self.client.disconnect()

    def save(self, output_path: str, session: Optional[AudioSession] = None) -> bool:
        """
        Save recorded audio to file.

        Args:
            output_path: Output file path
            session: AudioSession to save (uses current session if not provided)

        Returns:
            True if save successful
        """
        session = session or self.session
        if not session or not session.frames:
            logger.error("No audio data to save")
            return False

        # Determine format from extension
        ext = Path(output_path).suffix.lower()

        try:
            if ext in ('.opus', '.ogg') and session.codec == CodecType.OPUS:
                # Write OGG Opus container
                with OggOpusWriter(output_path) as writer:
                    for frame in session.frames:
                        writer.write_frame(frame)
                logger.info(f"Saved {session.frame_count} frames to {output_path}")

            elif ext == '.aac' and session.codec == CodecType.AAC:
                # Write raw AAC frames
                with open(output_path, 'wb') as f:
                    for frame in session.frames:
                        f.write(frame)
                logger.info(f"Saved raw AAC to {output_path}")

            elif ext == '.raw':
                # Write raw frames with length prefix
                with RawAudioWriter(output_path) as writer:
                    for frame in session.frames:
                        writer.write_frame(frame)
                logger.info(f"Saved {session.frame_count} raw frames to {output_path}")

            else:
                # Default: write raw concatenated frames
                with open(output_path, 'wb') as f:
                    for frame in session.frames:
                        f.write(frame)
                logger.info(f"Saved raw audio to {output_path}")

            return True

        except Exception as e:
            logger.error(f"Failed to save audio: {e}")
            return False


# ============================================================================
# Main Demo
# ============================================================================

async def main():
    """Demo: record audio for specified duration"""
    import argparse

    parser = argparse.ArgumentParser(description="Bee Pioneer Audio Recorder")
    parser.add_argument("--address", "-a", default=DEFAULT_DEVICE_ADDRESS,
                        help=f"Device BLE address (default: {DEFAULT_DEVICE_ADDRESS})")
    parser.add_argument("--duration", "-d", type=int, default=30,
                        help="Recording duration in seconds (default: 30)")
    parser.add_argument("--output", "-o", default=None,
                        help="Output file path (default: bee_recording_TIMESTAMP.opus)")
    args = parser.parse_args()

    # Generate default output filename
    if args.output is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        args.output = f"bee_recording_{timestamp}.opus"

    recorder = AudioRecorder()

    # Progress display
    def on_frame(frame: bytes, frame_num: int):
        print(f"\rFrames: {frame_num}, Bytes: {recorder.session.total_bytes}", end="", flush=True)

    recorder.on_frame(on_frame)

    try:
        print(f"Connecting to {args.address}...")
        if not await recorder.connect(args.address):
            print("Connection failed")
            return

        print(f"Starting recording ({args.duration}s)...")
        if not await recorder.start():
            print("Failed to start recording")
            return

        print(f"Recording... (Ctrl+C to stop early)")

        # Record for specified duration
        try:
            await asyncio.sleep(args.duration)
        except asyncio.CancelledError:
            pass

        print("\nStopping recording...")
        session = await recorder.stop()

        if session and session.frames:
            print(f"\nSaving to {args.output}...")
            recorder.save(args.output, session)
            print(f"Done! Recorded {session.frame_count} frames ({session.total_bytes} bytes)")
        else:
            print("\nNo audio data captured")

    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        session = await recorder.stop()
        if session and session.frames:
            print(f"Saving partial recording to {args.output}...")
            recorder.save(args.output, session)

    finally:
        await recorder.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
