#!/usr/bin/env python3
"""
Phone LLM Server Template

A simple FastAPI server that can run on a phone (via Termux on Android)
to serve as an LLM provider for Bee Service.

This template shows the API contract - adapt it to use your preferred
local LLM framework (llama.cpp, MLC LLM, etc.)

Usage (Termux on Android):
    pkg install python
    pip install fastapi uvicorn
    python server.py

Usage (iOS via a]Shell or similar):
    Install Python runtime app
    Run this script
"""

import asyncio
import time
from typing import Optional

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

app = FastAPI(title="Phone LLM Server")

# =============================================================================
# Configuration - Adapt for your LLM
# =============================================================================

MODEL_NAME = "llama-3.2-1b"  # Change to your model
DEVICE_NAME = "Phone"


# =============================================================================
# Models
# =============================================================================


class Message(BaseModel):
    role: str
    content: str


class GenerateRequest(BaseModel):
    messages: list[Message]
    temperature: float = 0.7
    max_tokens: Optional[int] = None


class GenerateResponse(BaseModel):
    content: str
    model: str
    usage: dict = {}


# =============================================================================
# LLM Interface - Replace with your implementation
# =============================================================================


class LocalLLM:
    """
    Placeholder LLM interface.
    Replace with actual LLM implementation:
    - llama.cpp Python bindings
    - MLC LLM
    - transformers
    - etc.
    """

    def __init__(self, model_name: str):
        self.model_name = model_name
        self.loaded = False

    def load(self):
        """Load the model into memory."""
        # TODO: Load your model here
        # Example with llama-cpp-python:
        # from llama_cpp import Llama
        # self.model = Llama(model_path="path/to/model.gguf")
        self.loaded = True
        print(f"Model {self.model_name} loaded")

    def generate(self, prompt: str, temperature: float = 0.7, max_tokens: int = 512) -> str:
        """Generate a response."""
        # TODO: Replace with actual generation
        # Example with llama-cpp-python:
        # response = self.model(prompt, temperature=temperature, max_tokens=max_tokens)
        # return response["choices"][0]["text"]

        # Placeholder response
        return f"This is a placeholder response from {self.model_name}. Replace with actual LLM output."

    def generate_stream(self, prompt: str, temperature: float = 0.7, max_tokens: int = 512):
        """Generate a streaming response."""
        # TODO: Replace with actual streaming generation
        # Example with llama-cpp-python:
        # for token in self.model(prompt, temperature=temperature, max_tokens=max_tokens, stream=True):
        #     yield token["choices"][0]["text"]

        # Placeholder streaming
        response = self.generate(prompt, temperature, max_tokens)
        words = response.split()
        for word in words:
            yield word + " "
            time.sleep(0.05)  # Simulate token generation


# Global LLM instance
llm = LocalLLM(MODEL_NAME)


# =============================================================================
# API Endpoints
# =============================================================================


@app.on_event("startup")
async def startup():
    """Load model on startup."""
    llm.load()


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "ok"}


@app.get("/info")
async def info():
    """Get server/model information."""
    return {
        "model": MODEL_NAME,
        "device": DEVICE_NAME,
        "loaded": llm.loaded,
    }


@app.post("/generate", response_model=GenerateResponse)
async def generate(request: GenerateRequest):
    """Generate a response from the LLM."""
    # Convert messages to prompt
    prompt = format_prompt(request.messages)

    # Generate response
    start_time = time.time()
    content = llm.generate(
        prompt,
        temperature=request.temperature,
        max_tokens=request.max_tokens or 512,
    )
    duration = time.time() - start_time

    return GenerateResponse(
        content=content,
        model=MODEL_NAME,
        usage={
            "duration_seconds": round(duration, 2),
        },
    )


@app.post("/generate/stream")
async def generate_stream(request: GenerateRequest):
    """Generate a streaming response from the LLM."""
    prompt = format_prompt(request.messages)

    async def stream():
        for chunk in llm.generate_stream(
            prompt,
            temperature=request.temperature,
            max_tokens=request.max_tokens or 512,
        ):
            yield chunk

    return StreamingResponse(stream(), media_type="text/plain")


# =============================================================================
# Helpers
# =============================================================================


def format_prompt(messages: list[Message]) -> str:
    """
    Format messages into a prompt string.
    Adapt this for your model's expected format.
    """
    # Llama-style format
    prompt_parts = []

    for msg in messages:
        if msg.role == "system":
            prompt_parts.append(f"<<SYS>>\n{msg.content}\n<</SYS>>\n\n")
        elif msg.role == "user":
            prompt_parts.append(f"[INST] {msg.content} [/INST]")
        elif msg.role == "assistant":
            prompt_parts.append(msg.content)

    return "".join(prompt_parts)


# =============================================================================
# Main
# =============================================================================

if __name__ == "__main__":
    import uvicorn

    print(f"Starting Phone LLM Server...")
    print(f"Model: {MODEL_NAME}")
    print(f"Access from Bee Service: http://<phone-ip>:8080")

    uvicorn.run(app, host="0.0.0.0", port=8080)
