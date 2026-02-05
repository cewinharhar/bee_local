"""
Audio Processing

Utilities for processing audio frames from the Bee device.
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)


class AudioProcessor:
    """Process and analyze audio frames."""

    def __init__(self):
        self.frame_count = 0
        self.total_bytes = 0

    def process_frame(self, frame: bytes) -> Optional[bytes]:
        """
        Process an audio frame.

        Args:
            frame: Raw audio frame data

        Returns:
            Processed frame (currently passthrough)
        """
        self.frame_count += 1
        self.total_bytes += len(frame)
        return frame

    def reset(self):
        """Reset processor state."""
        self.frame_count = 0
        self.total_bytes = 0

    @property
    def stats(self) -> dict:
        """Get processing statistics."""
        return {
            "frame_count": self.frame_count,
            "total_bytes": self.total_bytes,
        }
