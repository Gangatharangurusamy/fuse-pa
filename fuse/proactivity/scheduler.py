CELERY_BEAT_SCHEDULE = {}

GITHUB_ACTION_SCHEDULES = {
    "morning_briefing": "0 2 * * *",
    "evening_checkin": "0 16 * * *",
    "heartbeat": "*/30 * * * *",
    "memory_consolidation": "0 20 * * *",
}
