import logging
import traceback
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from groq import AsyncGroq

from .adapters import normalize_telegram_update


TELEGRAM_API = "https://api.telegram.org"
MAX_MESSAGE_LENGTH = 4096

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def register_webhook(bot_token: str, webhook_url: str, secret_token: str) -> bool:
    if not webhook_url:
        return False

    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.post(
            f"{TELEGRAM_API}/bot{bot_token}/setWebhook",
            json={"url": webhook_url, "secret_token": secret_token},
        )

    if response.is_success:
        data = response.json()
        return bool(data.get("ok"))
    return False


async def send_message(bot_token: str, chat_id: int, text: str) -> None:
    chunks = [text[index:index + MAX_MESSAGE_LENGTH] for index in range(0, len(text), MAX_MESSAGE_LENGTH)] or [""]

    async with httpx.AsyncClient(timeout=15) as client:
        for chunk in chunks:
            await client.post(
                f"{TELEGRAM_API}/bot{bot_token}/sendMessage",
                json={"chat_id": chat_id, "text": chunk},
            )


async def get_llm_reply(user_message: str, groq_api_key: str, groq_model: str = "qwen/qwen3.8-27b") -> str:
    today = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%A, %d %B %Y")

    try:
        client = AsyncGroq(api_key=groq_api_key)
        response = await client.chat.completions.create(
            model=groq_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are Fuse, a smart and friendly personal AI assistant. "
                        "Keep replies concise and helpful. "
                        f"Today in India: {today}."
                    ),
                },
                {"role": "user", "content": user_message},
            ],
            temperature=0.7,
            max_tokens=500,
        )
        return response.choices[0].message.content or "I’m here, but I could not create a reply."
    except Exception:
        return "I’m having trouble reaching my AI service right now. Please try again shortly."


async def handle_update(update: dict, settings) -> str | None:
    message = normalize_telegram_update(update)

    if message.user_id != settings.MY_TELEGRAM_USER_ID:
        return None

    if message.message_type == "text" and message.text:
        from agent.graph import run_agent
        try:
            return await run_agent(message.user_id, message.chat_id, message.text)
        except Exception:
            logging.error("LangGraph agent failed for Telegram user %s", message.user_id)
            logging.error(traceback.format_exc())
            return "I hit a temporary issue while processing that request. Please try again in a moment."

    if message.message_type == "voice":
        from agent.tools.voice_tools import transcribe_voice_note
        from agent.graph import run_agent

        file_id = message.raw.get("voice", {}).get("file_id")
        if not file_id:
            return "I could not read that voice note. Please try again."

        transcribed = await transcribe_voice_note(file_id)
        if not transcribed:
            return "I could not transcribe that voice note. Please try again or send text."

        try:
            return await run_agent(message.user_id, message.chat_id, f"[Voice note]: {transcribed}")
        except Exception:
            logging.error("Voice LangGraph processing failed")
            logging.error(traceback.format_exc())
            return "I transcribed the voice note, but could not process it. Please try again."

    return None
