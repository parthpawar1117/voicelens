"""Inbox: one list of voice notes and texts from watched chats, newest first."""

from voicelens.inbox import Inbox, InboxItem


def item(i, kind="text", chat="Rahul", chat_id=100, text="hi", duration=None):
    return InboxItem(id=i, chat_id=chat_id, chat_name=chat, kind=kind, text=text,
                     duration=duration, received_at=f"21:0{i}")


def test_newest_item_comes_first():
    inbox = Inbox()
    inbox.add(item(1))
    inbox.add(item(2))
    assert [x.id for x in inbox.items()] == [2, 1]


def test_holds_both_voice_notes_and_texts():
    inbox = Inbox()
    inbox.add(item(1, kind="voice", text="Meeting at 5", duration=6))
    inbox.add(item(2, kind="text", text="Where are you?"))
    kinds = [x.kind for x in inbox.items()]
    assert kinds == ["text", "voice"]


def test_same_message_is_not_added_twice():
    inbox = Inbox()
    inbox.add(item(1))
    inbox.add(item(1))
    assert len(inbox.items()) == 1


def test_keeps_only_the_newest_items():
    inbox = Inbox(limit=3)
    for i in range(1, 6):
        inbox.add(item(i))
    assert [x.id for x in inbox.items()] == [5, 4, 3]


def test_get_returns_one_item_or_none():
    inbox = Inbox()
    inbox.add(item(7, text="full text here"))
    assert inbox.get(7).text == "full text here"
    assert inbox.get(99) is None


def test_items_serialise_for_the_glasses_app():
    data = item(3, kind="voice", text="Bring the laptop", duration=4).to_dict()
    assert data == {
        "id": 3, "chat_id": 100, "chat_name": "Rahul", "kind": "voice",
        "text": "Bring the laptop", "duration": 4, "received_at": "21:03",
        "source": None, "language": None, "matrix_room_id": None,
        "matrix_event_id": None, "summary": None,
    }


# ── display_items() tests ─────────────────────────────────────────────────────

def test_display_items_deduplicates_by_chat():
    inbox = Inbox()
    inbox.add(item(1, chat_id=10, text="older"))
    inbox.add(item(2, chat_id=10, text="newer"))
    inbox.add(item(3, chat_id=20, text="other chat"))
    result = inbox.display_items()
    # chat 20 has most-recent message (id=3), so it sorts first
    assert len(result) == 2
    assert result[0].chat_id == 20
    # chat 10's slot uses the voice-preference logic: both texts, so picks voice
    # (none here), falls back to the voice-upgraded slot which is item 2 (newer text)
    assert result[1].chat_id == 10 and result[1].text == "newer"


def test_display_items_surfaces_voice_over_text_for_same_chat():
    inbox = Inbox()
    inbox.add(item(1, chat_id=10, kind="voice", text="voice note"))
    inbox.add(item(2, chat_id=10, kind="text", text="text after"))
    result = inbox.display_items()
    assert len(result) == 1
    assert result[0].kind == "voice"


def test_display_items_caps_at_max_chats():
    from voicelens.inbox import MAX_CHATS
    inbox = Inbox()
    for i in range(MAX_CHATS + 5):
        inbox.add(item(i, chat_id=i, text="msg"))
    assert len(inbox.display_items()) == MAX_CHATS


def test_display_items_orders_by_most_recent_chat_first():
    inbox = Inbox()
    inbox.add(item(1, chat_id=10))  # older
    inbox.add(item(2, chat_id=20))  # newer
    result = inbox.display_items()
    assert [r.chat_id for r in result] == [20, 10]
