from datetime import date

from database.models import Task
from proactivity.triggers import format_pending_tasks

TODAY = date(2026, 12, 15)


def make_task(title: str, due: date | None, important: bool = False) -> Task:
    return Task(user_id=1, title=title, due_date=due, important=important, done=False)


def test_overdue_tasks_are_included():
    tasks = [
        make_task("Old task", date(2026, 12, 10)),
        make_task("Today task", TODAY, important=True),
    ]

    text = format_pending_tasks(tasks, TODAY)

    assert "Overdue:" in text
    assert "Old task (due 2026-12-10)" in text
    assert "Due today:" in text
    assert "⭐ Today task" in text


def test_all_groups_are_present_and_ordered():
    tasks = [
        make_task("No date", None),
        make_task("Later", date(2026, 12, 20)),
        make_task("Today", TODAY),
        make_task("Late", date(2026, 12, 1)),
    ]

    text = format_pending_tasks(tasks, TODAY)

    positions = [text.index(label) for label in ("Overdue:", "Due today:", "Upcoming:", "No due date:")]
    assert positions == sorted(positions)


def test_empty_groups_are_omitted():
    text = format_pending_tasks([make_task("Only today", TODAY)], TODAY)

    assert "Due today:" in text
    assert "Overdue:" not in text
    assert "Upcoming:" not in text
    assert "No due date:" not in text
