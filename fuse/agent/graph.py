from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode
import logging

from agent.nodes import llm_node, load_context_node, log_node
from agent.state import AgentState
from agent.tools.calendar_tools import (
    create_calendar_event,
    delete_calendar_event,
    list_todays_events,
    list_upcoming_events,
    update_calendar_event,
)
from agent.tools.memory_tools import (
    delete_note,
    delete_notes_by_keyword,
    list_notes,
    save_note,
    search_memory,
    update_note,
)
from agent.tools.task_tools import (
    create_task,
    delete_task,
    delete_all_tasks,
    list_completed_tasks,
    list_pending_tasks,
    mark_task_done,
    update_task,
)
from config import settings

all_tools = [
    create_task,
    list_pending_tasks,
    list_completed_tasks,
    mark_task_done,
    update_task,
    delete_task,
    delete_all_tasks,
    save_note,
    list_notes,
    update_note,
    delete_note,
    delete_notes_by_keyword,
    search_memory,
    create_calendar_event,
    list_todays_events,
    list_upcoming_events,
    delete_calendar_event,
    update_calendar_event,
]

builder = StateGraph(AgentState)
builder.add_node("load_context", load_context_node)
builder.add_node("llm", llm_node)
builder.add_node("tools", ToolNode(all_tools))
builder.add_node("log", log_node)

builder.add_edge(START, "load_context")
builder.add_edge("load_context", "llm")
builder.add_edge("log", END)


def route_after_llm(state: AgentState) -> str:
    last_message = state["messages"][-1]
    if getattr(last_message, "tool_calls", None):
        logging.info("Fuse routing to tools")
        return "tools"
    logging.info("Fuse routing directly to log")
    return "log"


builder.add_conditional_edges("llm", route_after_llm)
builder.add_edge("tools", "llm")

graph = None


def get_graph():
    global graph
    if graph is not None:
        return graph

    if not settings.DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not configured")

    graph = builder.compile(checkpointer=MemorySaver())
    return graph


async def run_agent(user_id: int, chat_id: int, message: str) -> str:
    agent = get_graph()
    result = await agent.ainvoke(
        {
            "messages": [HumanMessage(content=message)],
            "user_id": user_id,
            "telegram_chat_id": chat_id,
            "user_context": "",
            "retrieved_memories": "",
        },
        config={"configurable": {"thread_id": str(user_id)}},
    )

    for item in reversed(result["messages"]):
        if isinstance(item, AIMessage) and not getattr(item, "tool_calls", None):
            content = item.content
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                return " ".join(str(part) for part in content)
    return "I encountered an issue. Please try again."
