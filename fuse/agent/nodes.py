from datetime import date
import logging

from langchain_groq import ChatGroq

from config import settings
from database.connection import get_async_session
from memory.manager import get_or_create_user, get_user_context, log_conversation_turn, search_past_context


async def load_context_node(state):
    telegram_id = state["user_id"]
    async with get_async_session() as session:
        user = await get_or_create_user(telegram_id, session)
        await session.commit()

        last_message = ""
        if state["messages"]:
            last_message = getattr(state["messages"][-1], "content", "")

        user_context = await get_user_context(user.id, session)
        retrieved = await search_past_context(user.id, str(last_message))

        return {
            "user_id": user.id,
            "user_context": user_context,
            "retrieved_memories": retrieved,
        }


async def llm_node(state):
    from agent.graph import all_tools

    system_prompt = f"""You are Fuse, a smart and friendly personal AI assistant.

User context:
{state.get('user_context', '')}

{state.get('retrieved_memories', '')}

Today: {date.today().strftime('%A, %B %d, %Y')}

Use tools deliberately:
- create_task for reminders, plans, assignments, or anything needing completion
- list_pending_tasks for pending, incomplete, due, remaining, or tomorrow's tasks
- list_completed_tasks for completed, finished, done, or previously completed tasks
- mark_task_done/update_task/delete_task for single-task modifications
- delete_all_tasks only when the user clearly asks to delete all or every pending task
- save_note for information the user asks to remember
- list_notes when asked to list, show, or review saved notes
- update_note for changing note content, tags, or importance
- delete_note for deleting one identified note
- delete_notes_by_keyword MUST be called for explicit requests to delete notes containing a keyword or name, for example "delete all notes named Praveen" or "delete notes about Rahul". Pass the exact keyword as keyword; do not answer by saying deletion is unavailable
- search_memory for semantic recall of past notes or memories
- list_todays_events for today's Google Calendar schedule
- list_upcoming_events for future Google Calendar events
- create_calendar_event for creating a meeting or calendar appointment

Infer important=true only when the user explicitly says important, urgent, or critical.
Infer due_date in YYYY-MM-DD; today means today and tomorrow means tomorrow.
Do not promise scheduled reminders, morning alerts, or due-date push notifications until the system explicitly has them in context.
If the user asks for proactive reminders, say that task scheduling is not active yet and offer to save the task.
Reply concisely and warmly after tool calls."""

    model = ChatGroq(
        groq_api_key=settings.GROQ_API_KEY,
        model=settings.GROQ_MODEL,
        temperature=0.7,
    ).bind_tools(all_tools)

    messages = [{"role": "system", "content": system_prompt}, *state["messages"]]
    response = await model.ainvoke(messages)
    tool_calls = getattr(response, "tool_calls", None)
    if tool_calls:
        logging.info("Fuse tool calls: %s", [call.get("name") for call in tool_calls])
    else:
        logging.info("Fuse tool calls: none")
    return {"messages": [response]}


async def log_node(state):
    telegram_id = state.get("telegram_chat_id")
    user_id = state["user_id"]

    human_message = None
    ai_message = None
    for message in state["messages"]:
        if message.type == "human":
            human_message = message
        elif message.type == "ai" and not getattr(message, "tool_calls", None):
            ai_message = message

    async with get_async_session() as session:
        if human_message:
            await log_conversation_turn(user_id, "user", str(human_message.content), session)
        if ai_message:
            await log_conversation_turn(user_id, "assistant", str(ai_message.content), session)
        await session.commit()
    return {}
