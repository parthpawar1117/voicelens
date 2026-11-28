"""Send text and voice-note replies back through the Matrix homeserver.

The bridge (mautrix-telegram, mautrix-whatsapp, …) converts Matrix events to
the platform's native format: an m.audio event with the voice flag becomes a
Telegram / WhatsApp voice note; m.text becomes a text message. The VoiceLens
server never talks to Telegram/WhatsApp directly for replies — only Matrix.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from urllib.parse import quote

import httpx


class MatrixSender:
    """Sends m.text and m.audio events to a Matrix room via the Client-Server API."""

    def __init__(self, *, homeserver_url: str, access_token: str) -> None:
        self._url = homeserver_url.rstrip("/")
        self._token = access_token

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"}

    def _room_url(self, room_id: str, suffix: str) -> str:
        return f"{self._url}/_matrix/client/v3/rooms/{quote(room_id, safe='')}{suffix}"

    async def mark_read(self, room_id: str, event_id: str) -> None:
        async with httpx.AsyncClient() as client:
            r = await client.post(
                self._room_url(room_id, f"/receipt/m.read/{quote(event_id, safe='')}"),
                headers=self._headers(),
                json={},
                timeout=10,
            )
            r.raise_for_status()

    async def send_text(self, room_id: str, text: str) -> None:
        txn = uuid.uuid4().hex
        async with httpx.AsyncClient() as client:
            r = await client.put(
                self._room_url(room_id, f"/send/m.room.message/{txn}"),
                headers=self._headers(),
                json={"msgtype": "m.text", "body": text},
                timeout=15,
            )
            r.raise_for_status()

    async def send_voice(self, room_id: str, ogg_path: Path) -> None:
        ogg_path = Path(ogg_path)
        audio = ogg_path.read_bytes()

        async with httpx.AsyncClient() as client:
            # 1. Upload the OGG file to the homeserver media store.
            upload = await client.post(
                f"{self._url}/_matrix/media/v3/upload",
                headers={**self._headers(), "Content-Type": "audio/ogg"},
                content=audio,
                params={"filename": ogg_path.name},
                timeout=30,
            )
            upload.raise_for_status()
            mxc = upload.json()["content_uri"]

            # 2. Send an m.audio event pointing at that MXC URI.
            # org.matrix.msc3245.voice tells mautrix bridges this is a voice note,
            # not a generic audio attachment — Telegram and WhatsApp both respect it.
            txn = uuid.uuid4().hex
            event = await client.put(
                self._room_url(room_id, f"/send/m.room.message/{txn}"),
                headers=self._headers(),
                json={
                    "msgtype": "m.audio",
                    "body": ogg_path.name,
                    "url": mxc,
                    "info": {"mimetype": "audio/ogg"},
                    "org.matrix.msc3245.voice": {},
                },
                timeout=15,
            )
            event.raise_for_status()
