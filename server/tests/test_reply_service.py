"""ReplyService: recording -> draft (preview) -> send after the countdown."""

import numpy as np
import pytest

from voicelens.inbox import Inbox, InboxItem
from voicelens.reply import DraftNotFound, NotAllowed, ReplyService

PCM = (np.ones(16000) * 1000).astype("<i2").tobytes()  # 1 s


def inbox_with(kind="text", chat_id=555):
    inbox = Inbox()
    inbox.add(InboxItem(id=10, chat_id=chat_id, chat_name="Mom", kind=kind, text="Where are you?",
                        duration=None, received_at="21:00"))
    return inbox


class FakeTelegram:
    def __init__(self):
        self.sent = []

    async def send_text(self, chat_id, text, reply_to):
        self.sent.append(("text", chat_id, text, reply_to))

    async def send_voice(self, chat_id, ogg_path, reply_to):
        assert ogg_path.exists()
        self.sent.append(("voice", chat_id, ogg_path.suffix, reply_to))


async def fake_stt(pcm):
    assert pcm == PCM
    return "Ten minutes, almost home."


def service(kind="text", watched=(555,), tmp_path=None):
    tg = FakeTelegram()
    svc = ReplyService(inbox=inbox_with(kind), stt=fake_stt, telegram=tg,
                       watched=set(watched), tmp_dir=tmp_path)
    return svc, tg


async def test_prepare_gives_a_preview_in_the_matching_format(tmp_path):
    svc, tg = service("text", tmp_path=tmp_path)
    draft = await svc.prepare(item_id=10, pcm=PCM)
    assert draft.text == "Ten minutes, almost home."
    assert draft.format == "text"
    assert draft.chat_name == "Mom"
    assert tg.sent == []  # nothing goes out before the countdown


async def test_voice_note_gets_a_voice_reply_by_default(tmp_path):
    svc, _ = service("voice", tmp_path=tmp_path)
    assert (await svc.prepare(item_id=10, pcm=PCM)).format == "voice"


async def test_send_text_reply_goes_to_the_same_chat_as_a_reply(tmp_path):
    svc, tg = service("text", tmp_path=tmp_path)
    draft = await svc.prepare(item_id=10, pcm=PCM)
    await svc.send(draft.id, fmt="text")
    assert tg.sent == [("text", 555, "Ten minutes, almost home.", 10)]


async def test_switching_to_voice_sends_an_ogg_voice_note(tmp_path):
    svc, tg = service("text", tmp_path=tmp_path)
    draft = await svc.prepare(item_id=10, pcm=PCM)
    await svc.send(draft.id, fmt="voice")
    assert tg.sent == [("voice", 555, ".ogg", 10)]


async def test_a_draft_can_be_sent_only_once(tmp_path):
    svc, tg = service("text", tmp_path=tmp_path)
    draft = await svc.prepare(item_id=10, pcm=PCM)
    await svc.send(draft.id, fmt="text")
    with pytest.raises(DraftNotFound):
        await svc.send(draft.id, fmt="text")
    assert len(tg.sent) == 1


async def test_cancel_throws_the_draft_away(tmp_path):
    svc, tg = service("text", tmp_path=tmp_path)
    draft = await svc.prepare(item_id=10, pcm=PCM)
    svc.cancel(draft.id)
    with pytest.raises(DraftNotFound):
        await svc.send(draft.id, fmt="text")
    assert tg.sent == []


async def test_never_sends_to_a_chat_you_did_not_pick(tmp_path):
    svc, tg = service("text", watched=(999,), tmp_path=tmp_path)
    with pytest.raises(NotAllowed):
        await svc.prepare(item_id=10, pcm=PCM)
    assert tg.sent == []


async def test_unknown_message_or_empty_speech_is_rejected(tmp_path):
    svc, _ = service("text", tmp_path=tmp_path)
    with pytest.raises(DraftNotFound):
        await svc.prepare(item_id=404, pcm=PCM)

    async def silent(_pcm):
        return ""

    svc2 = ReplyService(inbox=inbox_with(), stt=silent, telegram=FakeTelegram(), watched={555}, tmp_dir=tmp_path)
    with pytest.raises(ValueError):
        await svc2.prepare(item_id=10, pcm=PCM)


# ── Matrix routing ────────────────────────────────────────────────────────────

MATRIX_ROOM = "!room123:localhost"


class FakeMatrixSender:
    def __init__(self):
        self.sent = []

    async def send_text(self, room_id, text):
        self.sent.append(("text", room_id, text))

    async def send_voice(self, room_id, ogg_path):
        assert ogg_path.exists()
        self.sent.append(("voice", room_id, ogg_path.suffix))


def inbox_with_matrix(kind="text"):
    inbox = Inbox()
    inbox.add(InboxItem(
        id=20, chat_id=999999, chat_name="Megh", kind=kind,
        text="wassup", duration=3.0, received_at="10:00",
        source="matrix", matrix_room_id=MATRIX_ROOM,
    ))
    return inbox


def matrix_service(kind="text", tmp_path=None):
    tg = FakeTelegram()
    mx = FakeMatrixSender()
    svc = ReplyService(
        inbox=inbox_with_matrix(kind),
        stt=fake_stt,
        telegram=tg,
        watched=set(),          # empty: Matrix items don't need to be in watched
        matrix=mx,
        tmp_dir=tmp_path,
    )
    return svc, tg, mx


async def test_matrix_text_reply_goes_through_matrix_sender(tmp_path):
    svc, tg, mx = matrix_service("text", tmp_path=tmp_path)
    draft = await svc.prepare(item_id=20, pcm=PCM)
    await svc.send(draft.id, fmt="text")
    assert mx.sent == [("text", MATRIX_ROOM, "Ten minutes, almost home.")]
    assert tg.sent == []


async def test_matrix_voice_reply_uploads_ogg_through_matrix_sender(tmp_path):
    svc, tg, mx = matrix_service("voice", tmp_path=tmp_path)
    draft = await svc.prepare(item_id=20, pcm=PCM)
    await svc.send(draft.id, fmt="voice")
    assert mx.sent == [("voice", MATRIX_ROOM, ".ogg")]
    assert tg.sent == []


async def test_matrix_item_allowed_even_without_watched_chat(tmp_path):
    svc, _, _ = matrix_service("text", tmp_path=tmp_path)
    # Should not raise NotAllowed despite chat_id=999999 not in watched={}
    draft = await svc.prepare(item_id=20, pcm=PCM)
    assert draft.matrix_room_id == MATRIX_ROOM


async def test_telethon_item_still_blocked_outside_watched(tmp_path):
    svc, _ = service("text", watched=(999,), tmp_path=tmp_path)  # chat_id=555 not in watched
    with pytest.raises(NotAllowed):
        await svc.prepare(item_id=10, pcm=PCM)
