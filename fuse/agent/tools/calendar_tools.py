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
        lines.append(f"- [{event.get('id', 'unknown')}] {event.get('summary', 'Untitled')} — {start_text}")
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
        lines.append(f"- [{event.get('id', 'unknown')}] {event.get('summary', 'Untitled')} — {start_text}")
    return "\n".join(lines)


@tool
def create_calendar_event(title: str, date: str, time: str, duration_minutes: int = 60, description: str = "", attendees: list[str] | None = None) -> str:
    """Create a Google Calendar event in IST. Args: title, date YYYY-MM-DD, time HH:MM, duration_minutes, description, attendees."""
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
    if attendees:
        event["attendees"] = [{"email": email.strip()} for email in attendees if email.strip()]

    try:
        created = service.events().insert(
            calendarId=settings.GOOGLE_CALENDAR_ID,
            body=event,
        ).execute()
        event_id = created.get("id", "unknown")
        return f"Event created successfully: {title} on {date} at {time}. Event ID: {event_id}"
    except Exception as exc:
        return f"Unable to create event: {exc}"


@tool
def delete_calendar_event(event_id_or_title: str) -> str:
    """Delete a Google Calendar event by exact event ID or matching title."""
    try:
        service = get_calendar_service()
    except Exception as exc:
        return str(exc)

    event_id = event_id_or_title
    try:
        service.events().get(
            calendarId=settings.GOOGLE_CALENDAR_ID,
            eventId=event_id,
        ).execute()
    except Exception:
        events = service.events().list(
            calendarId=settings.GOOGLE_CALENDAR_ID,
            q=event_id_or_title,
            singleEvents=True,
        ).execute()
        matches = events.get("items", [])
        if not matches:
            return "Calendar event not found."
        event_id = matches[0].get("id")

    try:
        service.events().delete(
            calendarId=settings.GOOGLE_CALENDAR_ID,
            eventId=event_id,
        ).execute()
        return f"Deleted Calendar event: {event_id_or_title}"
    except Exception as exc:
        return f"Unable to delete event: {exc}"


@tool
def update_calendar_event(event_id_or_title: str, new_title: str | None = None, new_date: str | None = None, new_time: str | None = None, duration_minutes: int | None = None, description: str | None = None) -> str:
    """Update or reschedule a Google Calendar event by event ID or title."""
    try:
        service = get_calendar_service()
    except Exception as exc:
        return str(exc)

    event_id = event_id_or_title
    event = None
    try:
        event = service.events().get(
            calendarId=settings.GOOGLE_CALENDAR_ID,
            eventId=event_id,
        ).execute()
    except Exception:
        events = service.events().list(
            calendarId=settings.GOOGLE_CALENDAR_ID,
            q=event_id_or_title,
            singleEvents=True,
        ).execute()
        matches = events.get("items", [])
        if not matches:
            return "Calendar event not found."
        event_id = matches[0].get("id")

    if event is None:
        return "Calendar event not found."

    if new_title:
        event["summary"] = new_title
    if description is not None:
        event["description"] = description

    if new_date or new_time:
        old_start = event.get("start", {}).get("dateTime")
        if old_start:
            old_dt = datetime.fromisoformat(old_start)
        else:
            old_date = event.get("start", {}).get("date")
            old_dt = datetime.strptime(old_date, "%Y-%m-%d").replace(tzinfo=IST)

        date_value = new_date or old_dt.strftime("%Y-%m-%d")
        time_value = new_time or old_dt.strftime("%H:%M")
        start_dt = datetime.strptime(f"{date_value} {time_value}", "%Y-%m-%d %H:%M").replace(tzinfo=IST)

        if duration_minutes is not None:
            minutes = max(duration_minutes, 1)
        else:
            old_end_text = event.get("end", {}).get("dateTime")
            if old_end_text:
                old_end = datetime.fromisoformat(old_end_text)
                minutes = int((old_end - old_dt).total_seconds() // 60)
            else:
                minutes = 60

        end_dt = start_dt + timedelta(minutes=minutes)
        event["start"] = {"dateTime": start_dt.isoformat(), "timeZone": "Asia/Kolkata"}
        event["end"] = {"dateTime": end_dt.isoformat(), "timeZone": "Asia/Kolkata"}

    try:
        updated = service.events().update(
            calendarId=settings.GOOGLE_CALENDAR_ID,
            eventId=event_id,
            body=event,
        ).execute()
        return f"Updated Calendar event: {updated.get('summary', event_id_or_title)}"
    except Exception as exc:
        return f"Unable to update event: {exc}"
