from datetime import date, datetime, timedelta

from groq import AsyncGroq
from sqlalchemy import select

from config import settings
from database.connection import get_async_session
from database.models import DailyLog, Note, Task, User


async def run_nightly_consolidation() -> None:
    async with get_async_session() as session:
        user_result = await session.execute(select(User).where(User.telegram_id == settings.MY_TELEGRAM_USER_ID))
        user = user_result.scalar_one_or_none()
        if user is None:
            return

        cutoff = date.today() - timedelta(days=7)
        log_result = await session.execute(
            select(DailyLog)
            .where(DailyLog.user_id == user.id, DailyLog.log_date >= cutoff)
            .order_by(DailyLog.created_at.asc())
        )
        logs = log_result.scalars().all()

        if logs:
            transcript = "\n".join(f"{log.role}: {log.content}" for log in logs)
            try:
                client = AsyncGroq(api_key=settings.GROQ_API_KEY)
                response = await client.chat.completions.create(
                    model=settings.GROQ_MODEL,
                    messages=[
                        {
                            "role": "system",
                            "content": "Review this conversation log and extract key decisions, preferences, projects, and facts worth remembering. Output concise markdown.",
                        },
                        {"role": "user", "content": transcript},
                    ],
                    temperature=0.2,
                    max_tokens=500,
                )
                summary = response.choices[0].message.content or ""
                if summary:
                    previous = user.longterm_memory or ""
                    user.longterm_memory = (previous + "\n\n" + summary).strip()
            except Exception:
                pass

        old_log_cutoff = date.today() - timedelta(days=7)
        old_logs = (await session.execute(select(DailyLog).where(DailyLog.user_id == user.id, DailyLog.log_date < old_log_cutoff))).scalars().all()
        for log in old_logs:
            await session.delete(log)

        old_task_cutoff = datetime.utcnow() - timedelta(days=30)
        old_tasks = (
            await session.execute(
                select(Task).where(
                    Task.user_id == user.id,
                    Task.done.is_(True),
                    Task.important.is_(False),
                    Task.done_at.is_not(None),
                    Task.done_at < old_task_cutoff,
                )
            )
        ).scalars().all()
        for task in old_tasks:
            await session.delete(task)

        old_note_cutoff = datetime.utcnow() - timedelta(days=30)
        old_notes = (
            await session.execute(
                select(Note).where(
                    Note.user_id == user.id,
                    Note.important.is_(False),
                    Note.created_at < old_note_cutoff,
                )
            )
        ).scalars().all()
        for note in old_notes:
            await session.delete(note)

        await session.commit()
