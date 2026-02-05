"""
Transcription Service Base

Abstract interface for transcription services.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class TranscriptionSegment:
    """A segment of transcribed text with timing."""

    start: float  # Start time in seconds
    end: float  # End time in seconds
    text: str
    confidence: Optional[float] = None


@dataclass
class TranscriptionResult:
    """Complete transcription result."""

    text: str  # Full transcribed text
    segments: list[TranscriptionSegment]
    language: str
    duration: float  # Audio duration in seconds
    model: str  # Model used for transcription


class TranscriptionService(ABC):
    """Abstract base class for transcription services."""

    @abstractmethod
    async def transcribe(
        self,
        audio_path: Path,
        language: Optional[str] = None,
    ) -> TranscriptionResult:
        """
        Transcribe an audio file.

        Args:
            audio_path: Path to audio file
            language: Language code (auto-detect if None)

        Returns:
            TranscriptionResult with text and segments
        """
        pass

    @abstractmethod
    async def is_available(self) -> bool:
        """Check if the service is available."""
        pass

    @abstractmethod
    def get_model_info(self) -> dict:
        """Get information about the loaded model."""
        pass
