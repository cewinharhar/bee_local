"""Recording database model."""

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID, uuid4

from sqlmodel import Field, SQLModel


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Recording(SQLModel, table=True):
    """Audio recording from the Bee device."""

    __tablename__ = "recordings"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    # Recording metadata
    duration_seconds: Optional[float] = Field(default=None)
    codec: str = Field(default="opus")  # "opus" | "aac"
    file_path: str = Field(default="")
    file_size_bytes: int = Field(default=0)

    # Status: "recording" | "completed" | "failed"
    status: str = Field(default="recording")

    # Device state at time of recording (JSON)
    device_state: Optional[str] = Field(default=None)

    # Optional metadata
    title: Optional[str] = Field(default=None)
    notes: Optional[str] = Field(default=None)
