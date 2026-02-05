"""Transcript management endpoints."""

import json
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException
from sqlmodel import select

from app.api.deps import SessionDep
from app.core.config import settings
from app.models.recording import Recording
from app.models.transcript import Transcript
from app.schemas.transcript import (
    TranscriptCreate,
    TranscriptPublic,
    TranscriptSegment,
    TranscriptsPublic,
)
from app.services.transcription.whisper import whisper_service

router = APIRouter(prefix="/transcripts", tags=["transcripts"])


def transcript_to_public(transcript: Transcript) -> TranscriptPublic:
    """Convert transcript model to public schema."""
    segments = json.loads(transcript.segments) if transcript.segments else []
    return TranscriptPublic(
        id=transcript.id,
        recording_id=transcript.recording_id,
        created_at=transcript.created_at,
        text=transcript.text,
        segments=[TranscriptSegment(**s) for s in segments],
        language=transcript.language,
        model=transcript.model,
        duration_seconds=transcript.duration_seconds,
        status=transcript.status,
        error_message=transcript.error_message,
    )


@router.get("", response_model=TranscriptsPublic)
async def list_transcripts(
    session: SessionDep,
    skip: int = 0,
    limit: int = 100,
):
    """List all transcripts."""
    statement = select(Transcript).offset(skip).limit(limit).order_by(Transcript.created_at.desc())
    result = await session.execute(statement)
    transcripts = result.scalars().all()

    count_statement = select(Transcript)
    count_result = await session.execute(count_statement)
    count = len(count_result.scalars().all())

    return TranscriptsPublic(
        data=[transcript_to_public(t) for t in transcripts],
        count=count,
    )


@router.get("/{transcript_id}", response_model=TranscriptPublic)
async def get_transcript(session: SessionDep, transcript_id: UUID):
    """Get a specific transcript."""
    transcript = await session.get(Transcript, transcript_id)
    if not transcript:
        raise HTTPException(status_code=404, detail="Transcript not found")
    return transcript_to_public(transcript)


@router.post("", response_model=TranscriptPublic)
async def create_transcript(
    session: SessionDep,
    background_tasks: BackgroundTasks,
    request: TranscriptCreate,
):
    """Create a new transcript for a recording."""
    # Verify recording exists
    recording = await session.get(Recording, request.recording_id)
    if not recording:
        raise HTTPException(status_code=404, detail="Recording not found")

    if recording.status != "completed":
        raise HTTPException(status_code=400, detail="Recording not completed")

    # Check if audio file exists
    audio_path = settings.RECORDINGS_DIR / f"{request.recording_id}.opus"
    if not audio_path.exists():
        raise HTTPException(status_code=404, detail="Audio file not found")

    # Create transcript record
    transcript = Transcript(
        recording_id=request.recording_id,
        status="pending",
        model=settings.WHISPER_MODEL,
    )
    session.add(transcript)
    await session.commit()
    await session.refresh(transcript)

    # Start transcription in background
    background_tasks.add_task(
        process_transcription,
        transcript.id,
        audio_path,
        request.language,
    )

    return transcript_to_public(transcript)


async def process_transcription(
    transcript_id: UUID,
    audio_path,
    language: str | None,
):
    """Background task to process transcription."""
    from app.core.db import async_session

    async with async_session() as session:
        transcript = await session.get(Transcript, transcript_id)
        if not transcript:
            return

        transcript.status = "processing"
        await session.commit()

        try:
            # Run transcription
            result = await whisper_service.transcribe(audio_path, language)

            # Update transcript
            transcript.text = result.text
            transcript.segments = json.dumps(
                [
                    {
                        "start": s.start,
                        "end": s.end,
                        "text": s.text,
                        "confidence": s.confidence,
                    }
                    for s in result.segments
                ]
            )
            transcript.language = result.language
            transcript.model = result.model
            transcript.duration_seconds = result.duration
            transcript.status = "completed"

        except Exception as e:
            transcript.status = "failed"
            transcript.error_message = str(e)

        await session.commit()


@router.delete("/{transcript_id}")
async def delete_transcript(session: SessionDep, transcript_id: UUID):
    """Delete a transcript."""
    transcript = await session.get(Transcript, transcript_id)
    if not transcript:
        raise HTTPException(status_code=404, detail="Transcript not found")

    await session.delete(transcript)
    await session.commit()

    return {"status": "deleted", "transcript_id": str(transcript_id)}


@router.get("/recording/{recording_id}", response_model=TranscriptsPublic)
async def get_transcripts_for_recording(session: SessionDep, recording_id: UUID):
    """Get all transcripts for a recording."""
    statement = select(Transcript).where(Transcript.recording_id == recording_id)
    result = await session.execute(statement)
    transcripts = result.scalars().all()

    return TranscriptsPublic(
        data=[transcript_to_public(t) for t in transcripts],
        count=len(transcripts),
    )
