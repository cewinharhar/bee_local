"""
Whisper Transcription Service

Local transcription using faster-whisper.
"""

import asyncio
import logging
from pathlib import Path
from typing import Optional

from app.core.config import settings
from app.services.transcription.base import (
    TranscriptionResult,
    TranscriptionSegment,
    TranscriptionService,
)

logger = logging.getLogger(__name__)


class WhisperService(TranscriptionService):
    """
    Local transcription using faster-whisper.

    Uses CTranslate2 for optimized inference on CPU/GPU.
    """

    def __init__(self):
        self._model = None
        self._model_name = settings.WHISPER_MODEL
        self._device = settings.WHISPER_DEVICE
        self._compute_type = settings.WHISPER_COMPUTE_TYPE
        self._loading = False

    async def _ensure_model(self):
        """Load model if not already loaded."""
        if self._model is not None:
            return

        if self._loading:
            # Wait for model to load
            while self._loading:
                await asyncio.sleep(0.1)
            return

        self._loading = True
        try:
            logger.info(f"Loading Whisper model: {self._model_name}")

            # Import here to avoid slow startup
            from faster_whisper import WhisperModel

            # Load in thread pool to not block event loop
            loop = asyncio.get_event_loop()
            self._model = await loop.run_in_executor(
                None,
                lambda: WhisperModel(
                    self._model_name,
                    device=self._device,
                    compute_type=self._compute_type,
                ),
            )

            logger.info(f"Whisper model loaded: {self._model_name}")
        finally:
            self._loading = False

    async def transcribe(
        self,
        audio_path: Path,
        language: Optional[str] = None,
    ) -> TranscriptionResult:
        """
        Transcribe an audio file using Whisper.

        Args:
            audio_path: Path to audio file
            language: Language code (auto-detect if None)

        Returns:
            TranscriptionResult with text and segments
        """
        await self._ensure_model()

        if self._model is None:
            raise RuntimeError("Failed to load Whisper model")

        logger.info(f"Transcribing: {audio_path}")

        # Run transcription in thread pool
        loop = asyncio.get_event_loop()
        segments_iter, info = await loop.run_in_executor(
            None,
            lambda: self._model.transcribe(
                str(audio_path),
                language=language,
                beam_size=5,
                word_timestamps=False,
            ),
        )

        # Collect segments
        segments = []
        full_text_parts = []

        for segment in segments_iter:
            segments.append(
                TranscriptionSegment(
                    start=segment.start,
                    end=segment.end,
                    text=segment.text.strip(),
                    confidence=segment.avg_logprob if hasattr(segment, "avg_logprob") else None,
                )
            )
            full_text_parts.append(segment.text)

        full_text = " ".join(full_text_parts).strip()

        logger.info(
            f"Transcription complete: {len(segments)} segments, "
            f"{info.duration:.1f}s audio, language={info.language}"
        )

        return TranscriptionResult(
            text=full_text,
            segments=segments,
            language=info.language,
            duration=info.duration,
            model=self._model_name,
        )

    async def is_available(self) -> bool:
        """Check if Whisper is available."""
        try:
            import faster_whisper
            return True
        except ImportError:
            return False

    def get_model_info(self) -> dict:
        """Get information about the loaded model."""
        return {
            "name": self._model_name,
            "device": self._device,
            "compute_type": self._compute_type,
            "loaded": self._model is not None,
        }


# Singleton instance
whisper_service = WhisperService()
