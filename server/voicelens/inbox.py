"""Shared inbox: voice notes and texts from watched chats, newest first.

Kept in memory only (no message text is written to disk). Thread-safe so the
Telegram handler and the HTTP API can use it at the same time.
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from voicelens.scorer import SmartScorer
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
    ts_ms: int = 0                      # origin_server_ts from Matrix; used for newest-first sort

    def to_dict(self) -> dict:
        return asdict(self)


MAX_MESSAGES = 100  # global cap across all platforms
MAX_CHATS = 20      # one row per chat on the G2 display


class Inbox:
    def __init__(self, limit: int = MAX_MESSAGES, watch_list: WatchList | None = None,
                 scorer: SmartScorer | None = None):
        self._limit = limit
        self._items: list[InboxItem] = []
        self._lock = threading.Lock()
        self._watch_list = watch_list
        self._scorer = scorer

    def add(self, item: InboxItem) -> None:
        with self._lock:
            if any(x.id == item.id and x.chat_id == item.chat_id for x in self._items):
                return
            self._items = [item, *self._items][: self._limit]
        if self._watch_list is not None:
            self._watch_list.register(item.chat_id, item.chat_name, item.source)
        if self._scorer is not None:
            self._scorer.on_message(item.chat_id)

    def items(self) -> list[InboxItem]:
        """All items, newest first. Used internally and for reply routing."""
        with self._lock:
            return list(self._items)

    def display_items(self, smart_order: list[int] | None = None) -> list[InboxItem]:
        """One item per chat, capped at MAX_CHATS.

        smart_order (high-priority chat_ids from scorer, already threshold-filtered):
          - Shows only those chats in rank order (low-priority chats are absent from the list)
          - New chats that arrived after scoring append at the end by recency
        No smart_order: newest-first across all chats.
        Voice notes are preferred over texts within the same chat.
        """
        with self._lock:
            # Pass 1: best item per chat (voice beats text, then recency)
            best: dict[int, InboxItem] = {}
            for item in self._items:          # newest → oldest
                prev = best.get(item.chat_id)
                if prev is None:
                    best[item.chat_id] = item
                elif prev.kind == "text" and item.kind == "voice":
                    best[item.chat_id] = item

            if smart_order is not None:
                smart_set = set(smart_order)
                ordered = [best[cid] for cid in smart_order if cid in best]
                # Chats that arrived after scoring: append sorted by recency
                unscored = sorted(
                    [item for cid, item in best.items() if cid not in smart_set],
                    key=lambda i: i.ts_ms, reverse=True,
                )
                ordered.extend(unscored)
            else:
                # Sort by the most-recent message timestamp for each chat (newest first).
                # ts_ms (epoch ms from Matrix) handles midnight crossover correctly.
                ordered = sorted(best.values(), key=lambda i: i.ts_ms, reverse=True)

            if self._watch_list is None:
                return ordered[:MAX_CHATS]
            return [i for i in ordered if self._watch_list.allows(i.chat_id, i.kind)][:MAX_CHATS]

    def get(self, item_id: int) -> InboxItem | None:
        with self._lock:
            return next((x for x in self._items if x.id == item_id), None)

    def remove(self, item_id: int) -> None:
        """Remove all items for the chat that contained item_id (replied = done)."""
        with self._lock:
            target = next((x for x in self._items if x.id == item_id), None)
            if target is None:
                return
            self._items = [x for x in self._items if x.chat_id != target.chat_id]
