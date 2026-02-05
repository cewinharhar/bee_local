"""Health check endpoints."""

from fastapi import APIRouter

from app.services.ble.manager import ble_manager
from app.services.llm.manager import llm_manager
from app.services.transcription.whisper import whisper_service

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
async def health_check():
    """Basic health check."""
    return {
        "status": "healthy",
        "service": "bee-service",
    }


@router.get("/ble")
async def ble_health():
    """BLE subsystem health check."""
    import platform

    return {
        "status": "healthy" if ble_manager.connected else "disconnected",
        "connected": ble_manager.connected,
        "device_id": ble_manager.device_id,
        "notifications_enabled": ble_manager.notifications_enabled,
        "write_only_mode": ble_manager.write_only_mode,
        "platform": platform.system(),
        "platform_note": (
            "macOS: Write-only mode (notifications not supported). Use Linux for full functionality."
            if platform.system() == "Darwin"
            else "Full functionality available."
        ),
    }


@router.get("/transcription")
async def transcription_health():
    """Transcription subsystem health check."""
    available = await whisper_service.is_available()
    model_info = whisper_service.get_model_info()

    return {
        "status": "healthy" if available else "unavailable",
        "available": available,
        "model": model_info,
    }


@router.get("/llm")
async def llm_health():
    """LLM subsystem health check."""
    providers = llm_manager.list_providers()
    availability = await llm_manager.check_availability()

    any_available = any(availability.values())

    return {
        "status": "healthy" if any_available else "no_providers",
        "active_provider": llm_manager.active_provider_name,
        "providers": [
            {
                "name": p["name"],
                "type": p["type"],
                "available": availability.get(p["name"], False),
            }
            for p in providers
        ],
    }
