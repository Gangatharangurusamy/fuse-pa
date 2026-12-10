from langchain_core.runnables.config import RunnableConfig
from langchain_core.tools import tool
from sqlalchemy import select

from database.connection import get_async_session
from database.models import Note, User
from memory.manager import search_past_context
from memory.vector import upsert_memory
from config import settings


async def resolve_memory_user_id(config: RunnableConfig | None) -> int:
    if not config:
        raise RuntimeError("Missing LangGraph tool config")
    thread_id = None
    if config:
        thread_id = config.get("configurable", {}).get("thread_id")

    if not thread_id:
        thread_id = str(settings.MY_TELEGRAM_USER_ID)

    async with get_async_session() as session:
        result = await session.execute(select(User).where(User.telegram_id == int(thread_id)))
        user = result.scalar_one_or_none()
        if user is None:
            user = User(telegram_id=int(thread_id), profile_json={}, registration_status="approved")
            session.add(user)
            await session.flush()
        await session.commit()
        return user.id


@tool
async def save_note(content: str, important: bool = False, tags: str = "", config: RunnableConfig | None = None) -> str:
    """Save a note or client information for the current user. Use this when the user says remember, save, note, important note, or asks to record information. Infer important=true only when explicitly important or critical."""
    user_id = await resolve_memory_user_id(config)
    async with get_async_session() as session:
        note = Note(user_id=user_id, content=content, tags=tags, important=important)
        session.add(note)
        await session.flush()
        await session.commit()
        try:
            await upsert_memory(user_id, content, "note", note.id)
        except Exception:
            pass
    return "Note saved."


@tool
async def list_notes(show_important_only: bool = False, config: RunnableConfig | None = None) -> str:
    """List saved notes for the current user. Use this when asked to list, show, or review all notes, important notes, or saved memories."""
    user_id = await resolve_memory_user_id(config)
    async with get_async_session() as session:
        query = select(Note).where(Note.user_id == user_id)
        if show_important_only:
            query = query.where(Note.important.is_(True))
        query = query.order_by(Note.created_at.desc())
        result = await session.execute(query)
        notes = result.scalars().all()

    if not notes:
        return "No saved notes."

    lines = ["Saved notes:"]
    for note in notes:
        marker = "⭐ " if note.important else ""
        tags = f" [{note.tags}]" if note.tags else ""
        lines.append(f"- [{note.id}] {marker}{note.content}{tags}")
    return "\n".join(lines)


@tool
async def search_memory(query: str, config: RunnableConfig | None = None) -> str:
    """Search past notes and memories semantically. Use this for recall questions, keywords, topics, or asking what was previously remembered."""
    user_id = await resolve_memory_user_id(config)
    result = await search_past_context(user_id, query)
    return result or "No relevant memories found."
