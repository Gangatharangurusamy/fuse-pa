import sys

sys.path.insert(0, "fuse")

from agent.graph import all_tools


def test_phase4_tools_are_registered():
    names = {tool.name for tool in all_tools}
    assert "list_todays_events" in names
    assert "list_upcoming_events" in names
    assert "create_calendar_event" in names


def test_voice_handler_is_registered_as_message_type():
    from gateway.adapters import normalize_telegram_update

    message = normalize_telegram_update({
        "message": {
            "from": {"id": 123},
            "chat": {"id": 456},
            "voice": {"file_id": "voice-file"},
        }
    })
    assert message.message_type == "voice"
    assert message.raw["voice"]["file_id"] == "voice-file"
