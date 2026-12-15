from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from config import settings
from database.connection import get_async_session
from database.models import DailyLog, Task, User
from gateway.telegram import send_message
from proactivity.decision_engine import UrgencyLevel, classify_urgency
from utils.proactivity_redis import is_already_alerted, mark_alerted

IST = ZoneInfo("Asia/Kolkata")


async def get_owner() -> User | None:
    async with get_async_session() as session:
        result = await session.execute(select(User).where(User.telegram_id == settings.MY_TELEGRAM_USER_ID))
        return result.scalar_one_or_none()


def today_ist() -> date:
    return datetime.now(IST).date()


async def load_pending_tasks(session, user_id: int) -> list[Task]:
    result = await session.execute(
        select(Task)
        .where(Task.user_id == user_id, Task.done.is_(False))
        .order_by(Task.due_date.asc().nulls_last(), Task.important.desc(), Task.title.asc())
    )
    return result.scalars().all()


def format_pending_tasks(tasks: list[Task], today: date) -> str:
    groups = (
        ("Overdue", [t for t in tasks if t.due_date and t.due_date < today], True),
        ("Due today", [t for t in tasks if t.due_date == today], False),
        ("Upcoming", [t for t in tasks if t.due_date and t.due_date > today], True),
        ("No due date", [t for t in tasks if t.due_date is None], False),
    )

    sections = []
    for title, group, show_due in groups:
        if not group:
            continue
        lines = [f"{title}:"]
        for task in group:
            marker = "⭐ " if task.important else ""
            due = f" (due {task.due_date.isoformat()})" if show_due and task.due_date else ""
            lines.append(f"• {marker}{task.title}{due}")
        sections.append("\n".join(lines))
    return "\n\n".join(sections)


async def send_morning_briefing() -> None:
    async with get_async_session() as session:
        user_result = await session.execute(select(User).where(User.telegram_id == settings.MY_TELEGRAM_USER_ID))
        user = user_result.scalar_one_or_none()
        if user is None:
            return

        tasks = await load_pending_tasks(session, user.id)

    today = today_ist()
    message = f"Good morning! Today is {datetime.now(IST).strftime('%A, %d %B %Y')}.\n\n"
    if not tasks:
        message += "No pending tasks. Have a productive day!"
    else:
        message += f"You have {len(tasks)} pending task(s):\n\n{format_pending_tasks(tasks, today)}"

    await send_message(settings.TELEGRAM_BOT_TOKEN, settings.MY_TELEGRAM_USER_ID, message)

    async with get_async_session() as session:
        session.add(DailyLog(user_id=user.id, role="assistant", content=message, log_date=today))
        await session.commit()


async def send_evening_checkin() -> None:
    async with get_async_session() as session:
        user_result = await session.execute(select(User).where(User.telegram_id == settings.MY_TELEGRAM_USER_ID))
        user = user_result.scalar_one_or_none()
        if user is None:
            return

        tasks = await load_pending_tasks(session, user.id)

    today = today_ist()
    if not tasks:
        message = "Evening check-in! No pending tasks. How did your day go?"
    else:
        message = (
            f"Evening check-in! You have {len(tasks)} pending task(s):\n\n"
            f"{format_pending_tasks(tasks, today)}\n\n"
            "Reply with the task name if you completed it."
        )

    await send_message(settings.TELEGRAM_BOT_TOKEN, settings.MY_TELEGRAM_USER_ID, message)

    async with get_async_session() as session:
        session.add(DailyLog(user_id=user.id, role="assistant", content=message, log_date=today))
        await session.commit()


async def run_heartbeat() -> None:
    now = datetime.now(IST)
    if not (8 <= now.hour < 22):
        return

    async with get_async_session() as session:
        user_result = await session.execute(select(User).where(User.telegram_id == settings.MY_TELEGRAM_USER_ID))
        user = user_result.scalar_one_or_none()
        if user is None:
            return

        yesterday = date.today() - timedelta(days=1)
        task_result = await session.execute(
            select(Task)
            .where(Task.user_id == user.id, Task.done.is_(False), Task.important.is_(True))
            .where((Task.due_date < date.today()) | (Task.due_date == date.today()))
        )
        tasks = task_result.scalars().all()

    for task in tasks:
        already = await is_already_alerted(user.id, "task", task.id)
        if already:
            continue

        level = await classify_urgency(
            f"Important task '{task.title}' is due on {task.due_date.isoformat() if task.due_date else 'no date'}",
            {},
        )
        if level == UrgencyLevel.URGENT:
            message = f"Urgent: '{task.title}' needs your attention."
            await send_message(settings.TELEGRAM_BOT_TOKEN, settings.MY_TELEGRAM_USER_ID, message)
            await mark_alerted(user.id, "task", task.id)
