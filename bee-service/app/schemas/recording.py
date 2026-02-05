"""Recording API schemas."""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class RecordingCreate(BaseModel):
    """Request to create a new recording."""

    title: Optional[str] = None
    notes: Optional[str] = None


class RecordingUpdate(BaseModel):
    """Request to update a recording."""

    title: Optional[str] = None
    notes: Optional[str] = None


class RecordingPublic(BaseModel):
    """Public recording information."""

    id: UUID
    created_at: datetime
    duration_seconds: Optional[float]
    codec: str
    file_size_bytes: int
    status: str
    title: Optional[str]
    notes: Optional[str]


class RecordingsPublic(BaseModel):
    """Paginated list of recordings."""

    data: list[RecordingPublic]
    count: int


class RecordingStartResponse(BaseModel):
    """Response when starting a recording."""

    recording_id: UUID
    status: str = "recording"


class RecordingStopResponse(BaseModel):
    """Response when stopping a recording."""

    recording_id: UUID
    duration_seconds: float
    frame_count: int
    file_size_bytes: int
    status: str = "completed"
