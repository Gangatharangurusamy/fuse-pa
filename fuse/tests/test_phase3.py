from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

import main


client = TestClient(main.app)


def test_trigger_morning_requires_secret():
    response = client.post("/trigger/morning")
    assert response.status_code == 403


def test_trigger_morning_accepts_secret():
    with patch("main.send_morning_briefing", new=AsyncMock()):
        response = client.post(
            "/trigger/morning",
            headers={"Authorization": f"Bearer {main.settings.TRIGGER_SECRET}"},
        )
    assert response.status_code == 200
    assert response.json()["status"] == "triggered"


def test_trigger_evening_accepts_secret():
    with patch("main.send_evening_checkin", new=AsyncMock()):
        response = client.post(
            "/trigger/evening",
            headers={"Authorization": f"Bearer {main.settings.TRIGGER_SECRET}"},
        )
    assert response.status_code == 200


def test_trigger_heartbeat_accepts_secret():
    with patch("main.run_heartbeat", new=AsyncMock()):
        response = client.post(
            "/trigger/heartbeat",
            headers={"Authorization": f"Bearer {main.settings.TRIGGER_SECRET}"},
        )
    assert response.status_code == 200


def test_trigger_consolidate_accepts_secret():
    with patch("main.run_nightly_consolidation", new=AsyncMock()):
        response = client.post(
            "/trigger/consolidate",
            headers={"Authorization": f"Bearer {main.settings.TRIGGER_SECRET}"},
        )
    assert response.status_code == 200
