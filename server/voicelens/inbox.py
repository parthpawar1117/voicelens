"""Shared inbox: voice notes and texts from watched chats, newest first.

Kept in memory only (no message text is written to disk). Thread-safe so the
Telegram handler and the HTTP API can use it at the same time.
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from voicelens.watch_list import WatchList


@dataclass(frozen=True)
class InboxItem:
    id: int
    chat_id: int
    chat_name: str
    kind: Literal["voice", "text"]
    text: str
    duration: float | None
    received_at: str
    source: str | None = None           # "telegram" / "local" / "matrix" for voice notes
    language: str | None = None         # detected language of a voice note
    matrix_room_id: str | None = None   # set for Matrix-sourced items; enables Matrix reply path
    matrix_event_id: str | None = None  # original Matrix event_id; used to send read receipts
    summary: str | None = None          # AI-generated 1-liner shown in the G2 inbox snippet

    def to_dict(self) -> dict:
        return asdict(self)


MAX_MESSAGES = 20  # global cap — only the 20 newest messages kept, across all platforms
MAX_CHATS = MAX_MESSAGES  # at most one row per chat on the G2 display


class Inbox:
    def __init__(self, limit: int = MAX_MESSAGES, watch_list: WatchList | None = None):
        self._limit = limit
        self._items: list[InboxItem] = []
        self._lock = threading.Lock()
        self._watch_list = watch_list

    def add(self, item: InboxItem) -> None:
        with self._lock:
            if any(x.id == item.id and x.chat_id == item.chat_id for x in self._items):
                return
            self._items = [item, *self._items][: self._limit]
        if self._watch_list is not None:
            self._watch_list.register(item.chat_id, item.chat_name, item.source)

    def items(self) -> list[InboxItem]:
        """All items, newest first. Used internally and for reply routing."""
        with self._lock:
            return list(self._items)

    def display_items(self) -> list[InboxItem]:
        """One item per chat, newest chat first, capped at MAX_CHATS.

        Voice notes are preferred over texts within the same chat: if a voice
        note exists in the recent history for a chat, it surfaces instead of a
        later text — VoiceLens is voice-first.
        """
        with self._lock:
            # Pass 1: best item per chat (voice beats text, then recency)
            best: dict[int, InboxItem] = {}
            for item in self._items:          # newest → oldest
                prev = best.get(item.chat_id)
                if prev is None:
                    best[item.chat_id] = item
                elif prev.kind == "text" and item.kind == "voice":
                    # upgrade text slot to voice if voice is recent enough
                    best[item.chat_id] = item

            # Pass 2: order chats by their most-recent message timestamp
            chat_order: dict[int, int] = {}  # chat_id → index of first appearance
            for idx, item in enumerate(self._items):
                if item.chat_id not in chat_order:
                    chat_order[item.chat_id] = idx

            ordered = sorted(best.values(), key=lambda i: chat_order[i.chat_id])
            if self._watch_list is None:
                return ordered[:MAX_CHATS]
            return [i for i in ordered if self._watch_list.allows(i.chat_id, i.kind)][:MAX_CHATS]

    def get(self, item_id: int) -> InboxItem | None:
        with self._lock:
            return next((x for x in self._items if x.id == item_id), None)
