from contextvars import ContextVar

from langchain_core.tools import tool

from database.connection import get_async_session
from database.models import Note
from memory.manager import search_past_context
from memory.vector import upsert_memory

current_user_id: ContextVar[int] = ContextVar("memory_current_user_id")
current_session: ContextVar = ContextVar("memory_current_session")


@tool
async def save_note(content: str, important: bool = False, tags: str = "") -> str:
    """Save a note or client information for the current user."""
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
async def search_memory(query: str) -> str:
    """Search past notes and memories semantically."""
    user_id = current_user_id.get()
    result = await search_past_context(user_id, query)
    return result or "No relevant memories found."
