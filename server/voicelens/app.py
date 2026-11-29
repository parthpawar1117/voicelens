"""FastAPI app the G2 plugin talks to."""

from __future__ import annotations

import base64
import binascii
import logging
from typing import Literal

import asyncio
import json

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel

from voicelens.inbox import Inbox
from voicelens.matrix_sender import MatrixSender
from voicelens.reply import DraftNotFound, NotAllowed, ReplyService
from voicelens.mini_app import MINI_APP_HTML
from voicelens.scorer import SmartScorer
from voicelens.watch_list import FILTERS, WatchList

log = logging.getLogger(__name__)


class UiState(BaseModel):
    screen: Literal["inbox", "message", "recording", "thinking", "confirm", "sending", "sent", "error"] | None = None
    selected_id: int | None = None
    page: int = 0
    reply_format: Literal["voice", "text"] | None = None  # while a reply is previewed
    countdown: int | None = None
    reply_text: str | None = None


class PrepareReply(BaseModel):
    item_id: int
    audio_b64: str  # G2 mic audio: 16 kHz mono s16le, base64


class SuggestReply(BaseModel):
    item_id: int


class SendReply(BaseModel):
    draft_id: str
    format: Literal["voice", "text"]


class CancelReply(BaseModel):
    draft_id: str


# The G2 plugin runs in a WebView; its fetch() needs CORS headers.
# Tightened to the real origin before packaging.
DEV_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]


class SetFilter(BaseModel):
    filter: str


class SetSmartMode(BaseModel):
    enabled: bool


def create_app(
    inbox: Inbox,
    replies: ReplyService | None = None,
    matrix_sender: MatrixSender | None = None,
    watch_list: WatchList | None = None,
    scorer: SmartScorer | None = None,
) -> FastAPI:
    app = FastAPI(title="VoiceLens")
    app.state.inbox = inbox
    app.state.replies = replies
    app.state.matrix_sender = matrix_sender
    app.state.watch_list = watch_list
    app.state.scorer = scorer
    app.add_middleware(
        CORSMiddleware,
        allow_origins=DEV_ORIGINS,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/app", response_class=HTMLResponse)
    def mini_app() -> str:
        return MINI_APP_HTML

    @app.get("/inbox")
    def list_inbox() -> dict:
        sc: SmartScorer | None = app.state.scorer
        smart_order = sc.sorted_chat_ids() if sc else None
        items = [x.to_dict() for x in app.state.inbox.display_items(smart_order=smart_order)]
        return {"count": len(items), "items": items, "smart": bool(smart_order is not None)}

    @app.get("/inbox/stream")
    async def inbox_stream() -> StreamingResponse:
        """SSE stream — pushes inbox state whenever it changes. Immune to client timer throttling."""
        async def generate():
            last_sig = None
            while True:
                sc: SmartScorer | None = app.state.scorer
                smart_order = sc.sorted_chat_ids() if sc else None
                items = [x.to_dict() for x in app.state.inbox.display_items(smart_order=smart_order)]
                sig = (len(items), items[0]["id"] if items else None)
                if sig != last_sig:
                    payload = json.dumps({"count": len(items), "items": items, "smart": bool(smart_order is not None)})
                    yield f"data: {payload}\n\n"
                    last_sig = sig
                await asyncio.sleep(1)
        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/smart-mode")
    def get_smart_mode() -> dict:
        sc: SmartScorer | None = app.state.scorer
        return {"enabled": sc.enabled if sc else False}

    @app.post("/smart-mode")
    async def set_smart_mode(body: SetSmartMode) -> dict:
        sc: SmartScorer | None = app.state.scorer
        if sc is None:
            raise HTTPException(status_code=503, detail="Scorer not available")
        if body.enabled:
            await sc.enable(app.state.inbox)
        else:
            sc.disable()
        return {"enabled": sc.enabled}

    @app.post("/smart-mode/rescore")
    async def rescore() -> dict:
        sc: SmartScorer | None = app.state.scorer
        if sc is None:
            raise HTTPException(status_code=503, detail="Scorer not available")
        if not sc.enabled:
            raise HTTPException(status_code=400, detail="Smart mode is not enabled")
        await sc.rescore(app.state.inbox)
        return {"rescored": True}

    # What the glasses are showing, reported by the G2 app after each redraw.
    # Lets the dev dashboard follow the glasses and jump to a message safely.
    app.state.ui = UiState()

    @app.get("/ui-state")
    def get_ui_state() -> UiState:
        return app.state.ui

    @app.post("/ui-state")
    def set_ui_state(state: UiState) -> UiState:
        app.state.ui = state
        return state

    @app.get("/inbox/{item_id}")
    async def get_item(item_id: int, bg: BackgroundTasks) -> dict:
        item = app.state.inbox.get(item_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Message not in the inbox")
        sender: MatrixSender | None = app.state.matrix_sender
        if sender and item.matrix_room_id and item.matrix_event_id:
            async def _receipt() -> None:
                try:
                    await sender.mark_read(item.matrix_room_id, item.matrix_event_id)
                except Exception as exc:
                    log.debug("read receipt failed: %s", exc)
            bg.add_task(_receipt)
        return item.to_dict()

    @app.get("/chats")
    def list_chats() -> dict:
        wl: WatchList | None = app.state.watch_list
        if wl is None:
            return {"chats": []}
        return {"chats": [c.to_dict() for c in wl.all_chats()]}

    @app.post("/chats/{chat_id}/filter")
    def set_chat_filter(chat_id: int, body: SetFilter) -> dict:
        wl: WatchList | None = app.state.watch_list
        if wl is None:
            raise HTTPException(status_code=503, detail="WatchList not available")
        if body.filter not in FILTERS:
            raise HTTPException(status_code=422, detail=f"filter must be one of {FILTERS}")
        cfg = wl.set_filter(chat_id, body.filter)  # type: ignore[arg-type]
        if cfg is None:
            raise HTTPException(status_code=404, detail="Chat not found")
        return cfg.to_dict()

    def reply_service() -> ReplyService:
        if app.state.replies is None:
            raise HTTPException(status_code=503, detail="Replies need the Telegram server (server/run.py)")
        return app.state.replies

    @app.post("/reply/suggest")
    async def suggest_reply_endpoint(body: SuggestReply) -> dict:
        svc = reply_service()
        try:
            draft = await svc.suggest(item_id=body.item_id)
        except DraftNotFound as err:
            raise HTTPException(status_code=404, detail=str(err))
        except NotAllowed as err:
            raise HTTPException(status_code=403, detail=str(err))
        except ValueError as err:
            raise HTTPException(status_code=422, detail=str(err))
        return {"draft_id": draft.id, "text": draft.text, "chat_name": draft.chat_name}

    @app.post("/reply/prepare")
    async def prepare_reply(body: PrepareReply) -> dict:
        svc = reply_service()
        try:
            pcm = base64.b64decode(body.audio_b64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(status_code=400, detail="Audio is not valid base64")
        try:
            draft = await svc.prepare(item_id=body.item_id, pcm=pcm)
        except DraftNotFound as err:
            raise HTTPException(status_code=404, detail=str(err))
        except NotAllowed as err:
            raise HTTPException(status_code=403, detail=str(err))
        except ValueError as err:
            raise HTTPException(status_code=422, detail=str(err))
        return {"draft_id": draft.id, "format": draft.format, "text": draft.text, "chat_name": draft.chat_name}

    @app.post("/reply/send")
    async def send_reply(body: SendReply) -> dict:
        try:
            draft = await reply_service().send(body.draft_id, fmt=body.format)
        except DraftNotFound as err:
            raise HTTPException(status_code=404, detail=str(err))
        app.state.inbox.remove(draft.item_id)
        return {"sent": True, "format": draft.format, "chat_name": draft.chat_name}

    @app.post("/reply/cancel")
    def cancel_reply(body: CancelReply) -> dict:
        reply_service().cancel(body.draft_id)
        return {"cancelled": True}

    return app


app = create_app(Inbox())
