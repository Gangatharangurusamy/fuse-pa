from collections.abc import Iterator

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from agent.nodes import llm_node, load_context_node, log_node
from agent.state import AgentState
from agent.tools.memory_tools import save_note, search_memory
from agent.tools.task_tools import (
    create_task,
    delete_task,
    list_pending_tasks,
    mark_task_done,
    update_task,
)
from config import settings

all_tools = [
    create_task,
    list_pending_tasks,
    mark_task_done,
    update_task,
    delete_task,
    save_note,
    search_memory,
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
        return "tools"
    return "log"


builder.add_conditional_edges("llm", route_after_llm)
builder.add_edge("tools", "llm")

_checkpointer_cm: Iterator[PostgresSaver] | None = None
checkpointer: PostgresSaver | None = None
graph = None


def get_graph():
    global _checkpointer_cm, checkpointer, graph
    if graph is not None:
        return graph

    if not settings.DATABASE_SYNC_URL:
        raise RuntimeError("DATABASE_SYNC_URL is not configured")

    # `from_conn_string` returns an iterator/context-manager in this package version.
    _checkpointer_cm = PostgresSaver.from_conn_string(settings.DATABASE_SYNC_URL)
    checkpointer = _checkpointer_cm.__enter__()
    checkpointer.setup()
    graph = builder.compile(checkpointer=checkpointer)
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
