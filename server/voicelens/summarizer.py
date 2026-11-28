"""AI inbox summaries: condense long messages to a single G2-friendly line.

Uses the Groq API (OpenAI-compatible) over httpx — no extra package required.
Silently skipped when GROQ_API_KEY is not set or the message is already short.
"""

from __future__ import annotations

import logging
import os

import httpx

log = logging.getLogger(__name__)

_API_URL = "https://api.groq.com/openai/v1/chat/completions"
_MODEL = "llama-3.1-8b-instant"
_MIN_LEN = 80   # characters; shorter messages are already readable on the G2


async def suggest_reply(text: str, kind: str) -> str | None:
    """Draft a short reply to a message, or None if Groq is unavailable."""
    key = os.environ.get("GROQ_API_KEY", "")
    if not key or not text.strip():
        return None

    prompt = (
        f"Draft a natural, brief reply (1 short sentence, max 12 words) to this "
        f"{'voice note' if kind == 'voice' else 'message'}. Plain text only, no quotes.\n\n{text}"
    )
    try:
        async with httpx.AsyncClient() as client:
            r = await client.post(
                _API_URL,
                headers={
                    "Authorization": f"Bearer {key}",
                    "content-type": "application/json",
                },
                json={
                    "model": _MODEL,
                    "max_tokens": 48,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=8,
            )
            r.raise_for_status()
            reply = r.json()["choices"][0]["message"]["content"].strip().strip('"').strip("'")
            return reply if reply else None
    except Exception as exc:
        log.debug("suggester skipped: %s", exc)
        return None


async def summarize(text: str, kind: str) -> str | None:
    """Return a ≤10-word plain-text summary, or None if skipped."""
    key = os.environ.get("GROQ_API_KEY", "")
    if not key or len(text) < _MIN_LEN:
        return None

    prompt = (
        f"Summarize this {'voice note transcript' if kind == 'voice' else 'message'} "
        f"in 10 words or fewer. Plain text only, no punctuation at the end.\n\n{text}"
    )
    try:
        async with httpx.AsyncClient() as client:
            r = await client.post(
                _API_URL,
                headers={
                    "Authorization": f"Bearer {key}",
                    "content-type": "application/json",
                },
                json={
                    "model": _MODEL,
                    "max_tokens": 32,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=8,
            )
            r.raise_for_status()
            summary = r.json()["choices"][0]["message"]["content"].strip()
            return summary if summary else None
    except Exception as exc:
        log.debug("summarizer skipped: %s", exc)
        return None
