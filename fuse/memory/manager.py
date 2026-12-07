from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import DailyLog, Note, Task, User
from memory.vector import search_memories, upsert_memory


async def get_or_create_user(telegram_id: int, session: AsyncSession) -> User:
    result = await session.execute(select(User).where(User.telegram_id == telegram_id))
    user = result.scalar_one_or_none()
    if user is None:
        user = User(
            telegram_id=telegram_id,
            name=None,
            profile_json={},
            longterm_memory=None,
            registration_status="approved",
        )
        session.add(user)
        await session.flush()
    return user


async def get_user_context(user_id: int, session: AsyncSession) -> str:
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        return ""

    tasks_result = await session.execute(
        select(Task)
        .where(Task.user_id == user_id, Task.done.is_(False))
        .order_by(Task.important.desc(), Task.due_date.asc().nulls_last())
        .limit(5)
    )

    sections = []
    if user.profile_json:
        sections.append("Profile: " + str(user.profile_json))
    if user.longterm_memory:
        sections.append("Long-term memory:\n" + user.longterm_memory)

    tasks = tasks_result.scalars().all()
    if tasks:
        lines = ["Pending tasks:"]
        for task in tasks:
            due = f" (due {task.due_date.isoformat()})" if task.due_date else ""
            marker = " ⭐" if task.important else ""
            lines.append(f"- [{task.id}] {task.title}{due}{marker}")
        sections.append("\n".join(lines))

    return "\n\n".join(sections)


async def log_conversation_turn(
    user_id: int,
    role: str,
    content: str,
    session: AsyncSession,
) -> None:
    log = DailyLog(
        user_id=user_id,
        role=role,
        content=content,
        log_date=date.today(),
    )
    session.add(log)
    await session.flush()

    try:
        await upsert_memory(user_id, content, f"conversation_{role}", log.id)
    except Exception:
        pass


async def search_past_context(user_id: int, query: str) -> str:
    try:
        results = await search_memories(user_id, query, limit=5)
    except Exception:
        return ""

    if not results:
        return ""
    return "Relevant past context:\n" + "\n".join(f"- {item}" for item in results)
