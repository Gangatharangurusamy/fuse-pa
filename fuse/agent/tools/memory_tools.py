from contextvars import ContextVar

from langchain_core.tools import tool
from sqlalchemy import select

from database.connection import get_async_session
from database.models import Note
from memory.manager import search_past_context
from memory.vector import upsert_memory

current_user_id: ContextVar[int] = ContextVar("memory_current_user_id")
current_session: ContextVar = ContextVar("memory_current_session")


@tool
async def save_note(content: str, important: bool = False, tags: str = "") -> str:
    """Save a note or client information for the current user. Use this when the user says remember, save, note, important note, or asks to record information. Infer important=true only when explicitly important or critical."""
    user_id = current_user_id.get()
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
async def list_notes(show_important_only: bool = False) -> str:
    """List saved notes for the current user. Use this when asked to list, show, or review all notes, important notes, or saved memories."""
    user_id = current_user_id.get()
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
async def search_memory(query: str) -> str:
    """Search past notes and memories semantically. Use this for recall questions, keywords, topics, or asking what was previously remembered."""
    user_id = current_user_id.get()
    result = await search_past_context(user_id, query)
    return result or "No relevant memories found."
