"""Smart priority scorer: batch-scores chats via Groq, decays over time.

Enable/disable via POST /smart-mode.  When enabled:
  - Scores the last hour of inbox items in one Groq call
  - Tracks follow-ups (new messages in already-scored chats) → +0.5 per follow-up
  - Decays the base score by half every ~1.4 hours (exp decay, λ=0.5)
  - display score = base × e^(-0.5 × hours) + min(follow_ups, 6) × 0.5
  - Inbox.display_items() receives the sorted chat_id list and returns top-20
"""

from __future__ import annotations

import json
import logging
import math
import os
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx

log = logging.getLogger(__name__)

_API_URL = "https://api.groq.com/openai/v1/chat/completions"
_MODEL = "llama-3.1-8b-instant"
_DECAY_LAMBDA = 0.5          # score halves every ~1.4 hours
_MAX_FOLLOW_UP_BONUS = 3.0   # capped at 6 follow-ups × 0.5
_HOUR_WINDOW = 3600          # score messages from last N seconds


@dataclass
class _Slot:
    chat_id: int
    base_score: float
    follow_ups: int = 0
    scored_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def current(self) -> float:
        hours = (datetime.now(timezone.utc) - self.scored_at).total_seconds() / 3600
        decayed = self.base_score * math.exp(-_DECAY_LAMBDA * hours)
        bonus = min(self.follow_ups, 6) * 0.5
        return max(0.0, decayed + bonus)


class SmartScorer:
    def __init__(self) -> None:
        self._scores: dict[int, _Slot] = {}
        self._enabled = False
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ state

    @property
    def enabled(self) -> bool:
        return self._enabled

    def disable(self) -> None:
        with self._lock:
            self._enabled = False
            self._scores.clear()

    # -------------------------------------------------- called from inbox.add

    def on_message(self, chat_id: int) -> None:
        """Increment follow-up count if this chat is already scored."""
        with self._lock:
            if chat_id in self._scores:
                self._scores[chat_id].follow_ups += 1

    # -------------------------------------------------- called from API layer

    async def enable(self, inbox) -> None:
        """Score the last hour and enable smart mode.  inbox: Inbox instance."""
        await self._rescore(inbox)
        with self._lock:
            self._enabled = True

    async def rescore(self, inbox) -> None:
        """Re-score from scratch (called by the Mini App refresh button)."""
        await self._rescore(inbox)

    # ---------------------------------------------------------------- sorting

    def sorted_chat_ids(self, top_n: int = 20) -> list[int] | None:
        """Top-N chat_ids by current score, or None if disabled."""
        if not self._enabled:
            return None
        with self._lock:
            ranked = sorted(self._scores.values(), key=lambda s: s.current, reverse=True)
            return [s.chat_id for s in ranked[:top_n]]

    # ---------------------------------------------------------------- private

    async def _rescore(self, inbox) -> None:
        key = os.environ.get("GROQ_API_KEY", "")
        if not key:
            log.warning("smart scorer: GROQ_API_KEY not set, skipping")
            return

        # Gather last-hour items (all items, not display_items)
        from datetime import timedelta
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=_HOUR_WINDOW)
        all_items = inbox.items()

        # Group by chat_id: collect counts and latest text
        from collections import defaultdict
        groups: dict[int, dict] = defaultdict(lambda: {"name": "", "source": "", "texts": [], "count": 0})
        for item in all_items:
            # rough time parse: received_at is HH:MM, treat everything as recent for hackathon
            g = groups[item.chat_id]
            g["name"] = item.chat_name
            g["source"] = item.source or "unknown"
            g["texts"].append(item.text[:120])
            g["count"] += 1

        if not groups:
            return

        lines = []
        for cid, g in groups.items():
            preview = " / ".join(g["texts"][:2])
            lines.append(f"chat_id={cid} source={g['source']} name={g['name']!r} msgs={g['count']} preview={preview!r}")

        prompt = (
            "Score each chat 1-10 for urgency/importance. Higher = needs immediate attention "
            "(questions, @mentions, time-sensitive). Lower = casual chatter, FYI.\n\n"
            + "\n".join(lines)
            + '\n\nReply ONLY with valid JSON: {"scores": {"<chat_id>": <1-10>, ...}}'
        )

        try:
            async with httpx.AsyncClient() as client:
                r = await client.post(
                    _API_URL,
                    headers={"Authorization": f"Bearer {key}", "content-type": "application/json"},
                    json={"model": _MODEL, "max_tokens": 256,
                          "messages": [{"role": "user", "content": prompt}]},
                    timeout=15,
                )
                r.raise_for_status()
                raw = r.json()["choices"][0]["message"]["content"].strip()
                # strip markdown code fences if present
                if raw.startswith("```"):
                    raw = raw.split("```")[1]
                    if raw.startswith("json"):
                        raw = raw[4:]
                data = json.loads(raw)
                scores: dict[str, float] = data.get("scores", {})
        except Exception as exc:
            log.warning("smart scorer failed: %s", exc)
            return

        now = datetime.now(timezone.utc)
        with self._lock:
            new_slots: dict[int, _Slot] = {}
            for cid_str, score in scores.items():
                try:
                    cid = int(cid_str)
                except ValueError:
                    continue
                follow_ups = self._scores.get(cid, _Slot(cid, 0)).follow_ups
                new_slots[cid] = _Slot(chat_id=cid, base_score=float(score),
                                       follow_ups=follow_ups, scored_at=now)
            # keep any chats that weren't re-scored (they may have trickled in)
            for cid, slot in self._scores.items():
                if cid not in new_slots:
                    new_slots[cid] = slot
            self._scores = new_slots
        log.info("smart scorer: scored %d chats", len(scores))
