"""Matrix-only runner: Matrix feed + reply via MatrixSender + inbox API.

No Telethon required. All items arrive from Matrix; replies go back through
the homeserver so the bridge converts them to Telegram/WhatsApp voice notes.
Full run.py (Telethon + Matrix) is used when you also want the Telethon path.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import uvicorn
from dotenv import load_dotenv

from voicelens.app import create_app
from voicelens.config import SERVER_DIR, load_settings
from voicelens.inbox import Inbox
from voicelens.local_whisper import LocalWhisper
from voicelens.matrix_feed import MatrixFeed
from voicelens.matrix_sender import MatrixSender
from voicelens.reply import ReplyService
from voicelens.scorer import SmartScorer
from voicelens.watch_list import WatchList

TMP = SERVER_DIR / "tmp"


async def main() -> None:
    load_dotenv(SERVER_DIR / ".env")
    settings = load_settings()

    if not settings.matrix_url or not settings.matrix_token:
        print("ERROR: MATRIX_URL and MATRIX_TOKEN must be set in server/.env")
        return

    TMP.mkdir(exist_ok=True)
    watch_list = WatchList()
    scorer = SmartScorer()
    inbox = Inbox(watch_list=watch_list, scorer=scorer)
    local = LocalWhisper()

    print("Warming up Whisper (CPU)…")
    await local.warm_up()
    print("Whisper ready.")

    feed = MatrixFeed(
        homeserver_url=settings.matrix_url,
        access_token=settings.matrix_token,
        inbox=inbox,
        transcribe=local,
        tmp_dir=TMP,
    )

    matrix_sender = MatrixSender(
        homeserver_url=settings.matrix_url,
        access_token=settings.matrix_token,
    )
    replies = ReplyService(
        inbox=inbox,
        stt=local.transcribe_pcm,
        telegram=None,          # all items are Matrix-sourced; Telethon path unused
        watched=set(),          # Matrix items bypass the watched-chat guard
        matrix=matrix_sender,
        tmp_dir=TMP,
    )

    server = uvicorn.Server(uvicorn.Config(
        create_app(inbox, replies=replies, matrix_sender=matrix_sender, watch_list=watch_list, scorer=scorer),
        host="127.0.0.1", port=settings.port, log_level="warning",
    ))

    print(f"Inbox API  →  http://127.0.0.1:{settings.port}/inbox")
    print(f"Matrix feed →  {settings.matrix_url}")
    print("Send a Telegram message to yourself — it will appear here.\n")

    await asyncio.gather(server.serve(), feed.run())


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    asyncio.run(main())
