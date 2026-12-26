from fastapi.testclient import TestClient
from app.main import app
from app.config import settings

client = TestClient(app)

def event(mid, text):
    return {"entry": [{"changes": [{"value": {"messages": [{"id": mid, "from": "201000", "type": "text", "text": {"body": text}}]}}]}]}

def test_whatsapp_memory_dedupe_and_complete_orders(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "mock")
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "dashboard_password", "")
    monkeypatch.setattr(settings, "whatsapp_app_secret", "")
    monkeypatch.setattr(settings, "whatsapp_access_token", "")
    before = client.get("/api/overview").json()["metrics"]
    for mid, text in [("a", "عايز اطلب"), ("b", "اطلب 2 برجر"), ("b", "اطلب 2 برجر"), ("c", "اطلب 2 برجر")]:
        assert client.post("/webhooks/whatsapp", json=event(mid, text)).status_code == 200
    after = client.get("/api/overview").json()["metrics"]
    assert after["conversations"] - before["conversations"] == 1
    assert after["orders_bookings"] - before["orders_bookings"] == 1

def test_login_required(monkeypatch):
    monkeypatch.setattr(settings, "dashboard_password", "s3cret")
    for path in ("/", "/api/overview", "/api/conversations/1"):
        assert client.get(path).status_code == 401
    assert client.post("/api/chat", json={"message": "hi"}).status_code == 401
    assert client.get("/api/overview", auth=("admin", "s3cret")).status_code == 200
