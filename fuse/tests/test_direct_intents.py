from agent.graph import all_tools


def test_required_tools_are_registered():
    names = {tool.name for tool in all_tools}
    assert "create_task" in names
    assert "list_pending_tasks" in names
    assert "list_completed_tasks" in names
    assert "save_note" in names
    assert "list_notes" in names
    assert "search_memory" in names
    assert "delete_all_tasks" in names


def test_memory_tools_are_registered():
    names = {tool.name for tool in all_tools}
    assert "save_note" in names
    assert "list_notes" in names
    assert "search_memory" in names


def test_task_tool_descriptions_mention_natural_intents():
    tools = {tool.name: tool for tool in all_tools}
    create_description = tools["create_task"].description.lower()
    list_description = tools["list_pending_tasks"].description.lower()
    assert "remind" in create_description
    assert "pending" in list_description
    assert "tomorrow" in list_description
