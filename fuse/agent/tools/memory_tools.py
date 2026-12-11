from langchain_core.tools import tool
from sqlalchemy import select

from database.connection import get_async_session
from database.models import Note, User
from memory.manager import search_past_context
from memory.vector import upsert_memory
from config import settings


async def resolve_memory_user_id() -> int:
    async with get_async_session() as session:
        result = await session.execute(select(User).where(User.telegram_id == settings.MY_TELEGRAM_USER_ID))
        user = result.scalar_one_or_none()
        if user is None:
            user = User(telegram_id=settings.MY_TELEGRAM_USER_ID, profile_json={}, registration_status="approved")
            session.add(user)
            await session.flush()
        await session.commit()
        return user.id


@tool
async def save_note(content: str, important: bool = False, tags: str = "") -> str:
    """Save a note or client information for the current user. Use this when the user says remember, save, note, important note, or asks to record information. Infer important=true only when explicitly important or critical."""
    user_id = await resolve_memory_user_id()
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
    user_id = await resolve_memory_user_id()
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
    user_id = await resolve_memory_user_id()
    result = await search_past_context(user_id, query)
    return result or "No relevant memories found."


@tool
async def update_note(note_id_or_keyword: str, new_content: str | None = None, make_important: bool | None = None, new_tags: str | None = None) -> str:
    """Update a note by numeric ID or keyword. Change content, importance, or tags."""
    user_id = await resolve_memory_user_id()
    async with get_async_session() as session:
        if note_id_or_keyword.isdigit():
            result = await session.execute(
                select(Note).where(Note.id == int(note_id_or_keyword), Note.user_id == user_id)
            )
            note = result.scalar_one_or_none()
        else:
            result = await session.execute(
                select(Note)
                .where(Note.user_id == user_id, Note.content.ilike(f"%{note_id_or_keyword}%"))
                .order_by(Note.created_at.desc())
                .limit(1)
            )
            note = result.scalar_one_or_none()

        if note is None:
            return "Note not found."
        if new_content:
            note.content = new_content
        if make_important is not None:
            note.important = make_important
        if new_tags is not None:
            note.tags = new_tags
        await session.commit()
        return f"Note updated: {note.content}"


@tool
async def delete_note(note_id_or_keyword: str) -> str:
    """Delete a note by numeric ID or keyword. Use when the user explicitly asks to delete or remove a note."""
    user_id = await resolve_memory_user_id()
    async with get_async_session() as session:
        if note_id_or_keyword.isdigit():
            result = await session.execute(
                select(Note).where(Note.id == int(note_id_or_keyword), Note.user_id == user_id)
            )
            note = result.scalar_one_or_none()
        else:
            result = await session.execute(
                select(Note)
                .where(Note.user_id == user_id, Note.content.ilike(f"%{note_id_or_keyword}%"))
                .order_by(Note.created_at.desc())
                .limit(1)
            )
            note = result.scalar_one_or_none()

        if note is None:
            return "Note not found."
        content = note.content
        await session.delete(note)
        await session.commit()
        return f"Note deleted: {content}"


@tool
async def delete_notes_by_keyword(keyword: str) -> str:
    """Delete all notes whose content contains a keyword. Use only after a clear request to delete matching notes."""
    user_id = await resolve_memory_user_id()
    async with get_async_session() as session:
        result = await session.execute(
            select(Note)
            .where(Note.user_id == user_id, Note.content.ilike(f"%{keyword}%"))
        )
        notes = result.scalars().all()
        if not notes:
            return f"No notes found matching '{keyword}'."
        for note in notes:
            await session.delete(note)
        await session.commit()
        return f"Deleted {len(notes)} note(s) matching '{keyword}'."
