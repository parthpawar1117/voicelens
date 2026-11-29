"""Run the VoiceLens server: Telegram listener + transcription + inbox API.

    server/.venv/Scripts/python server/run.py

- Watches the chats in server/watched_chats.json (default: your Saved Messages).
- Texts go into the inbox at once; voice notes are transcribed first
  (Telegram for Premium, else local Whisper on the GPU, kept warm).
- Serves the inbox on http://127.0.0.1:8787 for the G2 app.

Sends a reply only after the glasses confirm (3 s countdown), only to picked
chats. It never deletes anything or marks voice notes as listened.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import uvicorn  # noqa: E402
from telethon import TelegramClient, events  # noqa: E402

from voicelens import local_whisper  # noqa: E402
from voicelens.app import create_app  # noqa: E402
from voicelens.config import SERVER_DIR, load_settings  # noqa: E402
from voicelens.hybrid import transcribe_hybrid  # noqa: E402
from voicelens.inbox import Inbox  # noqa: E402
from voicelens.ingest import backfill, is_watched, load_watched, should_show, to_inbox_item  # noqa: E402
from voicelens.local_whisper import LocalWhisper  # noqa: E402
from voicelens.matrix_feed import MatrixFeed  # noqa: E402
from voicelens.matrix_sender import MatrixSender  # noqa: E402
from voicelens.reply import ReplyService  # noqa: E402
from voicelens.scorer import SmartScorer  # noqa: E402
from devtools.demo_friend import bot_id_from_token  # noqa: E402
from voicelens.transcribe import transcribe_voice_note  # noqa: E402

TMP = SERVER_DIR / "tmp"
BACKFILL_PER_CHAT = 10
BACKFILL_MAX_AGE_S = 3600  # ignore messages older than 1 hour on startup


def chat_title(chat, me_id: int) -> str:
    if getattr(chat, "id", None) == me_id:
        return "Saved Messages"
    return getattr(chat, "title", None) or " ".join(
        p for p in (getattr(chat, "first_name", None), getattr(chat, "last_name", None)) if p
    ) or "Unknown"


async def main() -> None:
    settings = load_settings()
    TMP.mkdir(exist_ok=True)
    from voicelens.watch_list import WatchList
    watch_list = WatchList()
    inbox = Inbox(watch_list=watch_list)
    local = LocalWhisper()
    hybrid_state: dict = {}

    print("Warming up Whisper...")
    await local.warm_up()
    print(f"Whisper ready on {local_whisper.loaded_device}.")
    stop = asyncio.Event()
    if local_whisper.loaded_device == "cuda":
        asyncio.create_task(local.keep_alive(2.0, stop=stop))

    async with TelegramClient(str(settings.session_path), settings.api_id, settings.api_hash) as client:
        me = await client.get_me()
        extra = set()
        if settings.demo_bot_token:  # demo videos: the bot plays "the friend"
            extra.add(bot_id_from_token(settings.demo_bot_token))
            print("Demo friend bot chat is watched.")
        watched = load_watched(SERVER_DIR / "watched_chats.json", my_id=me.id, extra=extra)
        print(f"Watching {len(watched)} chat(s).")

        async def transcribe(message):
            path = TMP / f"in_{message.chat_id}_{message.id}.ogg"

            async def telegram(peer, msg_id):
                return await transcribe_voice_note(client, peer=peer, msg_id=msg_id)

            async def download(peer, msg_id):
                return await message.download_media(file=str(path))

            try:
                return await transcribe_hybrid(
                    peer=message.chat_id, msg_id=message.id, telegram=telegram,
                    local=local, download=download, state=hybrid_state,
                )
            finally:
                path.unlink(missing_ok=True)

        # Telethon can only open chats it has seen. Loading the chat list first
        # lets it find e.g. the demo bot (crashed with "Could not find the input
        # entity" before).
        await client.get_dialogs()

        # Load recent history so the inbox isn't empty after a restart.
        from datetime import datetime, timezone
        startup_cutoff = datetime.now(timezone.utc).timestamp() - BACKFILL_MAX_AGE_S
        for chat_id in watched:
            try:
                chat = await client.get_entity(chat_id)
                history = [m async for m in client.iter_messages(chat_id, limit=BACKFILL_PER_CHAT)
                           if should_show(m, me.id) and m.date.timestamp() > startup_cutoff]
                added = await backfill(history, inbox, chat_name=chat_title(chat, me.id), transcribe=transcribe)
                print(f"Loaded {added} recent message(s) from {chat_title(chat, me.id)}.")
            except Exception as err:  # one unknown chat must not stop the server
                print(f"Skipped chat {chat_id}: {type(err).__name__}. "
                      "If it's the demo bot, open it in Telegram and press Start.")

        @client.on(events.NewMessage())
        async def on_message(event):
            message = event.message
            if not is_watched(message.chat_id, watched) or not should_show(message, me.id):
                return
            chat = await event.get_chat()
            try:
                item = await to_inbox_item(message, chat_name=chat_title(chat, me.id), transcribe=transcribe)
            except Exception as err:  # keep serving on any single failure
                print(f"Could not process message {message.id}: {type(err).__name__}: {err}")
                return
            if item:
                inbox.add(item)
                print(f"+ {item.kind:5} from {item.chat_name}: {item.text[:60]}")

        class TelegramSender:
            """Sends replies from your account, only when the glasses confirm."""

            async def send_text(self, chat_id, text, reply_to):
                await client.send_message(chat_id, text, reply_to=reply_to)
                print(f"> sent text to {chat_id}: {text[:60]}")

            async def send_voice(self, chat_id, ogg_path, reply_to):
                await client.send_file(chat_id, str(ogg_path), voice_note=True, reply_to=reply_to)
                print(f"> sent voice note to {chat_id}")

        matrix_sender = (
            MatrixSender(homeserver_url=settings.matrix_url, access_token=settings.matrix_token)
            if settings.matrix_url and settings.matrix_token else None
        )
        replies = ReplyService(inbox=inbox, stt=local.transcribe_pcm, telegram=TelegramSender(),
                               watched=watched, matrix=matrix_sender, tmp_dir=TMP)

        scorer = SmartScorer()
        server = uvicorn.Server(uvicorn.Config(
            create_app(inbox, replies=replies, watch_list=watch_list, scorer=scorer), host="127.0.0.1", port=settings.port, log_level="warning",
        ))
        print(f"Inbox API on http://127.0.0.1:{settings.port}/inbox")

        tasks = [server.serve(), client.run_until_disconnected()]
        if settings.matrix_url and settings.matrix_token:
            feed = MatrixFeed(
                homeserver_url=settings.matrix_url,
                access_token=settings.matrix_token,
                inbox=inbox,
                transcribe=local,
                tmp_dir=TMP,
            )
            tasks.append(feed.run())
            print(f"Matrix feed → {settings.matrix_url}")

        try:
            await asyncio.gather(*tasks)
        finally:
            stop.set()


if __name__ == "__main__":
    asyncio.run(main())
