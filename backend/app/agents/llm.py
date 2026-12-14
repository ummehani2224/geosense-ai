"""Configurable Groq LLM client with bounded retries, timeouts, and honest unavailable states.

Never fabricates AI-generated narratives when GROQ_API_KEY is missing.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
import time
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class LLMCallResult:
    status: str  # available | not_configured | rate_limited | temporarily_unavailable
    text: str | None
    model: str | None
    latency_ms: int = 0
    error: str | None = None


def call_groq_chat(
    *,
    system_prompt: str,
    user_prompt: str,
    history: list[dict[str, str]] | None = None,
    temperature: float = 0.2,
    max_tokens: int = 900,
    timeout_seconds: float = 20.0,
    max_retries: int = 1,
) -> LLMCallResult:
    """Invoke Groq OpenAI-compatible chat completions safely; return honest not_configured when key is unset."""
    settings = get_settings()
    if not settings.GROQ_API_KEY or not settings.GROQ_ENABLED:
        return LLMCallResult(
            status="not_configured",
            text=None,
            model=None,
            error="GROQ_API_KEY is not configured or GROQ_ENABLED=false.",
        )

    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    for turn in (history or [])[-6:]:
        if turn.get("role") in {"user", "assistant"} and turn.get("content"):
            messages.append({"role": turn["role"], "content": str(turn["content"])[:1500]})
    messages.append({"role": "user", "content": user_prompt})

    t0 = time.perf_counter()
    last_err: str | None = None
    for attempt in range(max_retries + 1):
        try:
            with httpx.Client(timeout=timeout_seconds) as client:
                resp = client.post(
                    f"{settings.GROQ_BASE_URL.rstrip('/')}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": settings.GROQ_MODEL,
                        "messages": messages,
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                    },
                )
            latency_ms = int((time.perf_counter() - t0) * 1000)
            if resp.status_code == 429:
                return LLMCallResult(
                    status="rate_limited",
                    text=None,
                    model=settings.GROQ_MODEL,
                    latency_ms=latency_ms,
                    error="Groq API rate limit reached.",
                )
            resp.raise_for_status()
            data: dict[str, Any] = resp.json()
            text = data["choices"][0]["message"]["content"]
            return LLMCallResult(
                status="available",
                text=text,
                model=settings.GROQ_MODEL,
                latency_ms=latency_ms,
            )
        except Exception as exc:
            last_err = str(exc)
            logger.warning("Groq LLM call attempt %d failed: %s", attempt + 1, exc)
            if attempt < max_retries:
                time.sleep(0.5)

    return LLMCallResult(
        status="temporarily_unavailable",
        text=None,
        model=settings.GROQ_MODEL,
        latency_ms=int((time.perf_counter() - t0) * 1000),
        error=last_err,
    )
