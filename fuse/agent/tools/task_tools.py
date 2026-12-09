from contextvars import ContextVar
from datetime import datetime
import logging
import traceback

from langchain_core.tools import tool
from sqlalchemy import select

from database.connection import get_async_session
from database.models import Task
from memory.vector import upsert_memory

current_user_id: ContextVar[int] = ContextVar("task_current_user_id")


def parse_due_date(value: str | None):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


@tool
async def create_task(title: str, due_date: str | None = None, important: bool = False, description: str = "") -> str:
    """Create a task for the current user. Use this when the user asks to add, create, plan, schedule, or remind themselves to do something. Infer important=true only for explicit urgency or importance."""
    user_id = current_user_id.get()
    async with get_async_session() as session:
        task = Task(
            user_id=user_id,
            title=title,
            description=description or None,
            due_date=parse_due_date(due_date),
            important=important,
        )
        session.add(task)
        await session.flush()
        await session.commit()
        try:
            await upsert_memory(user_id, title, "task", task.id)
        except Exception:
            pass
    return f"Task created: {title}"


@tool
async def list_pending_tasks(show_important_only: bool = False) -> str:
    """List pending, incomplete, open, due, or remaining tasks for the current user. Use this for questions such as what is due, what is left to do, what needs completion, or did you remember tomorrow's tasks."""
    user_id = current_user_id.get()
    async with get_async_session() as session:
        query = select(Task).where(Task.user_id == user_id, Task.done.is_(False))
        if show_important_only:
            query = query.where(Task.important.is_(True))
        query = query.order_by(Task.important.desc(), Task.due_date.asc().nulls_last())
        result = await session.execute(query)
        tasks = result.scalars().all()

    if not tasks:
        return "No pending tasks."

    lines = []
    for task in tasks:
        marker = "⭐ " if task.important else ""
        due = f" — due {task.due_date.isoformat()}" if task.due_date else ""
        lines.append(f"- [{task.id}] {marker}{task.title}{due}")
    return "\n".join(lines)


async def find_task(session, user_id: int, task_title_or_id: str) -> Task | None:
    if task_title_or_id.isdigit():
        result = await session.execute(
            select(Task).where(Task.id == int(task_title_or_id), Task.user_id == user_id)
        )
        return result.scalar_one_or_none()

    result = await session.execute(
        select(Task)
        .where(Task.user_id == user_id, Task.title.ilike(f"%{task_title_or_id}%"))
        .order_by(Task.done.asc(), Task.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


@tool
async def mark_task_done(task_title_or_id: str) -> str:
    """Mark a task complete by numeric ID or title keyword."""
    user_id = current_user_id.get()
    async with get_async_session() as session:
        task = await find_task(session, user_id, task_title_or_id)
        if task is None:
            return "Task not found."
        task.done = True
        task.done_at = datetime.utcnow()
        await session.commit()
        title = task.title
    return f"Done! {title} marked complete."


@tool
async def update_task(task_title_or_id: str, new_title: str | None = None, new_due_date: str | None = None, make_important: bool | None = None) -> str:
    """Update a task's title, due date, or importance."""
    user_id = current_user_id.get()
    async with get_async_session() as session:
        task = await find_task(session, user_id, task_title_or_id)
        if task is None:
            return "Task not found."
        if new_title:
            task.title = new_title
        if new_due_date:
            task.due_date = parse_due_date(new_due_date)
        if make_important is not None:
            task.important = make_important
        await session.commit()
        title = task.title
    return f"Task updated: {title}"


@tool
async def delete_task(task_title_or_id: str) -> str:
    """Delete a task by numeric ID or title keyword."""
    user_id = current_user_id.get()
    async with get_async_session() as session:
        task = await find_task(session, user_id, task_title_or_id)
        if task is None:
            return "Task not found."
        title = task.title
        await session.delete(task)
        await session.commit()
    return f"Task deleted: {title}"


@tool
async def delete_all_tasks(important_only: bool = False) -> str:
    """Delete all pending tasks for the current user. Args: important_only (only delete important tasks). Use only when the user clearly asks to delete all tasks."""
    user_id = current_user_id.get()
    async with get_async_session() as session:
        query = select(Task).where(Task.user_id == user_id, Task.done.is_(False))
        if important_only:
            query = query.where(Task.important.is_(True))
        result = await session.execute(query)
        tasks = result.scalars().all()
        if not tasks:
            return "No pending tasks to delete."
        for task in tasks:
            await session.delete(task)
        await session.commit()
        return f"Deleted {len(tasks)} pending task(s)."
