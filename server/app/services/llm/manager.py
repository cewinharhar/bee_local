"""
LLM Manager

Manages multiple LLM providers and handles switching between them.
"""

import logging
from typing import AsyncIterator, Optional

from app.services.llm.base import (
    LLMProvider,
    LLMResponse,
    Message,
    ProviderType,
    create_insights_prompt,
    create_search_prompt,
    create_summary_prompt,
    create_todos_prompt,
)
from app.services.llm.providers.ollama import OllamaProvider
from app.services.llm.providers.openai_compat import OpenAICompatProvider
from app.services.llm.providers.remote import RemoteLLMProvider

logger = logging.getLogger(__name__)


class LLMManager:
    """
    Manages LLM providers and handles switching.

    Supports multiple registered providers and automatic
    fallback when the active provider is unavailable.
    """

    def __init__(self):
        self._providers: dict[str, LLMProvider] = {}
        self._active_provider: Optional[str] = None
        self._fallback_order: list[str] = []

    @property
    def active_provider(self) -> Optional[LLMProvider]:
        """Get the active provider."""
        if self._active_provider and self._active_provider in self._providers:
            return self._providers[self._active_provider]
        return None

    @property
    def active_provider_name(self) -> Optional[str]:
        """Get the active provider name."""
        return self._active_provider

    def register_provider(
        self,
        name: str,
        provider: LLMProvider,
        set_active: bool = False,
    ):
        """
        Register an LLM provider.

        Args:
            name: Unique name for the provider
            provider: LLMProvider instance
            set_active: Set as active provider
        """
        self._providers[name] = provider

        if name not in self._fallback_order:
            self._fallback_order.append(name)

        if set_active or self._active_provider is None:
            self._active_provider = name

        logger.info(f"Registered LLM provider: {name} ({provider.provider_type.value})")

    def unregister_provider(self, name: str):
        """Remove a registered provider."""
        if name in self._providers:
            del self._providers[name]

        if name in self._fallback_order:
            self._fallback_order.remove(name)

        if self._active_provider == name:
            self._active_provider = self._fallback_order[0] if self._fallback_order else None

    def set_active(self, name: str) -> bool:
        """
        Set the active provider.

        Args:
            name: Provider name

        Returns:
            True if provider was set active
        """
        if name not in self._providers:
            logger.error(f"Provider not found: {name}")
            return False

        self._active_provider = name
        logger.info(f"Active LLM provider set to: {name}")
        return True

    def set_fallback_order(self, order: list[str]):
        """Set the fallback order for providers."""
        self._fallback_order = [n for n in order if n in self._providers]

    def list_providers(self) -> list[dict]:
        """List all registered providers."""
        return [
            {
                "name": name,
                "active": name == self._active_provider,
                **provider.get_info(),
            }
            for name, provider in self._providers.items()
        ]

    async def check_availability(self) -> dict[str, bool]:
        """Check availability of all providers."""
        results = {}
        for name, provider in self._providers.items():
            results[name] = await provider.is_available()
        return results

    async def _get_available_provider(self) -> Optional[LLMProvider]:
        """Get an available provider, using fallback order."""
        # Try active provider first
        if self._active_provider:
            provider = self._providers.get(self._active_provider)
            if provider and await provider.is_available():
                return provider

        # Try fallback order
        for name in self._fallback_order:
            if name == self._active_provider:
                continue
            provider = self._providers.get(name)
            if provider and await provider.is_available():
                logger.info(f"Falling back to provider: {name}")
                return provider

        return None

    # =========================================================================
    # Generation Methods
    # =========================================================================

    async def generate(
        self,
        messages: list[Message],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        provider_name: Optional[str] = None,
    ) -> LLMResponse:
        """
        Generate a response.

        Args:
            messages: Conversation messages
            temperature: Sampling temperature
            max_tokens: Maximum tokens
            provider_name: Specific provider to use (overrides active)

        Returns:
            LLMResponse
        """
        if provider_name and provider_name in self._providers:
            provider = self._providers[provider_name]
        else:
            provider = await self._get_available_provider()

        if not provider:
            raise RuntimeError("No LLM provider available")

        return await provider.generate(messages, temperature, max_tokens)

    async def generate_stream(
        self,
        messages: list[Message],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        provider_name: Optional[str] = None,
    ) -> AsyncIterator[str]:
        """Generate a streaming response."""
        if provider_name and provider_name in self._providers:
            provider = self._providers[provider_name]
        else:
            provider = await self._get_available_provider()

        if not provider:
            raise RuntimeError("No LLM provider available")

        async for chunk in provider.generate_stream(messages, temperature, max_tokens):
            yield chunk

    # =========================================================================
    # High-Level Features
    # =========================================================================

    async def summarize(self, text: str, **kwargs) -> LLMResponse:
        """Summarize text content."""
        messages = create_summary_prompt(text)
        return await self.generate(messages, **kwargs)

    async def extract_insights(self, text: str, **kwargs) -> LLMResponse:
        """Extract insights from text."""
        messages = create_insights_prompt(text)
        return await self.generate(messages, **kwargs)

    async def extract_todos(self, text: str, **kwargs) -> LLMResponse:
        """Extract action items from text."""
        messages = create_todos_prompt(text)
        return await self.generate(messages, **kwargs)

    async def search(self, query: str, context: str, **kwargs) -> LLMResponse:
        """Search within context using natural language."""
        messages = create_search_prompt(query, context)
        return await self.generate(messages, **kwargs)

    # =========================================================================
    # Provider Factory Methods
    # =========================================================================

    def add_ollama(
        self,
        name: str = "ollama",
        base_url: str = "http://localhost:11434",
        model: str = "llama3.2",
        set_active: bool = False,
    ):
        """Add an Ollama provider."""
        provider = OllamaProvider(base_url=base_url, model=model)
        self.register_provider(name, provider, set_active)

    def add_openai(
        self,
        api_key: str,
        name: str = "openai",
        model: str = "gpt-4o-mini",
        set_active: bool = False,
    ):
        """Add an OpenAI provider."""
        provider = OpenAICompatProvider(
            api_key=api_key,
            model=model,
            provider_name="openai",
        )
        self.register_provider(name, provider, set_active)

    def add_anthropic(
        self,
        api_key: str,
        name: str = "anthropic",
        model: str = "claude-3-haiku-20240307",
        set_active: bool = False,
    ):
        """Add an Anthropic provider (via OpenAI-compatible API)."""
        provider = OpenAICompatProvider(
            api_key=api_key,
            base_url="https://api.anthropic.com/v1",
            model=model,
            provider_name="anthropic",
        )
        self.register_provider(name, provider, set_active)

    def add_remote(
        self,
        base_url: str,
        name: str = "phone",
        device_name: str = "phone",
        api_key: Optional[str] = None,
        set_active: bool = False,
    ):
        """Add a remote LLM provider (e.g., phone)."""
        provider = RemoteLLMProvider(
            base_url=base_url,
            device_name=device_name,
            api_key=api_key,
        )
        self.register_provider(name, provider, set_active)

    def add_local_server(
        self,
        base_url: str,
        api_key: str = "not-needed",
        name: str = "local",
        model: str = "local-model",
        set_active: bool = False,
    ):
        """Add a local server with OpenAI-compatible API (LM Studio, etc.)."""
        provider = OpenAICompatProvider(
            api_key=api_key,
            base_url=base_url,
            model=model,
            provider_name="local-server",
        )
        self.register_provider(name, provider, set_active)


# Singleton instance
llm_manager = LLMManager()
