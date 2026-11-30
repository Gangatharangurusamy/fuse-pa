from gateway.adapters import normalize_telegram_update


def test_text_update():
    update = {
        "message": {
            "from": {"id": 123},
            "chat": {"id": 456},
            "text": "Hello",
        }
    }

    message = normalize_telegram_update(update)

    assert message.user_id == 123
    assert message.chat_id == 456
    assert message.text == "Hello"
    assert message.message_type == "text"


def test_voice_update():
    update = {
        "message": {
            "from": {"id": 123},
            "chat": {"id": 456},
            "voice": {"file_id": "abc"},
        }
    }

    message = normalize_telegram_update(update)

    assert message.message_type == "voice"


def test_unknown_update():
    message = normalize_telegram_update({"callback_query": {}})

    assert message.message_type == "unknown"
