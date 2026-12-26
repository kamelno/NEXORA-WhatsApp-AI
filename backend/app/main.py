
import hashlib, hmac, logging, secrets
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, Request, Query
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from sqlalchemy.exc import IntegrityError
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from sqlalchemy import select, desc
import httpx
from .config import settings
from .database import Base, engine, get_db
from .models import Conversation, Message, Lead, OrderBooking, ProcessedMessage
from .schemas import ChatRequest, ChatResponse
from .ai import (
    GeminiConfigurationError,
    GeminiProviderError,
    GeminiRateLimitError,
    GeminiTimeoutError,
    generate_reply,
)
from .booking import (
    booking_context,
    extract_booking_details,
    has_booking_intent,
    is_booking_confirmation,
)

Base.metadata.create_all(bind=engine)
app = FastAPI(title=settings.app_name, version="0.1.0")
logger = logging.getLogger("nexora")
basic = HTTPBasic(auto_error=False)
BASE_DIR = Path(__file__).resolve().parent.parent
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

def require_auth(credentials: HTTPBasicCredentials | None = Depends(basic)):
    if not settings.dashboard_password:
        if settings.environment == "development":
            return
        raise HTTPException(503, "Set DASHBOARD_PASSWORD")
    if credentials and secrets.compare_digest(credentials.username.encode(), b"admin") and \
            secrets.compare_digest(credentials.password.encode(), settings.dashboard_password.encode()):
        return
    raise HTTPException(401, "Login required", headers={"WWW-Authenticate": "Basic"})

protected = [Depends(require_auth)]

def is_complete(action: str, result: dict) -> bool:
    needed = ("item_or_service", "quantity") if action == "order" else ("item_or_service", "requested_datetime")
    return all(str(result.get(k) or "").strip() for k in needed)

@app.get("/", response_class=HTMLResponse, dependencies=protected)
def dashboard():
    with open(BASE_DIR / "static" / "index.html", encoding="utf-8") as f:
        return f.read()

@app.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name, "environment": settings.environment}

@app.post("/api/chat", response_model=ChatResponse, dependencies=protected)
async def chat_endpoint(payload: ChatRequest, db: Session = Depends(get_db)):
    return await chat(payload, db)

async def chat(payload: ChatRequest, db: Session = Depends(get_db)):
    conversation = db.get(Conversation, payload.conversation_id) if payload.conversation_id else None
    if conversation is None:
        conversation = Conversation(customer_name=payload.customer_name, phone=payload.phone, channel=payload.channel)
        db.add(conversation); db.commit(); db.refresh(conversation)
    history_rows = db.scalars(select(Message).where(Message.conversation_id == conversation.id).order_by(Message.id)).all()
    history = [{"role": m.role, "content": m.content} for m in history_rows if m.role in ("user", "assistant")]
    booking_in_progress = conversation.status == "booking_in_progress"
    if has_booking_intent(payload.message):
        booking_in_progress = True
        conversation.status = "booking_in_progress"
    db.add(Message(conversation_id=conversation.id, role="user", content=payload.message))
    db.commit()
    model_history = (
        booking_context(history, payload.message)[:-1]
        if booking_in_progress
        else history
    )
    try:
        result = await generate_reply(
            payload.message,
            model_history,
            booking_in_progress=booking_in_progress,
        )
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except GeminiTimeoutError as exc:
        raise HTTPException(status_code=504, detail="Gemini request timed out. Retry later.") from exc
    except GeminiRateLimitError as exc:
        raise HTTPException(status_code=429, detail="Gemini rate limit reached. Retry later.") from exc
    except GeminiProviderError as exc:
        raise HTTPException(status_code=502, detail="Gemini request failed. Retry later.") from exc

    if (
        conversation.status == "booking_request_saved"
        and is_booking_confirmation(payload.message)
    ):
        existing = (
            db.query(OrderBooking)
            .filter_by(
                conversation_id=conversation.id,
                record_type="booking",
                status="pending_confirmation",
            )
            .order_by(desc(OrderBooking.id))
            .first()
        )
        if existing is None:
            raise HTTPException(
                status_code=409,
                detail="The saved demo booking request could not be found.",
            )
        reply = (
            "تم تأكيد تسجيل طلب الحجز التجريبي. لا يوجد حجز خارجي مؤكد ولم يتم التحقق من التوافر."
            if not payload.message.isascii()
            else "Your demo booking request is recorded. No external reservation is confirmed and availability was not checked."
        )
        db.add(
            Message(
                conversation_id=conversation.id,
                role="assistant",
                content=reply,
            )
        )
        db.commit()
        return ChatResponse(
            conversation_id=conversation.id,
            reply=reply,
            action="booking",
            saved_record_id=existing.id,
        )

    if result.get("action") == "booking" and not booking_in_progress:
        booking_in_progress = True
        conversation.status = "booking_in_progress"

    if booking_in_progress:
        booking_messages = booking_context(history, payload.message)
        details = extract_booking_details(
            booking_messages,
            result,
            settings.business_timezone,
            settings.business_hours,
            known_name=payload.customer_name,
        )
        customer_name = details["customer_name"]
        requested_date = details["requested_date"]
        requested_time = details["requested_time"]
        missing = []
        if not customer_name:
            missing.append("name")
        if not requested_date:
            missing.append("date")
        if not requested_time:
            missing.append("time")

        if missing:
            conversation.status = "booking_in_progress"
            arabic = not payload.message.isascii()
            questions = []
            if not customer_name:
                questions.append("الاسم")
            if not requested_date:
                questions.append("اليوم")
            if not requested_time:
                questions.append("الوقت")
            if arabic:
                reply = "أكيد، ما " + " و".join(questions) + " المناسب لطلب الحجز؟"
            else:
                reply = "What " + " and ".join(questions) + " would you prefer for the booking request?"
            db.add(
                Message(
                    conversation_id=conversation.id,
                    role="assistant",
                    content=reply,
                )
            )
            db.commit()
            return ChatResponse(
                conversation_id=conversation.id,
                reply=reply,
                action="booking",
            )

        requested_datetime = (
            f"{requested_date} {requested_time} {settings.business_timezone}"
        )
        item_or_service = str(result.get("item_or_service") or "appointment request")[:200]
        existing = db.scalar(
            select(OrderBooking.id).filter_by(
                conversation_id=conversation.id,
                record_type="booking",
                requested_datetime=requested_datetime,
                status="pending_confirmation",
            ).limit(1)
        )
        if existing:
            saved_id = existing
        else:
            record = OrderBooking(
                conversation_id=conversation.id,
                record_type="booking",
                customer_name=customer_name,
                phone=payload.phone,
                item_or_service=item_or_service,
                requested_datetime=requested_datetime,
                notes="Demo booking request; external availability not checked.",
                status="pending_confirmation",
            )
            db.add(record)
            db.flush()
            saved_id = record.id
        conversation.customer_name = customer_name
        conversation.status = "booking_request_saved"
        db.commit()

        date_label = requested_date
        requested_clock = datetime.strptime(requested_time, "%H:%M")
        clock = requested_clock.strftime("%I:%M %p").lstrip("0")
        if payload.message.isascii():
            reply = (
                f"Demo booking request saved for {customer_name} on {date_label} at {clock}. "
                "This is not a confirmed external reservation; availability was not checked. "
                "Would you like to confirm this demo request?"
            )
        else:
            arabic_hour = requested_clock.hour % 12 or 12
            arabic_period = "مساءً" if requested_clock.hour >= 12 else "صباحاً"
            arabic_clock = str(arabic_hour)
            if requested_clock.minute:
                arabic_clock += f":{requested_clock.minute:02d}"
            reply = (
                f"تم تسجيل طلب حجز تجريبي باسم {customer_name} يوم {date_label} "
                f"الساعة {arabic_clock} {arabic_period}. "
                "الطلب غير مؤكد كتوافر فعلي ولم يتم التحقق من المواعيد. "
                "هل ترغب في تأكيد تسجيل الطلب التجريبي؟"
            )
        db.add(
            Message(
                conversation_id=conversation.id,
                role="assistant",
                content=reply,
            )
        )
        db.commit()
        return ChatResponse(
            conversation_id=conversation.id,
            reply=reply,
            action="booking",
            saved_record_id=saved_id,
        )

    action = result.get("action", "none")
    saved_id = None
    if action == "lead":
        record = Lead(conversation_id=conversation.id, customer_name=result.get("customer_name") or payload.customer_name,
                      phone=payload.phone, interest=result.get("interest", ""), notes=result.get("notes", ""))
        db.add(record); db.flush(); saved_id = record.id
    elif action in ("order", "booking") and is_complete(action, result):
        same = {k: str(result.get(k) or "").strip() for k in ("item_or_service", "quantity", "requested_datetime")}
        exists = db.scalar(select(OrderBooking.id).filter_by(conversation_id=conversation.id, record_type=action,
                                                              status="pending_confirmation", **same).limit(1))
        record = None if exists else OrderBooking(conversation_id=conversation.id, record_type=action,
            customer_name=result.get("customer_name") or payload.customer_name, phone=payload.phone,
            notes=result.get("notes", ""), **same)
        if record:
            db.add(record); db.flush(); saved_id = record.id
    elif action == "human":
        conversation.status = "handoff_requested"
    reply = str(result.get("reply", "شكراً لتواصلك معنا."))[:4000]
    db.add(Message(conversation_id=conversation.id, role="assistant", content=reply))
    db.commit()

    # Optional n8n/Sheets event. The core app remains functional if the webhook is unset.
    if saved_id and settings.n8n_webhook_url:
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.post(settings.n8n_webhook_url, json={
                    "record_id": saved_id, "record_type": action, "conversation_id": conversation.id,
                    "customer_name": payload.customer_name, "phone": payload.phone,
                    "details": result, "created_at": datetime.now(timezone.utc).isoformat()
                })
                response.raise_for_status()
        except Exception as exc:
            logger.error("n8n webhook failed for record %s: %s", saved_id, type(exc).__name__)
    return ChatResponse(conversation_id=conversation.id, reply=reply, action=action, saved_record_id=saved_id)

@app.get("/api/overview", dependencies=protected)
def overview(db: Session = Depends(get_db)):
    conversations = db.scalars(select(Conversation).order_by(desc(Conversation.created_at)).limit(30)).all()
    leads = db.scalars(select(Lead).order_by(desc(Lead.created_at)).limit(30)).all()
    records = db.scalars(select(OrderBooking).order_by(desc(OrderBooking.created_at)).limit(30)).all()
    return {
        "metrics": {"conversations": db.query(Conversation).count(), "leads": db.query(Lead).count(),
                    "orders_bookings": db.query(OrderBooking).count(), "handoffs": db.query(Conversation).filter_by(status="handoff_requested").count()},
        "conversations": [{"id": c.id, "name": c.customer_name, "phone": c.phone, "channel": c.channel, "status": c.status,
                           "created_at": c.created_at.isoformat()} for c in conversations],
        "records": [{"id": r.id, "type": r.record_type, "name": r.customer_name, "phone": r.phone,
                     "item": r.item_or_service, "quantity": r.quantity, "datetime": r.requested_datetime,
                     "status": r.status, "created_at": r.created_at.isoformat()} for r in records],
        "leads": [{"id": l.id, "name": l.customer_name, "phone": l.phone, "interest": l.interest, "status": l.status} for l in leads]
    }

@app.get("/api/conversations/{conversation_id}", dependencies=protected)
def conversation_detail(conversation_id: int, db: Session = Depends(get_db)):
    c = db.get(Conversation, conversation_id)
    if not c: raise HTTPException(404, "Conversation not found")
    msgs = db.scalars(select(Message).where(Message.conversation_id == conversation_id).order_by(Message.id)).all()
    return {"id": c.id, "messages": [{"role": m.role, "content": m.content, "created_at": m.created_at.isoformat()} for m in msgs]}

@app.get("/webhooks/whatsapp")
def verify_whatsapp(
    hub_mode: str = Query("", alias="hub.mode"),
    hub_verify_token: str = Query("", alias="hub.verify_token"),
    hub_challenge: str = Query("", alias="hub.challenge")
):
    if hub_mode == "subscribe" and hmac.compare_digest(hub_verify_token, settings.whatsapp_verify_token):
        return PlainTextResponse(hub_challenge)
    raise HTTPException(403, "WhatsApp webhook verification failed")

def verify_signature(raw: bytes, signature: str) -> bool:
    if not settings.whatsapp_app_secret:
        return settings.environment != "production"
    expected = "sha256=" + hmac.new(settings.whatsapp_app_secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")

async def send_whatsapp(to: str, text: str):
    if not settings.whatsapp_access_token or not settings.whatsapp_phone_number_id:
        return
    url = f"https://graph.facebook.com/{settings.graph_api_version}/{settings.whatsapp_phone_number_id}/messages"
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(url, headers={"Authorization": f"Bearer {settings.whatsapp_access_token}"},
            json={"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text}})
        response.raise_for_status()

@app.post("/webhooks/whatsapp")
async def receive_whatsapp(request: Request, db: Session = Depends(get_db)):
    raw = await request.body()
    if not verify_signature(raw, request.headers.get("x-hub-signature-256", "")):
        raise HTTPException(401, "Invalid webhook signature")
    body = await request.json()
    try:
        value = body["entry"][0]["changes"][0]["value"]
        messages = value.get("messages", [])
        for msg in messages:
            if msg.get("type") != "text": continue
            phone = msg["from"]
            profile = (value.get("contacts") or [{}])[0].get("profile", {})
            name = profile.get("name", "WhatsApp Customer")
            text = msg["text"]["body"]
            message_id = msg["id"]
            try:
                db.add(ProcessedMessage(message_id=message_id)); db.commit()
            except IntegrityError:
                db.rollback()
                continue  # Meta retry of a message already handled
            try:
                conversation_id = db.scalar(select(Conversation.id).filter_by(phone=phone, channel="whatsapp")
                                            .order_by(desc(Conversation.id)).limit(1))
                response = await chat(ChatRequest(message=text[:4000], conversation_id=conversation_id,
                                                  customer_name=name, phone=phone, channel="whatsapp"), db)
            except Exception:
                db.rollback()
                db.query(ProcessedMessage).filter_by(message_id=message_id).delete(); db.commit()
                raise  # non-2xx so Meta retries
            try:
                await send_whatsapp(phone, response.reply)
            except Exception as exc:
                logger.error("WhatsApp send failed for message %s: %s", message_id, type(exc).__name__)
    except (KeyError, IndexError, TypeError):
        # Status notifications and unrelated webhook events are acknowledged safely.
        pass
    return {"status": "received"}
