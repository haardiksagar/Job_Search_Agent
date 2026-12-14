"""Groq LLM client helper using LangChain's OpenAI-compatible interface."""

from __future__ import annotations

import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

from job_agent.config import DEFAULT_CONFIG

load_dotenv()


class MissingGroqAPIKeyError(RuntimeError):
    """Raised when GROQ_API_KEY is missing or left as the placeholder value."""


def get_groq_llm(model: str | None = None, temperature: float = 0.0) -> ChatOpenAI:
    """Return a ChatOpenAI client configured for Groq, or raise if GROQ_API_KEY is missing."""
    api_key = os.getenv("GROQ_API_KEY", "YOUR_GROQ_API_KEY").strip()
    if not api_key or api_key == "YOUR_GROQ_API_KEY":
        raise MissingGroqAPIKeyError(
            "GROQ_API_KEY is not set. Add your Groq API key to .env before running the agent."
        )

    selected_model = model or os.getenv("GROQ_MODEL", DEFAULT_CONFIG.groq_model)
    return ChatOpenAI(
        model=selected_model,
        api_key=api_key,
        base_url=DEFAULT_CONFIG.groq_base_url,
        temperature=temperature,
    )
