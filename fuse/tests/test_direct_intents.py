from gateway.telegram import is_task_list_intent


def test_natural_pending_task_queries():
    assert is_task_list_intent("List all my pending tasks")
    assert is_task_list_intent("What do I have to do tomorrow?")
    assert is_task_list_intent("Did you remember what I have to do tomorrow?")
    assert is_task_list_intent("Show everything that is incomplete")


def test_non_task_question_is_not_list_intent():
    assert not is_task_list_intent("Tell me a joke")
    assert not is_task_list_intent("What is the weather?")
