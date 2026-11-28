"""Per-chat notification filter — which chats appear on the G2 and how.

Filter values mirror Android notification categories:
  all    — every message from this chat surfaces on the G2 (default)
  voice  — only transcribed voice notes
  text   — only text messages
  muted  — chat is suppressed entirely

WatchList is kept in memory and builds itself automatically as messages
arrive — no manual registration required. Thread-safe.
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Literal

Filter = Literal["all", "voice", "text", "muted"]
FILTERS: tuple[str, ...] = ("all", "voice", "text", "muted")


@dataclass
class ChatConfig:
    chat_id: int
    chat_name: str
    source: str | None
    filter: Filter = "all"

    def to_dict(self) -> dict:
        return asdict(self)


class WatchList:
    """Tracks per-chat filter settings. Auto-registers chats on first message."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._chats: dict[int, ChatConfig] = {}

    def register(self, chat_id: int, chat_name: str, source: str | None) -> None:
        """Call on every inbox add — no-op if chat already known."""
        with self._lock:
            if chat_id not in self._chats:
                self._chats[chat_id] = ChatConfig(
                    chat_id=chat_id, chat_name=chat_name, source=source
                )
            else:
                # Keep name + source fresh (bridges sometimes refine them)
                cfg = self._chats[chat_id]
                self._chats[chat_id] = ChatConfig(
                    chat_id=chat_id,
                    chat_name=chat_name or cfg.chat_name,
                    source=source or cfg.source,
                    filter=cfg.filter,
                )

    def set_filter(self, chat_id: int, f: Filter) -> ChatConfig | None:
        with self._lock:
            cfg = self._chats.get(chat_id)
            if cfg is None:
                return None
            self._chats[chat_id] = ChatConfig(
                chat_id=cfg.chat_id,
                chat_name=cfg.chat_name,
                source=cfg.source,
                filter=f,
            )
            return self._chats[chat_id]

    def get_filter(self, chat_id: int) -> Filter:
        with self._lock:
            return self._chats.get(chat_id, ChatConfig(0, "", None)).filter

    def all_chats(self) -> list[ChatConfig]:
        with self._lock:
            return sorted(self._chats.values(), key=lambda c: c.chat_name.lower())

    def allows(self, chat_id: int, kind: str) -> bool:
        """Return False if this item should be hidden from the G2 display."""
        f = self.get_filter(chat_id)
        if f == "muted":
            return False
        if f == "voice":
            return kind == "voice"
        if f == "text":
            return kind == "text"
        return True  # "all"
