"""MatrixSender: upload OGG and send text / voice-note events to a room."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from voicelens.matrix_sender import MatrixSender

HOMESERVER = "http://localhost:6167"
TOKEN = "test-token"
ROOM_ID = "!abc:localhost"


def _sender():
    return MatrixSender(homeserver_url=HOMESERVER, access_token=TOKEN)


def _mock_response(json_data=None, status=200):
    r = MagicMock()
    r.status_code = status
    r.json = MagicMock(return_value=json_data or {})
    r.raise_for_status = MagicMock()
    return r


@pytest.mark.asyncio
async def test_send_text_puts_correct_event(tmp_path):
    sender = _sender()
    put_response = _mock_response({"event_id": "$ev1"})

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.put = AsyncMock(return_value=put_response)

    with patch("voicelens.matrix_sender.httpx.AsyncClient", return_value=mock_client):
        await sender.send_text(ROOM_ID, "hello there")

    mock_client.put.assert_called_once()
    call_kwargs = mock_client.put.call_args
    assert "m.room.message" in call_kwargs.args[0]
    assert call_kwargs.kwargs["json"]["msgtype"] == "m.text"
    assert call_kwargs.kwargs["json"]["body"] == "hello there"


@pytest.mark.asyncio
async def test_send_voice_uploads_then_sends_audio_event(tmp_path):
    ogg = tmp_path / "reply.ogg"
    ogg.write_bytes(b"fake-ogg")

    sender = _sender()
    upload_response = _mock_response({"content_uri": "mxc://localhost/MEDIAID"})
    event_response = _mock_response({"event_id": "$ev2"})

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(return_value=upload_response)
    mock_client.put = AsyncMock(return_value=event_response)

    with patch("voicelens.matrix_sender.httpx.AsyncClient", return_value=mock_client):
        await sender.send_voice(ROOM_ID, ogg)

    # Upload was called with audio/ogg content-type
    mock_client.post.assert_called_once()
    upload_kwargs = mock_client.post.call_args
    assert "upload" in upload_kwargs.args[0]
    assert upload_kwargs.kwargs["headers"]["Content-Type"] == "audio/ogg"

    # Event was sent with the MXC URI and voice flag
    mock_client.put.assert_called_once()
    event_kwargs = mock_client.put.call_args
    body = event_kwargs.kwargs["json"]
    assert body["msgtype"] == "m.audio"
    assert body["url"] == "mxc://localhost/MEDIAID"
    assert "org.matrix.msc3245.voice" in body


@pytest.mark.asyncio
async def test_send_text_url_encodes_room_id():
    sender = _sender()
    put_response = _mock_response({"event_id": "$ev3"})

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.put = AsyncMock(return_value=put_response)

    with patch("voicelens.matrix_sender.httpx.AsyncClient", return_value=mock_client):
        await sender.send_text("!room:server.example", "hi")

    url = mock_client.put.call_args.args[0]
    assert "!" not in url.split("/rooms/")[1].split("/send")[0]  # room_id is encoded
    assert ":" not in url.split("/rooms/")[1].split("/send")[0]
