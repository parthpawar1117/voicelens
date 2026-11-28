"""Matrix feed: ingest voice notes and texts from bridged Matrix rooms."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from voicelens.inbox import Inbox
from voicelens.matrix_feed import MatrixFeed, _fmt_time, _skip_sender, _stable_id

# ── Pure-function tests (no I/O) ──────────────────────────────────────────────


def test_stable_id_is_positive_int():
    result = _stable_id("$some:event.id")
    assert isinstance(result, int) and result > 0


def test_stable_id_is_deterministic():
    assert _stable_id("x") == _stable_id("x")


def test_stable_id_different_inputs_differ():
    assert _stable_id("!room1:localhost") != _stable_id("!room2:localhost")


def test_fmt_time_returns_HH_MM():
    ts = 1_700_000_000_000  # arbitrary epoch-ms
    result = _fmt_time(ts)
    assert len(result) == 5 and result[2] == ":"


def test_skip_sender_ignores_admin():
    assert _skip_sender("@admin:localhost") is True


def test_skip_sender_ignores_bridge_bot():
    assert _skip_sender("@telegrambot:localhost") is True


def test_skip_sender_ignores_conduit_bot():
    assert _skip_sender("@conduit:localhost") is True


def test_skip_sender_allows_puppet_user():
    assert _skip_sender("@telegram_123456:localhost") is False


# ── Integration tests (mocked HTTP) ──────────────────────────────────────────

HOMESERVER = "http://localhost:6167"
TOKEN = "test-token"
ROOM_ID = "!abc123:localhost"
EVENT_ID = "$ev1:localhost"
SENDER = "@telegram_99:localhost"
TS_MS = 1_700_000_100_000


def _make_feed(inbox=None, transcribe=None):
    return MatrixFeed(
        homeserver_url=HOMESERVER,
        access_token=TOKEN,
        inbox=inbox or Inbox(),
        transcribe=transcribe or AsyncMock(return_value="hello from voice"),
    )


def _sync_response(events, state_events=None, next_batch="tok1"):
    return {
        "next_batch": next_batch,
        "rooms": {
            "join": {
                ROOM_ID: {
                    "state": {"events": state_events or []},
                    "timeline": {"events": events},
                }
            }
        },
    }


def _audio_event(event_id=EVENT_ID, sender=SENDER):
    return {
        "type": "m.room.message",
        "event_id": event_id,
        "sender": sender,
        "origin_server_ts": TS_MS,
        "content": {
            "msgtype": "m.audio",
            "body": "audio.ogg",
            "url": "mxc://localhost/mediaABC",
            "info": {"duration": 4000},
        },
    }


def _text_event(event_id=EVENT_ID, sender=SENDER, body="hey there"):
    return {
        "type": "m.room.message",
        "event_id": event_id,
        "sender": sender,
        "origin_server_ts": TS_MS,
        "content": {"msgtype": "m.text", "body": body},
    }


@pytest.fixture
def feed_inbox():
    return Inbox()


@pytest.mark.asyncio
async def test_text_event_added_to_inbox(feed_inbox):
    feed = _make_feed(inbox=feed_inbox)
    response = _sync_response([_text_event()])

    with patch.object(feed, "_sync", new=AsyncMock(side_effect=[response, asyncio.CancelledError()])):
        with pytest.raises(asyncio.CancelledError):
            await feed.run()

    items = feed_inbox.items()
    assert len(items) == 1
    item = items[0]
    assert item.kind == "text"
    assert item.text == "hey there"
    assert item.source == "matrix"
    assert item.chat_id == _stable_id(ROOM_ID)


@pytest.mark.asyncio
async def test_audio_event_transcribed_and_added(feed_inbox):
    transcribe = AsyncMock(return_value="voice note text")
    feed = _make_feed(inbox=feed_inbox, transcribe=transcribe)
    response = _sync_response([_audio_event()])

    async def fake_download(client, mxc, dest):
        dest.write_bytes(b"fake-ogg-bytes")

    with patch.object(feed, "_sync", new=AsyncMock(side_effect=[response, asyncio.CancelledError()])):
        with patch.object(feed, "_download_mxc", new=AsyncMock(side_effect=fake_download)):
            with pytest.raises(asyncio.CancelledError):
                await feed.run()

    items = feed_inbox.items()
    assert len(items) == 1
    item = items[0]
    assert item.kind == "voice"
    assert item.text == "voice note text"
    assert item.duration == 4.0
    assert item.source == "matrix"


@pytest.mark.asyncio
async def test_own_message_not_added(feed_inbox):
    feed = _make_feed(inbox=feed_inbox)
    response = _sync_response([_text_event(sender="@admin:localhost")])

    with patch.object(feed, "_sync", new=AsyncMock(side_effect=[response, asyncio.CancelledError()])):
        with pytest.raises(asyncio.CancelledError):
            await feed.run()

    assert feed_inbox.items() == []


@pytest.mark.asyncio
async def test_bridge_bot_message_not_added(feed_inbox):
    feed = _make_feed(inbox=feed_inbox)
    response = _sync_response([_text_event(sender="@telegrambot:localhost")])

    with patch.object(feed, "_sync", new=AsyncMock(side_effect=[response, asyncio.CancelledError()])):
        with pytest.raises(asyncio.CancelledError):
            await feed.run()

    assert feed_inbox.items() == []


@pytest.mark.asyncio
async def test_duplicate_event_not_added_twice(feed_inbox):
    feed = _make_feed(inbox=feed_inbox)
    ev = _text_event()
    response = _sync_response([ev, ev])

    with patch.object(feed, "_sync", new=AsyncMock(side_effect=[response, asyncio.CancelledError()])):
        with pytest.raises(asyncio.CancelledError):
            await feed.run()

    assert len(feed_inbox.items()) == 1


@pytest.mark.asyncio
async def test_room_name_from_state_event(feed_inbox):
    feed = _make_feed(inbox=feed_inbox)
    state = [{"type": "m.room.name", "content": {"name": "Megh"}}]
    response = _sync_response([_text_event()], state_events=state)

    with patch.object(feed, "_sync", new=AsyncMock(side_effect=[response, asyncio.CancelledError()])):
        with pytest.raises(asyncio.CancelledError):
            await feed.run()

    assert feed_inbox.items()[0].chat_name == "Megh"


@pytest.mark.asyncio
async def test_invite_rooms_are_auto_joined(feed_inbox):
    feed = _make_feed(inbox=feed_inbox)
    invite_room = "!invited:localhost"
    response = {
        "next_batch": "tok2",
        "rooms": {
            "invite": {invite_room: {}},
            "join": {},
        },
    }

    joined = []

    async def fake_accept(client, invite_rooms):
        joined.extend(invite_rooms.keys())

    with patch.object(feed, "_sync", new=AsyncMock(side_effect=[response, asyncio.CancelledError()])):
        with patch.object(feed, "_accept_invites", new=fake_accept):
            with pytest.raises(asyncio.CancelledError):
                await feed.run()

    assert invite_room in joined


@pytest.mark.asyncio
async def test_sync_error_retries_instead_of_crashing(feed_inbox):
    feed = _make_feed(inbox=feed_inbox)
    good_response = _sync_response([_text_event()])

    import httpx

    call_count = 0

    async def flaky_sync(client):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise httpx.HTTPStatusError("server error", request=MagicMock(), response=MagicMock(status_code=500))
        if call_count == 2:
            return good_response
        raise asyncio.CancelledError()

    with patch.object(feed, "_sync", new=flaky_sync):
        with patch("asyncio.sleep", new=AsyncMock()):
            with pytest.raises(asyncio.CancelledError):
                await feed.run()

    assert len(feed_inbox.items()) == 1
