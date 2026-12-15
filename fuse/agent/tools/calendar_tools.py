from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
import json

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from langchain_core.tools import tool

from config import settings

SCOPES = ["https://www.googleapis.com/auth/calendar"]
IST = ZoneInfo("Asia/Kolkata")


def get_calendar_service():
    creds = None

    if settings.GOOGLE_TOKEN_JSON:
        try:
            token_info = json.loads(settings.GOOGLE_TOKEN_JSON)
            creds = Credentials.from_authorized_user_info(token_info, SCOPES)
        except Exception:
            creds = None

    if creds is None and settings.GOOGLE_TOKEN_PATH:
        try:
            creds = Credentials.from_authorized_user_file(settings.GOOGLE_TOKEN_PATH, SCOPES)
        except Exception:
            creds = None

    if creds is None:
        raise RuntimeError("Google Calendar is not authorized. Run the one-time OAuth authorization process.")

    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        if settings.GOOGLE_TOKEN_PATH:
            with open(settings.GOOGLE_TOKEN_PATH, "w", encoding="utf-8") as token_file:
                token_file.write(creds.to_json())

    return build("calendar", "v3", credentials=creds)


@tool
def list_todays_events() -> str:
    """List all Google Calendar events for today in IST."""
    try:
        service = get_calendar_service()
    except Exception as exc:
        return str(exc)

    now = datetime.now(IST)
    start = datetime.combine(now.date(), time.min, IST).isoformat()
    end = datetime.combine(now.date(), time.max, IST).isoformat()

    events = service.events().list(
        calendarId=settings.GOOGLE_CALENDAR_ID,
        timeMin=start,
        timeMax=end,
        singleEvents=True,
        orderBy="startTime",
    ).execute()

    items = events.get("items", [])
    if not items:
        return "No Google Calendar events today."

    lines = ["Today's Google Calendar events:"]
    for event in items:
        start_data = event.get("start", {})
        start_text = start_data.get("dateTime") or start_data.get("date") or "unscheduled"
        lines.append(f"- {event.get('summary', 'Untitled')} — {start_text}")
    return "\n".join(lines)


@tool
def list_upcoming_events(days_ahead: int = 7) -> str:
    """List Google Calendar events for the next number of days."""
    try:
        service = get_calendar_service()
    except Exception as exc:
        return str(exc)

    start = datetime.now(IST)
    end = start + timedelta(days=max(days_ahead, 1))

    events = service.events().list(
        calendarId=settings.GOOGLE_CALENDAR_ID,
        timeMin=start.isoformat(),
        timeMax=end.isoformat(),
        singleEvents=True,
        orderBy="startTime",
    ).execute()

    items = events.get("items", [])
    if not items:
        return "No upcoming Google Calendar events."

    lines = [f"Upcoming Google Calendar events ({days_ahead} days):"]
    for event in items:
        start_data = event.get("start", {})
        start_text = start_data.get("dateTime") or start_data.get("date") or "unscheduled"
        lines.append(f"- {event.get('summary', 'Untitled')} — {start_text}")
    return "\n".join(lines)


@tool
def create_calendar_event(title: str, date: str, time: str, duration_minutes: int = 60, description: str = "") -> str:
    """Create a Google Calendar event in IST. Args: title, date YYYY-MM-DD, time HH:MM, duration_minutes, description."""
    try:
        service = get_calendar_service()
        start_dt = datetime.strptime(f"{date} {time}", "%Y-%m-%d %H:%M").replace(tzinfo=IST)
    except Exception as exc:
        return f"Unable to create event: {exc}"

    end_dt = start_dt + timedelta(minutes=max(duration_minutes, 1))
    event = {
        "summary": title,
        "description": description,
        "start": {"dateTime": start_dt.isoformat(), "timeZone": "Asia/Kolkata"},
        "end": {"dateTime": end_dt.isoformat(), "timeZone": "Asia/Kolkata"},
    }

    try:
        created = service.events().insert(
            calendarId=settings.GOOGLE_CALENDAR_ID,
            body=event,
        ).execute()
        return f"Event created: {title} on {date} at {time}"
    except Exception as exc:
        return f"Unable to create event: {exc}"
