"""API router aggregation."""

from fastapi import APIRouter

from app.api.routes import device, health, llm, recordings, transcripts

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(device.router)
api_router.include_router(recordings.router)
api_router.include_router(transcripts.router)
api_router.include_router(llm.router)
