"""Transcript database model."""

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID, uuid4

from sqlmodel import Field, SQLModel


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Transcript(SQLModel, table=True):
    """Transcription of a recording."""

    __tablename__ = "transcripts"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    recording_id: UUID = Field(foreign_key="recordings.id", index=True)
    created_at: datetime = Field(default_factory=utc_now)

    # Transcription content
    text: str = Field(default="")  # Full transcribed text
    segments: str = Field(default="[]")  # JSON array of segments with timestamps

    # Transcription metadata
    language: str = Field(default="en")
    model: str = Field(default="whisper-base")
    duration_seconds: float = Field(default=0.0)

    # Status: "pending" | "processing" | "completed" | "failed"
    status: str = Field(default="pending")
    error_message: Optional[str] = Field(default=None)
