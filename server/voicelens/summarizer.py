"""AI inbox summaries: condense long messages to a single G2-friendly line.

Uses the Anthropic Messages API directly over httpx — no extra package required.
Silently skipped when ANTHROPIC_API_KEY is not set or the message is already short.
"""

from __future__ import annotations

import logging
import os

import httpx

log = logging.getLogger(__name__)

_API_URL = "https://api.anthropic.com/v1/messages"
_MODEL = "claude-haiku-4-5-20251001"
_MIN_LEN = 80   # characters; shorter messages are already readable on the G2


async def summarize(text: str, kind: str) -> str | None:
    """Return a ≤10-word plain-text summary, or None if skipped."""
    key = os.environ.get("ANTHROPIC_API_KEY", "")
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
                    "x-api-key": key,
                    "anthropic-version": "2023-06-01",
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
            summary = r.json()["content"][0]["text"].strip()
            return summary if summary else None
    except Exception as exc:
        log.debug("summarizer skipped: %s", exc)
        return None
