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


async def send_morning_briefing() -> None:
    async with get_async_session() as session:
        user_result = await session.execute(select(User).where(User.telegram_id == settings.MY_TELEGRAM_USER_ID))
        user = user_result.scalar_one_or_none()
        if user is None:
            return

        today = date.today()
        task_result = await session.execute(
            select(Task)
            .where(Task.user_id == user.id, Task.done.is_(False))
            .where((Task.due_date.is_(None)) | (Task.due_date >= today))
            .order_by(Task.important.desc(), Task.due_date.asc().nulls_last())
            .limit(10)
        )
        tasks = task_result.scalars().all()

    now = datetime.now(IST)
    message = f"Good morning! Today is {now.strftime('%A, %d %B %Y')}.\n\n"
    if not tasks:
        message += "No pending tasks. Have a productive day!"
    else:
        message += "Today's priorities:\n"
        for index, task in enumerate(tasks, start=1):
            marker = "⭐ " if task.important else ""
            due = f" — due {task.due_date.isoformat()}" if task.due_date else ""
            message += f"{index}. {marker}{task.title}{due}\n"

    await send_message(settings.TELEGRAM_BOT_TOKEN, settings.MY_TELEGRAM_USER_ID, message)

    async with get_async_session() as session:
        session.add(DailyLog(user_id=user.id, role="assistant", content=message, log_date=date.today()))
        await session.commit()


async def send_evening_checkin() -> None:
    async with get_async_session() as session:
        user_result = await session.execute(select(User).where(User.telegram_id == settings.MY_TELEGRAM_USER_ID))
        user = user_result.scalar_one_or_none()
        if user is None:
            return

        task_result = await session.execute(
            select(Task)
            .where(Task.user_id == user.id, Task.done.is_(False), Task.due_date == date.today())
            .order_by(Task.important.desc(), Task.title.asc())
        )
        tasks = task_result.scalars().all()

    if not tasks:
        message = "Evening check-in! Nothing is due today. How did your day go?"
    else:
        message = "Evening check-in! These were due today:\n"
        for task in tasks:
            message += f"• {'⭐ ' if task.important else ''}{task.title}\n"
        message += "\nReply with the task name if you completed it."

    await send_message(settings.TELEGRAM_BOT_TOKEN, settings.MY_TELEGRAM_USER_ID, message)

    async with get_async_session() as session:
        session.add(DailyLog(user_id=user.id, role="assistant", content=message, log_date=date.today()))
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
