from fastapi.testclient import TestClient

import main


client = TestClient(main.app)


def test_health():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "fuse",
        "version": "1.0.0",
    }


def test_telegram_webhook_rejects_invalid_secret():
    response = client.post("/webhook/telegram", json={"message": {}})

    assert response.status_code == 403


def test_telegram_webhook_accepts_valid_secret():
    response = client.post(
        "/webhook/telegram",
        json={"message": {"text": "Hello"}},
        headers={"X-Telegram-Bot-Api-Secret-Token": main.settings.TELEGRAM_WEBHOOK_SECRET},
    )

    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_trigger_rejects_invalid_secret():
    response = client.post("/trigger/morning")

    assert response.status_code == 403


def test_trigger_accepts_valid_secret():
    from unittest.mock import AsyncMock, patch

    with patch("main.send_morning_briefing", new=AsyncMock()):
        response = client.post(
            "/trigger/morning",
            headers={"Authorization": f"Bearer {main.settings.TRIGGER_SECRET}"},
        )

    assert response.status_code == 200
    assert response.json() == {"status": "triggered"}
