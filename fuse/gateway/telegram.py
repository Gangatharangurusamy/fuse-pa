from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from groq import AsyncGroq
from sqlalchemy import select

from .adapters import normalize_telegram_update
from database.connection import get_async_session
from database.models import Note, Task, User


TELEGRAM_API = "https://api.telegram.org"
MAX_MESSAGE_LENGTH = 4096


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
        direct_reply = await handle_direct_command(message.text, message.user_id)
        if direct_reply:
            return direct_reply

        from agent.graph import run_agent
        try:
            return await run_agent(message.user_id, message.chat_id, message.text)
        except Exception:
            return await get_llm_reply(
                message.text,
                settings.GROQ_API_KEY,
                settings.GROQ_MODEL,
            )

    if message.message_type == "voice":
        return "Voice notes coming in the next update!"

    return None


async def handle_direct_command(text: str, telegram_id: int) -> str | None:
    lower = text.lower().strip()

    async with get_async_session() as session:
        result = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = result.scalar_one_or_none()
        if user is None:
            user = User(telegram_id=telegram_id, profile_json={}, registration_status="approved")
            session.add(user)
            await session.flush()

        if lower.startswith(("list task", "show task", "what are pending", "what is pending")):
            result = await session.execute(
                select(Task)
                .where(Task.user_id == user.id, Task.done.is_(False))
                .order_by(Task.important.desc(), Task.due_date.asc().nulls_last())
            )
            tasks = result.scalars().all()
            if not tasks:
                await session.commit()
                return "No pending tasks."
            lines = ["Pending tasks:"]
            for task in tasks:
                marker = "⭐ " if task.important else ""
                due = f" — due {task.due_date.isoformat()}" if task.due_date else ""
                lines.append(f"- [{task.id}] {marker}{task.title}{due}")
            await session.commit()
            return "\n".join(lines)

        if lower.startswith(("add task", "create task", "remind me", "remember to")):
            title = text
            for prefix in ("add task:", "add task", "create task:", "create task", "remind me to", "remember to"):
                if lower.startswith(prefix):
                    title = text[len(prefix):].strip(" :,-")
                    break
            important = "important" in lower or "urgent" in lower or "critical" in lower
            due = date.today() + timedelta(days=1) if "tomorrow" in lower else None
            task = Task(user_id=user.id, title=title, due_date=due, important=important)
            session.add(task)
            await session.commit()
            due_text = f" due {due.isoformat()}" if due else ""
            marker = " as important" if important else ""
            return f"Task saved{marker}: {title}{due_text}"

        if lower.startswith(("save note", "important note", "remember this", "note:")):
            content = text
            for prefix in ("save note:", "save note", "important note:", "important note", "remember this:", "remember this", "note:"):
                if lower.startswith(prefix):
                    content = text[len(prefix):].strip(" :,-")
                    break
            important = lower.startswith("important note") or "important" in lower
            note = Note(user_id=user.id, content=content, important=important)
            session.add(note)
            await session.commit()
            marker = "important " if important else ""
            return f"Saved {marker}note: {content}"

    return None
