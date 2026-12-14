import os
from pathlib import Path

import httpx
from groq import AsyncGroq

from config import settings


async def transcribe_voice_note(file_id: str) -> str:
    async with httpx.AsyncClient(timeout=30) as client:
        file_response = await client.get(
            f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/getFile",
            params={"file_id": file_id},
        )
        file_response.raise_for_status()
        file_data = file_response.json()
        if not file_data.get("ok"):
            return ""

        file_path = file_data["result"]["file_path"]
        audio_response = await client.get(
            f"https://api.telegram.org/file/bot{settings.TELEGRAM_BOT_TOKEN}/{file_path}"
        )
        audio_response.raise_for_status()

    temp_path = Path("/tmp") / f"{file_id}.ogg"
    temp_path.write_bytes(audio_response.content)

    try:
        groq = AsyncGroq(api_key=settings.GROQ_API_KEY)
        with temp_path.open("rb") as audio_file:
            response = await groq.audio.transcriptions.create(
                model="whisper-large-v3",
                file=(temp_path.name, audio_file, "audio/ogg"),
                language="en",
            )
        return response.text.strip()
    except Exception:
        return ""
    finally:
        if temp_path.exists():
            temp_path.unlink()
