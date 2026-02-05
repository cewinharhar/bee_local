"""Recording management endpoints."""

import json
from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from sqlmodel import select

from app.api.deps import SessionDep
from app.core.config import settings
from app.models.recording import Recording
from app.schemas.recording import (
    RecordingPublic,
    RecordingsPublic,
    RecordingStartResponse,
    RecordingStopResponse,
    RecordingUpdate,
)
from app.services.audio.recorder import audio_recorder
from app.services.audio.storage import AudioStorage
from app.services.ble.manager import ble_manager

router = APIRouter(prefix="/recordings", tags=["recordings"])
storage = AudioStorage()


@router.get("", response_model=RecordingsPublic)
async def list_recordings(
    session: SessionDep,
    skip: int = 0,
    limit: int = 100,
):
    """List all recordings."""
    statement = select(Recording).offset(skip).limit(limit).order_by(Recording.created_at.desc())
    result = await session.execute(statement)
    recordings = result.scalars().all()

    count_statement = select(Recording)
    count_result = await session.execute(count_statement)
    count = len(count_result.scalars().all())

    return RecordingsPublic(
        data=[RecordingPublic.model_validate(r) for r in recordings],
        count=count,
    )


@router.get("/{recording_id}", response_model=RecordingPublic)
async def get_recording(session: SessionDep, recording_id: UUID):
    """Get a specific recording."""
    recording = await session.get(Recording, recording_id)
    if not recording:
        raise HTTPException(status_code=404, detail="Recording not found")
    return RecordingPublic.model_validate(recording)


@router.get("/{recording_id}/audio")
async def get_recording_audio(session: SessionDep, recording_id: UUID):
    """Stream the recording audio file."""
    recording = await session.get(Recording, recording_id)
    if not recording:
        raise HTTPException(status_code=404, detail="Recording not found")

    file_path = settings.RECORDINGS_DIR / f"{recording_id}.opus"
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Audio file not found")

    return FileResponse(
        path=file_path,
        media_type="audio/opus",
        filename=f"{recording_id}.opus",
    )


@router.post("/start", response_model=RecordingStartResponse)
async def start_recording(session: SessionDep):
    """Start a new recording."""
    if not ble_manager.connected:
        raise HTTPException(status_code=400, detail="Device not connected")

    if audio_recorder.is_recording:
        raise HTTPException(status_code=400, detail="Recording already in progress")

    recording_id = await audio_recorder.start()
    if not recording_id:
        raise HTTPException(status_code=500, detail="Failed to start recording")

    # Create database record
    device_state = None
    if ble_manager.status:
        device_state = json.dumps(ble_manager.status.to_dict())

    recording = Recording(
        id=recording_id,
        codec=ble_manager.status.codec.name.lower() if ble_manager.status else "opus",
        file_path=str(settings.RECORDINGS_DIR / f"{recording_id}.opus"),
        status="recording",
        device_state=device_state,
    )
    session.add(recording)
    await session.commit()

    return RecordingStartResponse(recording_id=recording_id)


@router.post("/stop", response_model=RecordingStopResponse)
async def stop_recording(session: SessionDep):
    """Stop the current recording."""
    if not audio_recorder.is_recording:
        raise HTTPException(status_code=400, detail="No recording in progress")

    recording_session = await audio_recorder.stop()
    if not recording_session:
        raise HTTPException(status_code=500, detail="Failed to stop recording")

    # Update database record
    recording = await session.get(Recording, recording_session.id)
    if recording:
        recording.status = "completed"
        recording.duration_seconds = recording_session.duration_seconds
        recording.file_size_bytes = storage.get_file_size(recording_session.id)
        await session.commit()

    return RecordingStopResponse(
        recording_id=recording_session.id,
        duration_seconds=recording_session.duration_seconds,
        frame_count=recording_session.frame_count,
        file_size_bytes=storage.get_file_size(recording_session.id),
    )


@router.patch("/{recording_id}", response_model=RecordingPublic)
async def update_recording(
    session: SessionDep,
    recording_id: UUID,
    recording_update: RecordingUpdate,
):
    """Update recording metadata."""
    recording = await session.get(Recording, recording_id)
    if not recording:
        raise HTTPException(status_code=404, detail="Recording not found")

    update_data = recording_update.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(recording, key, value)

    await session.commit()
    await session.refresh(recording)

    return RecordingPublic.model_validate(recording)


@router.delete("/{recording_id}")
async def delete_recording(session: SessionDep, recording_id: UUID):
    """Delete a recording."""
    recording = await session.get(Recording, recording_id)
    if not recording:
        raise HTTPException(status_code=404, detail="Recording not found")

    # Delete audio file
    storage.delete_recording(recording_id)

    # Delete database record
    await session.delete(recording)
    await session.commit()

    return {"status": "deleted", "recording_id": str(recording_id)}


@router.get("/current/status")
async def get_current_recording_status():
    """Get status of current recording session."""
    if not audio_recorder.is_recording:
        return {"recording": False}

    session_info = await audio_recorder.get_session_info()
    return {"recording": True, **session_info}
