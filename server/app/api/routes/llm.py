"""LLM provider management endpoints."""

from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.services.llm.base import Message
from app.services.llm.manager import llm_manager

router = APIRouter(prefix="/llm", tags=["llm"])


# =============================================================================
# Request/Response Schemas
# =============================================================================


class ProviderConfig(BaseModel):
    """Configuration for adding a provider."""

    type: str  # "ollama", "openai", "anthropic", "remote", "local-server"
    name: str
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    model: Optional[str] = None
    device_name: Optional[str] = None
    set_active: bool = False


class GenerateRequest(BaseModel):
    """Request for text generation."""

    messages: list[dict]  # [{"role": "user", "content": "..."}]
    temperature: float = 0.7
    max_tokens: Optional[int] = None
    provider: Optional[str] = None  # Use specific provider


class FeatureRequest(BaseModel):
    """Request for high-level features (summarize, insights, etc.)."""

    text: str
    temperature: float = 0.7
    max_tokens: Optional[int] = None
    provider: Optional[str] = None


class SearchRequest(BaseModel):
    """Request for search."""

    query: str
    context: str
    temperature: float = 0.7
    max_tokens: Optional[int] = None
    provider: Optional[str] = None


# =============================================================================
# Provider Management
# =============================================================================


@router.get("/providers")
async def list_providers():
    """List all registered LLM providers."""
    providers = llm_manager.list_providers()
    availability = await llm_manager.check_availability()

    return {
        "providers": [
            {**p, "available": availability.get(p["name"], False)}
            for p in providers
        ],
        "active": llm_manager.active_provider_name,
    }


@router.post("/providers")
async def add_provider(config: ProviderConfig):
    """Add a new LLM provider."""
    try:
        if config.type == "ollama":
            llm_manager.add_ollama(
                name=config.name,
                base_url=config.base_url or "http://localhost:11434",
                model=config.model or "llama3.2",
                set_active=config.set_active,
            )
        elif config.type == "openai":
            if not config.api_key:
                raise HTTPException(status_code=400, detail="API key required for OpenAI")
            llm_manager.add_openai(
                api_key=config.api_key,
                name=config.name,
                model=config.model or "gpt-4o-mini",
                set_active=config.set_active,
            )
        elif config.type == "anthropic":
            if not config.api_key:
                raise HTTPException(status_code=400, detail="API key required for Anthropic")
            llm_manager.add_anthropic(
                api_key=config.api_key,
                name=config.name,
                model=config.model or "claude-3-haiku-20240307",
                set_active=config.set_active,
            )
        elif config.type == "remote":
            if not config.base_url:
                raise HTTPException(status_code=400, detail="Base URL required for remote provider")
            llm_manager.add_remote(
                base_url=config.base_url,
                name=config.name,
                device_name=config.device_name or "phone",
                api_key=config.api_key,
                set_active=config.set_active,
            )
        elif config.type == "local-server":
            if not config.base_url:
                raise HTTPException(status_code=400, detail="Base URL required for local server")
            llm_manager.add_local_server(
                base_url=config.base_url,
                api_key=config.api_key or "not-needed",
                name=config.name,
                model=config.model or "local-model",
                set_active=config.set_active,
            )
        else:
            raise HTTPException(status_code=400, detail=f"Unknown provider type: {config.type}")

        return {"status": "added", "name": config.name, "type": config.type}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/providers/{name}")
async def remove_provider(name: str):
    """Remove an LLM provider."""
    if name not in [p["name"] for p in llm_manager.list_providers()]:
        raise HTTPException(status_code=404, detail="Provider not found")

    llm_manager.unregister_provider(name)
    return {"status": "removed", "name": name}


@router.post("/providers/{name}/activate")
async def activate_provider(name: str):
    """Set a provider as active."""
    if not llm_manager.set_active(name):
        raise HTTPException(status_code=404, detail="Provider not found")

    return {"status": "activated", "name": name}


@router.get("/providers/{name}/available")
async def check_provider_availability(name: str):
    """Check if a specific provider is available."""
    providers = {p["name"]: p for p in llm_manager.list_providers()}
    if name not in providers:
        raise HTTPException(status_code=404, detail="Provider not found")

    availability = await llm_manager.check_availability()
    return {"name": name, "available": availability.get(name, False)}


# =============================================================================
# Generation Endpoints
# =============================================================================


@router.post("/generate")
async def generate(request: GenerateRequest):
    """Generate a response from the LLM."""
    if not llm_manager.active_provider and not request.provider:
        raise HTTPException(status_code=400, detail="No LLM provider configured")

    messages = [Message(role=m["role"], content=m["content"]) for m in request.messages]

    try:
        response = await llm_manager.generate(
            messages=messages,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            provider_name=request.provider,
        )
        return response.to_dict()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate/stream")
async def generate_stream(request: GenerateRequest):
    """Generate a streaming response from the LLM."""
    if not llm_manager.active_provider and not request.provider:
        raise HTTPException(status_code=400, detail="No LLM provider configured")

    messages = [Message(role=m["role"], content=m["content"]) for m in request.messages]

    async def stream_response():
        try:
            async for chunk in llm_manager.generate_stream(
                messages=messages,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                provider_name=request.provider,
            ):
                yield chunk
        except Exception as e:
            yield f"\n[ERROR: {e}]"

    return StreamingResponse(stream_response(), media_type="text/plain")


# =============================================================================
# High-Level Feature Endpoints
# =============================================================================


@router.post("/summarize")
async def summarize_text(request: FeatureRequest):
    """Summarize text content."""
    if not llm_manager.active_provider and not request.provider:
        raise HTTPException(status_code=400, detail="No LLM provider configured")

    try:
        response = await llm_manager.summarize(
            text=request.text,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            provider_name=request.provider,
        )
        return response.to_dict()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/insights")
async def extract_insights(request: FeatureRequest):
    """Extract insights from text."""
    if not llm_manager.active_provider and not request.provider:
        raise HTTPException(status_code=400, detail="No LLM provider configured")

    try:
        response = await llm_manager.extract_insights(
            text=request.text,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            provider_name=request.provider,
        )
        return response.to_dict()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/todos")
async def extract_todos(request: FeatureRequest):
    """Extract action items and todos from text."""
    if not llm_manager.active_provider and not request.provider:
        raise HTTPException(status_code=400, detail="No LLM provider configured")

    try:
        response = await llm_manager.extract_todos(
            text=request.text,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            provider_name=request.provider,
        )
        return response.to_dict()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/search")
async def search_context(request: SearchRequest):
    """Search within context using natural language."""
    if not llm_manager.active_provider and not request.provider:
        raise HTTPException(status_code=400, detail="No LLM provider configured")

    try:
        response = await llm_manager.search(
            query=request.query,
            context=request.context,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            provider_name=request.provider,
        )
        return response.to_dict()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
