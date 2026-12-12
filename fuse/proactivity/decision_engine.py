from enum import Enum

from groq import AsyncGroq

from config import settings


class UrgencyLevel(str, Enum):
    URGENT = "urgent"
    ROUTINE = "routine"
    IGNORE = "ignore"


async def classify_urgency(event_description: str, user_profile: dict | None = None) -> UrgencyLevel:
    system_prompt = (
        "You evaluate whether an event needs to interrupt a busy person immediately. "
        "Reply with only one word: URGENT, ROUTINE, or IGNORE. "
        "URGENT means client messages, deadlines today, or explicitly important items. "
        "ROUTINE means regular updates or non-time-sensitive information. "
        "IGNORE means marketing, spam, or low priority."
    )

    try:
        client = AsyncGroq(api_key=settings.GROQ_API_KEY)
        response = await client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": f"Event: {event_description}\nUser profile: {user_profile or {}}",
                },
            ],
            temperature=0,
            max_tokens=10,
        )
        text = (response.choices[0].message.content or "ROUTINE").strip().upper()
        if text in UrgencyLevel._value2member_map_:
            return UrgencyLevel(text)
        if text == "URGENT":
            return UrgencyLevel.URGENT
        if text == "IGNORE":
            return UrgencyLevel.IGNORE
        return UrgencyLevel.ROUTINE
    except Exception:
        return UrgencyLevel.ROUTINE
