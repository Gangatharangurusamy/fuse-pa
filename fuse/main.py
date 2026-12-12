from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from sqlalchemy import text

from config import settings
from gateway.telegram import handle_update, register_webhook, send_message
from database import connection as database_connection
from database.models import Base
from memory.vector import ensure_collection
from memory.consolidation import run_nightly_consolidation
from proactivity.triggers import send_morning_briefing, send_evening_checkin, run_heartbeat


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.DATABASE_URL:
        database_connection.init_database()
        async with database_connection.async_engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
            await connection.execute(text("ALTER TABLE users ALTER COLUMN telegram_id TYPE BIGINT"))
    if settings.QDRANT_URL and settings.QDRANT_API_KEY:
        ensure_collection()
    if settings.webhook_url:
        await register_webhook(
            settings.TELEGRAM_BOT_TOKEN,
            settings.webhook_url,
            settings.TELEGRAM_WEBHOOK_SECRET,
        )
    yield


app = FastAPI(title="Fuse Personal AI Agent", lifespan=lifespan)


def validate_trigger(request: Request) -> None:
    authorization = request.headers.get("Authorization", "")
    if authorization != f"Bearer {settings.TRIGGER_SECRET}":
        raise HTTPException(status_code=403, detail="Invalid trigger secret")


@app.get("/health")
async def health():
    return {"status": "ok", "service": "fuse", "version": "1.0.0"}


@app.post("/webhook/telegram")
async def telegram_webhook(request: Request, background_tasks: BackgroundTasks):
    secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
    if secret != settings.TELEGRAM_WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Invalid Telegram webhook secret")

    update = await request.json()

    async def process_update():
        reply = await handle_update(update, settings)
        if reply:
            message = update.get("message") or update.get("edited_message") or {}
            chat_id = (message.get("chat") or {}).get("id")
            if chat_id:
                await send_message(settings.TELEGRAM_BOT_TOKEN, int(chat_id), reply)

    background_tasks.add_task(process_update)
    return {"ok": True}


@app.post("/trigger/morning")
async def trigger_morning(request: Request, background_tasks: BackgroundTasks):
    validate_trigger(request)
    background_tasks.add_task(send_morning_briefing)
    return {"status": "triggered"}


@app.post("/trigger/evening")
async def trigger_evening(request: Request, background_tasks: BackgroundTasks):
    validate_trigger(request)
    background_tasks.add_task(send_evening_checkin)
    return {"status": "triggered"}


@app.post("/trigger/heartbeat")
async def trigger_heartbeat(request: Request, background_tasks: BackgroundTasks):
    validate_trigger(request)
    background_tasks.add_task(run_heartbeat)
    return {"status": "triggered"}


@app.post("/trigger/consolidate")
async def trigger_consolidate(request: Request, background_tasks: BackgroundTasks):
    validate_trigger(request)
    background_tasks.add_task(run_nightly_consolidation)
    return {"status": "triggered"}
