"""Matrix sync loop: ingest voice notes and texts from bridged Telegram rooms.

Runs alongside the Telethon handler as an independent asyncio task. When a
Matrix room contains a voice note (m.audio), it downloads the audio from the
homeserver, transcribes it with the local Whisper engine, and adds an InboxItem.
Text messages are added directly. Own messages and bridge-bot messages are
ignored so we don't echo our own replies.

Replies still go through Telethon (M2 will add Matrix reply support).
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from voicelens.inbox import Inbox, InboxItem
from voicelens.summarizer import summarize

log = logging.getLogger(__name__)

IST_OFFSET = 5 * 3600 + 30 * 60  # seconds east of UTC
SYNC_TIMEOUT_MS = 30_000
ADMIN_USER = "@admin:localhost"
BRIDGE_BOTS = {
    "@telegrambot:localhost": "telegram",
    "@whatsappbot:localhost": "whatsapp",
    "@discordbot:localhost": "discord",
    "@slackbot:localhost": "slack",
}


def _source_from_state(state_events: list[dict]) -> str:
    """Detect which bridge owns the room from its state membership events."""
    for ev in state_events:
        sender = ev.get("state_key", "") or ev.get("sender", "")
        if sender in BRIDGE_BOTS:
            return BRIDGE_BOTS[sender]
    return "matrix"


# mautrix bridge sender patterns: @_discord_ID:hs, @telegram_ID:hs, etc.
_SENDER_PREFIXES: list[tuple[str, str]] = [
    ("_discord_", "discord"),
    ("discord_",  "discord"),
    ("_slack_",   "slack"),
    ("slack_",    "slack"),
    ("telegram_", "telegram"),
    ("_telegram_","telegram"),
    ("whatsapp_", "whatsapp"),
    ("_whatsapp_","whatsapp"),
]

def _source_from_sender(sender: str) -> str | None:
    """Fallback: detect bridge from the sender's localpart naming convention."""
    local = sender.split(":")[0].lstrip("@")
    for prefix, source in _SENDER_PREFIXES:
        if local.startswith(prefix):
            return source
    return None


def _stable_id(s: str) -> int:
    """48-bit positive integer derived from an arbitrary string (event / room id).

    48 bits (max 281474976710655) fits inside JS Number.MAX_SAFE_INTEGER (2^53-1),
    so the G2 app can round-trip the id through JSON without precision loss.
    """
    digest = hashlib.sha256(s.encode()).digest()
    return int.from_bytes(digest[:6], "big")


def _fmt_time(ts_ms: int) -> str:
    dt = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
    local_s = ts_ms / 1000 + IST_OFFSET
    h, m = divmod(int(local_s) % 86400 // 60, 60)
    return f"{h:02d}:{m:02d}"


def _skip_sender(sender: str) -> bool:
    return sender == ADMIN_USER or sender in BRIDGE_BOTS or sender.startswith("@conduit:")


class MatrixFeed:
    """Subscribes to a local Matrix homeserver and feeds bridged messages into Inbox."""

    def __init__(
        self,
        *,
        homeserver_url: str,
        access_token: str,
        inbox: Inbox,
        transcribe,            # async callable: (audio_path: str) -> str
        tmp_dir: Path | None = None,
    ) -> None:
        self._url = homeserver_url.rstrip("/")
        self._token = access_token
        self._inbox = inbox
        self._transcribe = transcribe
        self._tmp = Path(tmp_dir) if tmp_dir else Path(tempfile.gettempdir())
        self._room_names: dict[str, str] = {}   # room_id → display name
        self._room_sources: dict[str, str] = {}  # room_id → "telegram"|"whatsapp"|"matrix"
        self._next_batch: str | None = None
        # Ignore events older than 1 hour at startup — avoids flooding the inbox
        # with the full Matrix history on first sync.
        self._startup_cutoff_ms = int(datetime.now(timezone.utc).timestamp() * 1000) - 3_600_000

    # ── HTTP helpers ──────────────────────────────────────────────────────────

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"}

    async def _sync(self, client: httpx.AsyncClient) -> dict:
        params: dict[str, Any] = {
            "timeout": SYNC_TIMEOUT_MS,
            "filter": '{"room":{"timeline":{"types":["m.room.message"],"limit":50},'
                      '"state":{"types":["m.room.name","m.room.member"]}}}',
        }
        if self._next_batch:
            params["since"] = self._next_batch
        r = await client.get(
            f"{self._url}/_matrix/client/v3/sync",
            headers=self._headers(),
            params=params,
            timeout=SYNC_TIMEOUT_MS / 1000 + 10,
        )
        r.raise_for_status()
        return r.json()

    async def _download_mxc(self, client: httpx.AsyncClient, mxc: str, dest: Path) -> None:
        # mxc://server/mediaId  →  /_matrix/client/v1/media/download/server/mediaId
        without_scheme = mxc.removeprefix("mxc://")
        server, media_id = without_scheme.split("/", 1)
        url = f"{self._url}/_matrix/client/v1/media/download/{server}/{media_id}"
        async with client.stream("GET", url, headers=self._headers(), timeout=30) as r:
            r.raise_for_status()
            dest.write_bytes(await r.aread())

    # ── Room metadata ─────────────────────────────────────────────────────────

    def _update_room_meta(self, room_id: str, state_events: list[dict]) -> None:
        for ev in state_events:
            if ev.get("type") == "m.room.name":
                name = ev.get("content", {}).get("name", "").strip()
                if name:
                    self._room_names[room_id] = name
        source = _source_from_state(state_events)
        if source != "matrix" or room_id not in self._room_sources:
            self._room_sources[room_id] = source

    def _room_name(self, room_id: str) -> str:
        return self._room_names.get(room_id, room_id)

    def _room_source(self, room_id: str) -> str:
        return self._room_sources.get(room_id, "matrix")

    async def _ensure_room_name(self, client: httpx.AsyncClient, room_id: str) -> None:
        """Fetch and cache room name: m.room.name → canonical_alias → member displayname."""
        if room_id in self._room_names:
            return
        from urllib.parse import quote
        encoded = quote(room_id, safe="")
        base = f"{self._url}/_matrix/client/v3/rooms/{encoded}/state"

        # 1. m.room.name state event
        try:
            r = await client.get(f"{base}/m.room.name", headers=self._headers(), timeout=5)
            if r.status_code == 200:
                name = r.json().get("name", "").strip()
                if name:
                    self._room_names[room_id] = name
                    return
        except Exception:
            pass

        # 2. canonical alias → strip #, drop :server
        try:
            r = await client.get(f"{base}/m.room.canonical_alias", headers=self._headers(), timeout=5)
            if r.status_code == 200:
                alias = r.json().get("alias") or ""
                name = alias.lstrip("#").split(":")[0].strip()
                if name:
                    self._room_names[room_id] = name
                    return
        except Exception:
            pass

        # 3. Room members — use the puppet user's displayname (works for DM rooms)
        try:
            r = await client.get(
                f"{self._url}/_matrix/client/v3/rooms/{encoded}/members",
                headers=self._headers(), timeout=5,
            )
            if r.status_code == 200:
                for member in r.json().get("chunk", []):
                    state_key = member.get("state_key", "")
                    if state_key == ADMIN_USER or state_key in BRIDGE_BOTS:
                        continue
                    content = member.get("content", {})
                    if content.get("membership") == "join":
                        display = content.get("displayname", "").strip()
                        if display:
                            self._room_names[room_id] = display
                            return
        except Exception:
            pass

    # ── Event processing ──────────────────────────────────────────────────────

    async def _handle_audio(
        self, client: httpx.AsyncClient, event: dict, room_id: str
    ) -> InboxItem | None:
        content = event.get("content", {})
        mxc = content.get("url", "")
        if not mxc.startswith("mxc://"):
            return None
        duration_ms = content.get("info", {}).get("duration") or 0
        path = self._tmp / f"matrix_{_stable_id(event['event_id'])}.ogg"
        try:
            await self._download_mxc(client, mxc, path)
            text = await self._transcribe(str(path))
        finally:
            path.unlink(missing_ok=True)
        if not text:
            return None
        summary = await summarize(text, "voice")
        evt_ts = event.get("origin_server_ts", 0)
        return InboxItem(
            id=_stable_id(event["event_id"]),
            chat_id=_stable_id(room_id),
            chat_name=self._room_name(room_id),
            kind="voice",
            text=text,
            duration=round(duration_ms / 1000, 1) if duration_ms else None,
            received_at=_fmt_time(evt_ts),
            source=self._room_source(room_id),
            matrix_room_id=room_id,
            matrix_event_id=event["event_id"],
            summary=summary,
            ts_ms=evt_ts,
        )

    async def _handle_text(self, event: dict, room_id: str) -> InboxItem | None:
        text = (event.get("content", {}).get("body") or "").strip()
        if not text:
            return None
        summary = await summarize(text, "text")
        evt_ts = event.get("origin_server_ts", 0)
        return InboxItem(
            id=_stable_id(event["event_id"]),
            chat_id=_stable_id(room_id),
            chat_name=self._room_name(room_id),
            kind="text",
            text=text,
            duration=None,
            received_at=_fmt_time(evt_ts),
            source=self._room_source(room_id),
            matrix_room_id=room_id,
            matrix_event_id=event["event_id"],
            summary=summary,
            ts_ms=evt_ts,
        )

    async def _process_event(
        self, client: httpx.AsyncClient, event: dict, room_id: str
    ) -> None:
        if event.get("type") != "m.room.message":
            return
        # Drop events older than 1 hour at startup to prevent inbox flooding.
        ts_ms: int = event.get("origin_server_ts", 0)
        if ts_ms > 0 and ts_ms < self._startup_cutoff_ms:
            return
        sender = event.get("sender", "")
        if _skip_sender(sender):
            return
        await self._ensure_room_name(client, room_id)
        # If room source is still unknown, try inferring it from the sender localpart
        if self._room_sources.get(room_id, "matrix") == "matrix":
            inferred = _source_from_sender(sender)
            if inferred:
                self._room_sources[room_id] = inferred
        msgtype = event.get("content", {}).get("msgtype", "")
        try:
            if msgtype in ("m.audio", "m.file"):
                item = await self._handle_audio(client, event, room_id)
            elif msgtype == "m.text":
                item = await self._handle_text(event, room_id)
            else:
                return
        except Exception as exc:
            log.warning("matrix: failed to process event %s: %s", event.get("event_id"), exc)
            return
        if item:
            self._inbox.add(item)
            log.info("matrix + %s from %s: %s", item.kind, item.chat_name, item.text[:60])

    # ── Auto-join ─────────────────────────────────────────────────────────────

    async def _accept_invites(self, client: httpx.AsyncClient, invite_rooms: dict) -> None:
        for room_id in invite_rooms:
            from urllib.parse import quote
            url = f"{self._url}/_matrix/client/v3/join/{quote(room_id, safe='')}"
            try:
                r = await client.post(url, headers=self._headers(), json={}, timeout=10)
                r.raise_for_status()
                log.info("matrix: auto-joined %s", room_id)
            except Exception as exc:
                log.warning("matrix: could not join %s: %s", room_id, exc)

    # ── Main loop ─────────────────────────────────────────────────────────────

    async def run(self) -> None:
        log.info("Matrix feed starting → %s", self._url)
        async with httpx.AsyncClient() as client:
            while True:
                try:
                    data = await self._sync(client)
                except httpx.HTTPStatusError as exc:
                    log.warning("matrix sync HTTP %s, retrying in 5 s", exc.response.status_code)
                    await asyncio.sleep(5)
                    continue
                except Exception as exc:
                    log.warning("matrix sync error (%s), retrying in 5 s", exc)
                    await asyncio.sleep(5)
                    continue

                self._next_batch = data.get("next_batch", self._next_batch)

                invite_rooms = data.get("rooms", {}).get("invite", {})
                if invite_rooms:
                    await self._accept_invites(client, invite_rooms)

                for room_id, room in data.get("rooms", {}).get("join", {}).items():
                    self._update_room_meta(room_id, room.get("state", {}).get("events", []))
                    for event in room.get("timeline", {}).get("events", []):
                        await self._process_event(client, event, room_id)
