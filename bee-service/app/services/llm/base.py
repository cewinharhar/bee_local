"""
LLM Provider Base

Abstract interface for LLM providers.
Supports local, cloud, and remote (phone) providers.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import AsyncIterator, Optional


class ProviderType(str, Enum):
    """Types of LLM providers."""

    LOCAL = "local"           # Local LLM (Ollama, llama.cpp, MLX)
    CLOUD = "cloud"           # Cloud API (Claude, OpenAI, etc.)
    REMOTE = "remote"         # Remote LLM (phone, another server)


@dataclass
class Message:
    """A message in a conversation."""

    role: str  # "system", "user", "assistant"
    content: str


@dataclass
class LLMResponse:
    """Response from an LLM."""

    content: str
    model: str
    provider: str
    usage: dict = field(default_factory=dict)  # tokens, etc.

    def to_dict(self) -> dict:
        return {
            "content": self.content,
            "model": self.model,
            "provider": self.provider,
            "usage": self.usage,
        }


class LLMProvider(ABC):
    """Abstract base class for LLM providers."""

    provider_type: ProviderType
    name: str

    @abstractmethod
    async def generate(
        self,
        messages: list[Message],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
    ) -> LLMResponse:
        """
        Generate a response from the LLM.

        Args:
            messages: Conversation history
            temperature: Sampling temperature (0-1)
            max_tokens: Maximum tokens to generate

        Returns:
            LLMResponse with generated content
        """
        pass

    @abstractmethod
    async def generate_stream(
        self,
        messages: list[Message],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
    ) -> AsyncIterator[str]:
        """
        Generate a streaming response from the LLM.

        Args:
            messages: Conversation history
            temperature: Sampling temperature (0-1)
            max_tokens: Maximum tokens to generate

        Yields:
            String chunks of the response
        """
        pass

    @abstractmethod
    async def is_available(self) -> bool:
        """Check if the provider is available."""
        pass

    @abstractmethod
    def get_info(self) -> dict:
        """Get provider information."""
        pass


# =============================================================================
# Prompt Templates for Bee Features
# =============================================================================

SYSTEM_PROMPTS = {
    "summarize": """You are a helpful assistant that creates concise summaries of conversations.
Focus on key points, decisions made, and action items.
Keep summaries brief but informative.""",

    "insights": """You are an analytical assistant that extracts insights from conversations.
Identify patterns, important themes, and notable moments.
Highlight anything that might be useful to remember later.""",

    "todos": """You are a task extraction assistant.
Extract actionable items, commitments, and follow-ups from conversations.
Format as a clear list of tasks with context.""",

    "search": """You are a search assistant helping find relevant information in conversation history.
Answer questions based on the provided conversation context.
Be specific and cite relevant parts of the conversation.""",
}


def create_summary_prompt(transcript: str) -> list[Message]:
    """Create messages for summarizing a transcript."""
    return [
        Message(role="system", content=SYSTEM_PROMPTS["summarize"]),
        Message(role="user", content=f"Please summarize this conversation:\n\n{transcript}"),
    ]


def create_insights_prompt(transcript: str) -> list[Message]:
    """Create messages for extracting insights from a transcript."""
    return [
        Message(role="system", content=SYSTEM_PROMPTS["insights"]),
        Message(role="user", content=f"Please extract insights from this conversation:\n\n{transcript}"),
    ]


def create_todos_prompt(transcript: str) -> list[Message]:
    """Create messages for extracting todos from a transcript."""
    return [
        Message(role="system", content=SYSTEM_PROMPTS["todos"]),
        Message(role="user", content=f"Please extract action items and todos from this conversation:\n\n{transcript}"),
    ]


def create_search_prompt(query: str, context: str) -> list[Message]:
    """Create messages for searching conversation history."""
    return [
        Message(role="system", content=SYSTEM_PROMPTS["search"]),
        Message(role="user", content=f"Context from conversations:\n\n{context}\n\nQuestion: {query}"),
    ]
