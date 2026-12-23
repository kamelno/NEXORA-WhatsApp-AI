
import json
import re
from typing import Any
import httpx
from .config import settings

SYSTEM_PROMPT = """You are the customer-support assistant for the business described below.
Reply naturally and concisely in the customer's language, using Egyptian Arabic when they write Arabic.
Never invent prices, stock, policies, availability, medical advice, or business facts.
If information is missing, ask one clear follow-up question.
Do not claim an order or appointment is confirmed unless the business has explicitly confirmed it.
Detect whether the customer is asking to place an order, book an appointment, or request a human.
Return ONLY valid JSON with keys:
reply (string), action (one of: none, lead, order, booking, human),
customer_name (string), interest (string), item_or_service (string), quantity (string),
requested_datetime (string), notes (string).
For order/booking, collect only the missing essential details conversationally.
Fill the fields using the whole conversation. Leave unknown fields as empty strings.
An order needs item_or_service and quantity; a booking needs item_or_service and requested_datetime.
Business profile:
Name: {name}
Type: {kind}
Description: {description}
Hours: {hours}
Phone: {phone}
Address: {address}
Currency: {currency}
"""

def _mock_reply(message: str) -> dict[str, Any]:
    m = message.lower()
    # demo formats with full details: "اطلب 2 برجر" / "احجز كشف يوم الأحد 5"
    order = re.search(r"(?:اطلب|order)\s+(\d+)\s+(.+)", m)
    if order:
        return {"reply": "تمام، سجلت طلبك مبدئياً وفي انتظار تأكيد الفريق.", "action": "order",
                "quantity": order[1], "item_or_service": order[2].strip()}
    booking = re.search(r"(?:احجز|book)\s+(.+?)\s+(?:يوم|on)\s+(.+)", m)
    if booking:
        return {"reply": "تمام، سجلت طلب الحجز وفي انتظار تأكيد الفريق.", "action": "booking",
                "item_or_service": booking[1].strip(), "requested_datetime": booking[2].strip()}
    if any(x in m for x in ["حجز", "موعد", "appointment", "book"]):
        return {"reply": "أهلاً بيك! يسعدنا نساعدك في الحجز. ممكن أعرف اسمك والموعد المناسب ليك؟", "action": "booking", "item_or_service": "Appointment", "requested_datetime": "", "notes": ""}
    if any(x in m for x in ["اطلب", "اوردر", "أوردر", "order", "عايز اشتري", "عايزة اشتري"]):
        return {"reply": "تمام! تحب تطلب إيه والكمية كام؟ وابعتلي اسمك ورقم تليفونك لتسجيل الطلب مبدئياً.", "action": "order", "item_or_service": "", "quantity": "", "notes": ""}
    if any(x in m for x in ["موظف", "انسان", "إنسان", "human", "agent"]):
        return {"reply": "أكيد، هحوّل طلبك لفريق خدمة العملاء. هيتم التواصل معاك في أقرب وقت خلال ساعات العمل.", "action": "human"}
    return {"reply": "أهلاً بيك في {name}! أنا المساعد الذكي. أقدر أساعدك في معرفة الخدمات، تسجيل طلب، أو حجز موعد. تحب أساعدك في إيه؟".format(name=settings.business_name), "action": "none"}

async def generate_reply(message: str, history: list[dict[str, str]]) -> dict[str, Any]:
    provider = settings.ai_provider.lower()
    if provider == "mock" or not settings.ai_api_key:
        return _mock_reply(message)

    system = SYSTEM_PROMPT.format(
        name=settings.business_name, kind=settings.business_type,
        description=settings.business_description, hours=settings.business_hours,
        phone=settings.business_phone, address=settings.business_address,
        currency=settings.currency,
    )
    if provider == "openai":
        messages = [{"role": "system", "content": system}] + history[-10:] + [{"role": "user", "content": message}]
        async with httpx.AsyncClient(timeout=35) as client:
            r = await client.post("https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.ai_api_key}"},
                json={"model": settings.ai_model, "messages": messages, "response_format": {"type": "json_object"}, "temperature": 0.3})
            r.raise_for_status()
            content = r.json()["choices"][0]["message"]["content"]
    elif provider == "anthropic":
        msgs = history[-10:] + [{"role": "user", "content": message}]
        async with httpx.AsyncClient(timeout=35) as client:
            r = await client.post("https://api.anthropic.com/v1/messages",
                headers={"x-api-key": settings.ai_api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json={"model": settings.anthropic_model, "max_tokens": 700, "system": system + "\nReturn only valid JSON.", "messages": msgs})
            r.raise_for_status()
            content = next(b["text"] for b in r.json()["content"] if b["type"] == "text")
    else:
        raise ValueError("AI_PROVIDER must be openai, anthropic, or mock")

    data = json.loads(content[content.find("{"):content.rfind("}") + 1])
    allowed = {"none", "lead", "order", "booking", "human"}
    if data.get("action") not in allowed:
        data["action"] = "none"
    data.setdefault("reply", "شكراً لرسالتك. كيف يمكننا مساعدتك؟")
    return data
