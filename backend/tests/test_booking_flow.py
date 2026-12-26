import asyncio
import json
from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from app import ai
from app.booking import booking_context, extract_booking_details, has_booking_intent
from app.config import settings
from app.database import SessionLocal, engine
from app.main import app
from app.models import Conversation, Message, OrderBooking

client = TestClient(app)


def gemini_result(**overrides):
    result = {
        "reply": "",
        "action": "booking",
        "customer_name": "",
        "interest": "",
        "item_or_service": "appointment request",
        "quantity": "",
        "requested_datetime": "",
        "requested_date": "",
        "requested_time": "",
        "notes": "",
    }
    result.update(overrides)
    return result


def install_booking_reply(monkeypatch, response=None):
    async def generate(message, history, booking_in_progress=False):
        return response or gemini_result()

    monkeypatch.setattr("app.main.generate_reply", generate)
    monkeypatch.setattr(settings, "business_timezone", "Africa/Cairo")
    monkeypatch.setattr(settings, "business_hours", "Daily, 10:00-22:00")
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "dashboard_password", "")


def post_chat(message, conversation_id=None, customer_name="Demo Customer"):
    return client.post(
        "/api/chat",
        json={
            "message": message,
            "conversation_id": conversation_id,
            "customer_name": customer_name,
            "phone": "demo-user",
            "channel": "demo",
        },
    )


def test_booking_request_then_name_and_datetime_in_next_message(monkeypatch):
    install_booking_reply(monkeypatch)
    first = post_chat("عاوز احجز")
    assert first.status_code == 200
    assert "NEXORA Demo Business" not in first.json()["reply"]
    assert "الاسم" in first.json()["reply"]

    second = post_chat("كامل محمد بكرة الساعة ٦", first.json()["conversation_id"])
    assert second.status_code == 200
    assert second.json()["saved_record_id"] is not None
    assert "كامل محمد" in second.json()["reply"]
    assert "الساعة 6 مساءً" in second.json()["reply"]
    assert "غير مؤكد" in second.json()["reply"]


def test_name_date_and_time_collected_across_multiple_turns(monkeypatch):
    install_booking_reply(monkeypatch)
    first = post_chat("عاوز أحجز")
    conversation_id = first.json()["conversation_id"]
    second = post_chat("اسمي كامل محمد", conversation_id)
    assert "اليوم" in second.json()["reply"]
    assert "الوقت" in second.json()["reply"]
    third = post_chat("بكرة", conversation_id)
    assert "الوقت" in third.json()["reply"]
    fourth = post_chat("الساعة ٦", conversation_id)
    assert fourth.status_code == 200
    assert fourth.json()["saved_record_id"]

    with SessionLocal() as db:
        conversation = db.get(Conversation, conversation_id)
        assert conversation.status == "booking_request_saved"
        assert conversation.customer_name == "كامل محمد"
        rows = db.query(Message).filter_by(conversation_id=conversation_id).count()
        assert rows == 8


def test_missing_name_is_requested_and_no_record_is_saved(monkeypatch):
    install_booking_reply(monkeypatch)
    response = post_chat("بكرة الساعة ٦")
    assert response.status_code == 200
    assert "الاسم" in response.json()["reply"]
    assert response.json()["saved_record_id"] is None
    with SessionLocal() as db:
        assert db.query(OrderBooking).filter_by(
            conversation_id=response.json()["conversation_id"]
        ).count() == 0


def test_missing_time_is_requested(monkeypatch):
    install_booking_reply(monkeypatch)
    first = post_chat("عاوز احجز")
    second = post_chat(
        "اسمي كامل محمد بكرة", first.json()["conversation_id"]
    )
    assert second.status_code == 200
    assert "الوقت" in second.json()["reply"]
    assert "الاسم" not in second.json()["reply"]
    assert second.json()["saved_record_id"] is None


def test_conversation_messages_persist_across_http_requests(monkeypatch):
    install_booking_reply(monkeypatch)
    first = post_chat("عاوز احجز")
    conversation_id = first.json()["conversation_id"]
    second = post_chat("اسمي كامل محمد", conversation_id)
    assert second.status_code == 200
    with SessionLocal() as db:
        messages = (
            db.query(Message)
            .filter_by(conversation_id=conversation_id)
            .order_by(Message.id)
            .all()
        )
        conversation = db.get(Conversation, conversation_id)
    assert [message.content for message in messages if message.role == "user"] == [
        "عاوز احجز",
        "اسمي كامل محمد",
    ]
    assert conversation.status == "booking_in_progress"


def test_repeated_complete_booking_message_does_not_duplicate(monkeypatch):
    install_booking_reply(monkeypatch)
    first = post_chat("عاوز احجز")
    conversation_id = first.json()["conversation_id"]
    message = "كامل محمد بكرة الساعة ٦"
    completed = post_chat(message, conversation_id)
    repeated = post_chat(message, conversation_id)
    assert completed.status_code == repeated.status_code == 200
    assert repeated.json()["saved_record_id"] == completed.json()["saved_record_id"]
    with SessionLocal() as db:
        assert (
            db.query(OrderBooking)
            .filter_by(conversation_id=conversation_id, record_type="booking")
            .count()
            == 1
        )


def test_confirmation_reuses_saved_demo_request_without_claiming_reservation(monkeypatch):
    install_booking_reply(monkeypatch)
    first = post_chat("عاوز احجز")
    completed = post_chat(
        "كامل محمد بكرة الساعة ٦", first.json()["conversation_id"]
    )
    confirmed = post_chat("نعم", first.json()["conversation_id"])
    assert confirmed.status_code == 200
    assert confirmed.json()["saved_record_id"] == completed.json()["saved_record_id"]
    assert "لا يوجد حجز خارجي مؤكد" in confirmed.json()["reply"]
    with SessionLocal() as db:
        assert (
            db.query(OrderBooking)
            .filter_by(conversation_id=first.json()["conversation_id"])
            .count()
            == 1
        )


def test_english_booking_flow(monkeypatch):
    install_booking_reply(monkeypatch)
    first = post_chat("I want to book an appointment")
    second = post_chat(
        "My name is Kamel Mohamed, tomorrow at 6 pm",
        first.json()["conversation_id"],
    )
    assert second.status_code == 200
    assert second.json()["saved_record_id"]
    assert "Kamel Mohamed" in second.json()["reply"]
    assert "not a confirmed external reservation" in second.json()["reply"]


def test_arabic_relative_date_uses_business_timezone():
    now = datetime.fromisoformat("2026-12-26T23:30:00+02:00")
    details = extract_booking_details(
        [{"role": "user", "content": "اسمي كامل محمد بكرة الساعة ٦"}],
        gemini_result(),
        "Africa/Cairo",
        "Daily, 10:00-22:00",
        now=now,
    )
    assert details == {
        "customer_name": "كامل محمد",
        "requested_date": "2026-12-27",
        "requested_time": "18:00",
    }


def test_booking_context_does_not_reuse_dates_from_before_booking():
    history = [
        {"role": "user", "content": "I want to visit tomorrow at 5"},
        {"role": "assistant", "content": "Welcome"},
        {"role": "user", "content": "عاوز احجز"},
        {"role": "assistant", "content": "ممكن أعرف الاسم والموعد؟"},
        {"role": "user", "content": "اسمي كامل محمد"},
    ]
    context = booking_context(history, "الساعة ٦")
    details = extract_booking_details(
        context,
        gemini_result(),
        "Africa/Cairo",
        "Daily, 10:00-22:00",
    )
    assert details["customer_name"] == "كامل محمد"
    assert details["requested_date"] == ""
    assert details["requested_time"] == "18:00"


def test_gemini_date_and_time_extraction_requires_user_date_time_cues():
    now = datetime.fromisoformat("2026-12-26T23:30:00+02:00")
    messages = [
        {"role": "user", "content": "My name is Kamel Mohamed"},
        {"role": "user", "content": "Next Monday at seven"},
    ]
    details = extract_booking_details(
        messages,
        gemini_result(
            requested_date="2026-12-28",
            requested_time="19:00",
        ),
        "Africa/Cairo",
        "Daily, 10:00-22:00",
        now=now,
    )
    assert details["requested_date"] == "2026-12-28"
    assert details["requested_time"] == "19:00"

    without_date_or_time = extract_booking_details(
        [{"role": "user", "content": "My name is Kamel Mohamed"}],
        gemini_result(
            requested_date="2026-12-28",
            requested_time="19:00",
        ),
        "Africa/Cairo",
        "Daily, 10:00-22:00",
        now=now,
    )
    assert without_date_or_time["requested_date"] == ""
    assert without_date_or_time["requested_time"] == ""


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("عاوز أحجز", True),
        ("عايزة احجز", True),
        ("I need an appointment", True),
        ("hello", False),
    ],
)
def test_booking_intent_detection(message, expected):
    assert has_booking_intent(message) is expected


def test_booking_database_insert_precedes_saved_confirmation(monkeypatch):
    install_booking_reply(monkeypatch)
    first = post_chat("عاوز احجز")
    insert_order = []
    confirmation = "تم تسجيل طلب حجز تجريبي"

    def observe_queries(connection, cursor, statement, parameters, context, executemany):
        normalized = statement.lower()
        if "insert into orders_bookings" in normalized:
            insert_order.append("booking")
        elif "insert into messages" in normalized and confirmation in str(parameters):
            insert_order.append("confirmation")

    event.listen(engine, "before_cursor_execute", observe_queries)
    try:
        result = post_chat(
            "اسمي كامل محمد بكرة الساعة ٦", first.json()["conversation_id"]
        )
    finally:
        event.remove(engine, "before_cursor_execute", observe_queries)
    assert result.status_code == 200
    assert result.json()["saved_record_id"]
    assert insert_order.index("booking") < insert_order.index("confirmation")
    with SessionLocal() as db:
        record = db.get(OrderBooking, result.json()["saved_record_id"])
    assert record is not None
    assert record.status == "pending_confirmation"
    assert record.notes.startswith("Demo booking request")
    assert "تم تسجيل طلب" in result.json()["reply"]
    assert "غير مؤكد" in result.json()["reply"]


def test_health_and_dashboard_still_work():
    assert client.get("/health").status_code == 200
    assert client.get("/").status_code == 200


def test_dashboard_and_chat_require_auth_outside_development(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "dashboard_password", "test-password")
    assert client.get("/").status_code == 401
    assert post_chat("hello").status_code == 401
    assert client.get("/", auth=("admin", "test-password")).status_code == 200


def test_missing_gemini_key_reports_configuration_error(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ai.GeminiConfigurationError, match="GEMINI_API_KEY is missing"):
        asyncio.run(ai.generate_reply("Hi", []))


def test_gemini_api_failure_preserves_booking_state(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-key")
    monkeypatch.setattr(
        ai,
        "_generate_sync",
        lambda *_: (_ for _ in ()).throw(RuntimeError("safe test failure")),
    )
    monkeypatch.setattr(ai.genai, "Client", lambda **_: object())
    with pytest.raises(ai.GeminiProviderError):
        asyncio.run(ai.generate_reply("عاوز احجز", [], booking_in_progress=True))

    async def fail(message, history, booking_in_progress=False):
        raise ai.GeminiProviderError("Gemini request failed.")

    monkeypatch.setattr("app.main.generate_reply", fail)
    response = post_chat("عاوز احجز")
    assert response.status_code == 502
    with SessionLocal() as db:
        conversation = db.query(Conversation).order_by(Conversation.id.desc()).first()
        assert conversation.status == "booking_in_progress"
        assert any(message.role == "user" for message in conversation.messages)


def test_gemini_timeout_is_reported_and_does_not_fallback(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-key")
    monkeypatch.setattr(
        ai,
        "_generate_sync",
        lambda *_: (_ for _ in ()).throw(TimeoutError()),
    )
    monkeypatch.setattr(ai.genai, "Client", lambda **_: object())
    with pytest.raises(ai.GeminiTimeoutError):
        asyncio.run(ai.generate_reply("continue", [], booking_in_progress=True))


def test_gemini_rate_limit_is_reported(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-key")
    error = RuntimeError("rate limited")
    error.code = 429
    monkeypatch.setattr(
        ai,
        "_generate_sync",
        lambda *_: (_ for _ in ()).throw(error),
    )
    monkeypatch.setattr(ai.genai, "Client", lambda **_: object())
    with pytest.raises(ai.GeminiRateLimitError):
        asyncio.run(ai.generate_reply("continue", [], booking_in_progress=True))


def test_gemini_structured_response_is_validated(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-key")
    result = gemini_result(action="booking", customer_name="Kamel")
    monkeypatch.setattr(
        ai,
        "_generate_sync",
        lambda *_: SimpleNamespace(text=json.dumps(result)),
    )
    monkeypatch.setattr(ai.genai, "Client", lambda **_: object())
    output = asyncio.run(ai.generate_reply("book tomorrow", []))
    assert output["customer_name"] == "Kamel"
    assert output["action"] == "booking"


def test_invalid_gemini_response_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-key")
    monkeypatch.setattr(
        ai,
        "_generate_sync",
        lambda *_: SimpleNamespace(text='{"reply":"welcome","action":"none"}'),
    )
    monkeypatch.setattr(ai.genai, "Client", lambda **_: object())
    with pytest.raises(ai.GeminiProviderError, match="unexpected response schema"):
        asyncio.run(ai.generate_reply("hello", []))
