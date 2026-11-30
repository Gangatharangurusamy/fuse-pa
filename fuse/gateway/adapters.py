from typing import Literal
from pydantic import BaseModel


class InternalMessage(BaseModel):
    user_id: int
    chat_id: int
    text: str | None = None
    message_type: Literal["text", "voice", "unknown"]
    raw: dict


def normalize_telegram_update(update: dict) -> InternalMessage:
    message = update.get("message") or update.get("edited_message")
    if not isinstance(message, dict):
        return InternalMessage(
            user_id=0,
            chat_id=0,
            text=None,
            message_type="unknown",
            raw=update,
        )

    sender = message.get("from") or {}
    chat = message.get("chat") or {}

    try:
        user_id = int(sender.get("id", 0))
        chat_id = int(chat.get("id", 0))
    except (TypeError, ValueError):
        user_id = 0
        chat_id = 0

    if "text" in message:
        message_type = "text"
        text = message.get("text")
    elif "voice" in message:
        message_type = "voice"
        text = None
    else:
        message_type = "unknown"
        text = None

    return InternalMessage(
        user_id=user_id,
        chat_id=chat_id,
        text=text,
        message_type=message_type,
        raw=message,
    )
