"""Transcript API schemas."""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class TranscriptSegment(BaseModel):
    """A segment of transcribed text with timing."""

    start: float
    end: float
    text: str
    confidence: Optional[float] = None


class TranscriptCreate(BaseModel):
    """Request to create a new transcript."""

    recording_id: UUID
    language: Optional[str] = None  # Auto-detect if not provided


class TranscriptPublic(BaseModel):
    """Public transcript information."""

    id: UUID
    recording_id: UUID
    created_at: datetime
    text: str
    segments: list[TranscriptSegment]
    language: str
    model: str
    duration_seconds: float
    status: str
    error_message: Optional[str] = None


class TranscriptsPublic(BaseModel):
    """Paginated list of transcripts."""

    data: list[TranscriptPublic]
    count: int
