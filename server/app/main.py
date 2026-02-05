"""
Bee Service - FastAPI Application

Local-first service for Bee Pioneer device communication,
audio recording, and transcription.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.routing import APIRoute
from starlette.middleware.cors import CORSMiddleware

from app.api.main import api_router
from app.core.config import settings
from app.core.db import init_db
from app.websocket.events import websocket_endpoint

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def custom_generate_unique_id(route: APIRoute) -> str:
    """Generate unique operation IDs for OpenAPI."""
    if route.tags:
        return f"{route.tags[0]}-{route.name}"
    return route.name


def init_llm_providers():
    """Initialize LLM providers from config."""
    from app.services.llm.manager import llm_manager

    # Add Ollama if enabled
    if settings.OLLAMA_ENABLED:
        llm_manager.add_ollama(
            name="ollama",
            base_url=settings.OLLAMA_BASE_URL,
            model=settings.OLLAMA_MODEL,
        )
        logger.info(f"LLM: Ollama configured ({settings.OLLAMA_MODEL})")

    # Add remote LLM (phone) if configured
    if settings.REMOTE_LLM_URL:
        llm_manager.add_remote(
            base_url=settings.REMOTE_LLM_URL,
            name="phone",
            device_name=settings.REMOTE_LLM_DEVICE_NAME,
        )
        logger.info(f"LLM: Remote device configured ({settings.REMOTE_LLM_DEVICE_NAME})")

    # Add OpenAI if key provided
    if settings.OPENAI_API_KEY:
        llm_manager.add_openai(
            api_key=settings.OPENAI_API_KEY,
            name="openai",
            model=settings.OPENAI_MODEL,
        )
        logger.info(f"LLM: OpenAI configured ({settings.OPENAI_MODEL})")

    # Add Anthropic if key provided
    if settings.ANTHROPIC_API_KEY:
        llm_manager.add_anthropic(
            api_key=settings.ANTHROPIC_API_KEY,
            name="anthropic",
            model=settings.ANTHROPIC_MODEL,
        )
        logger.info(f"LLM: Anthropic configured ({settings.ANTHROPIC_MODEL})")

    # Set default provider
    if settings.DEFAULT_LLM_PROVIDER:
        llm_manager.set_active(settings.DEFAULT_LLM_PROVIDER)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    logger.info("Starting Bee Service...")
    await init_db()
    logger.info("Database initialized")

    init_llm_providers()
    logger.info("LLM providers initialized")

    yield

    # Shutdown
    logger.info("Shutting down Bee Service...")


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Local-first service for Bee Pioneer device communication",
    version="0.1.0",
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    generate_unique_id_function=custom_generate_unique_id,
    lifespan=lifespan,
)

# CORS middleware
if settings.all_cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.all_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# API routes
app.include_router(api_router, prefix=settings.API_V1_STR)

# WebSocket endpoint
app.websocket("/ws/events")(websocket_endpoint)


@app.get("/")
async def root():
    """Root endpoint with service info."""
    return {
        "service": "Bee Service",
        "version": "0.1.0",
        "docs": f"{settings.API_V1_STR}/docs",
        "openapi": f"{settings.API_V1_STR}/openapi.json",
    }
