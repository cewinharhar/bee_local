"""
Remote LLM Provider

For connecting to an LLM running on another device (e.g., phone).
Uses a simple HTTP API that can be implemented on any platform.
"""

import logging
from typing import AsyncIterator, Optional

import httpx

from app.services.llm.base import LLMProvider, LLMResponse, Message, ProviderType

logger = logging.getLogger(__name__)


class RemoteLLMProvider(LLMProvider):
    """
    Remote LLM provider for phone/tablet/other device.

    Connects to a simple HTTP API that can be implemented
    in a mobile app running a local LLM (e.g., MLC LLM, llama.cpp).

    Expected API endpoints:
    - POST /generate - Generate response
    - POST /generate/stream - Generate streaming response
    - GET /info - Get model/device info
    - GET /health - Health check

    Request format:
    {
        "messages": [{"role": "user", "content": "..."}],
        "temperature": 0.7,
        "max_tokens": 1000
    }

    Response format:
    {
        "content": "...",
        "model": "llama-3.2-1b",
        "usage": {"prompt_tokens": 10, "completion_tokens": 50}
    }
    """

    provider_type = ProviderType.REMOTE
    name = "remote"

    def __init__(
        self,
        base_url: str,
        device_name: str = "phone",
        api_key: Optional[str] = None,
        timeout: float = 120.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.device_name = device_name
        self.api_key = api_key
        self.timeout = timeout
        self.name = f"remote-{device_name}"

    def _get_headers(self) -> dict:
        """Get request headers."""
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def generate(
        self,
        messages: list[Message],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
    ) -> LLMResponse:
        """Generate a response from remote device."""
        url = f"{self.base_url}/generate"

        payload = {
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
        }

        if max_tokens:
            payload["max_tokens"] = max_tokens

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                url, json=payload, headers=self._get_headers()
            )
            response.raise_for_status()
            data = response.json()

        return LLMResponse(
            content=data["content"],
            model=data.get("model", "unknown"),
            provider=self.name,
            usage=data.get("usage", {}),
        )

    async def generate_stream(
        self,
        messages: list[Message],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
    ) -> AsyncIterator[str]:
        """Generate a streaming response from remote device."""
        url = f"{self.base_url}/generate/stream"

        payload = {
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
        }

        if max_tokens:
            payload["max_tokens"] = max_tokens

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            async with client.stream(
                "POST", url, json=payload, headers=self._get_headers()
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line:
                        # Support both raw text and JSON chunks
                        if line.startswith("{"):
                            import json
                            data = json.loads(line)
                            if "content" in data:
                                yield data["content"]
                        else:
                            yield line

    async def is_available(self) -> bool:
        """Check if remote device is available."""
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(
                    f"{self.base_url}/health",
                    headers=self._get_headers(),
                )
                return response.status_code == 200
        except Exception:
            return False

    def get_info(self) -> dict:
        """Get provider information."""
        return {
            "name": self.name,
            "type": self.provider_type.value,
            "base_url": self.base_url,
            "device_name": self.device_name,
        }

    async def get_remote_info(self) -> Optional[dict]:
        """Get information from the remote device."""
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(
                    f"{self.base_url}/info",
                    headers=self._get_headers(),
                )
                response.raise_for_status()
                return response.json()
        except Exception as e:
            logger.error(f"Failed to get remote info: {e}")
            return None
