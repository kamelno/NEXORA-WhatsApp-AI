import json
import os
import re
from typing import Any
from dotenv import load_dotenv
from google import genai
from google.genai import types
from .config import settings

load_dotenv()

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

    if any(x in m for x in ["حجز", "موعد", "appointment", "book"]):
        name_match = re.search(r"(?:باسم|اسمي|الاسم)\s+([^\d,،]+)", message)
        customer_name = name_match.group(1).strip() if name_match else ""
        if customer_name or re.search(r"\d{10,11}", message):
            service = "كشف أسنان" if "أسنان" in message or "اسنان" in message else "كشف"
            return {
                "reply": f"أهلاً بحضرتك{(' يا أستاذ ' + customer_name.split()[0]) if customer_name else ''}. تم تسجيل طلب حجز {service} مبدئياً، وهنأكده لحضرتك في أقرب وقت.",
                "action": "booking",
                "customer_name": customer_name,
                "item_or_service": service,
                "requested_datetime": "بكرة الساعة 6 مساءً" if "6" in message else "",
                "notes": message,
            }
        return {
            "reply": "أهلاً بيك! يسعدنا نساعدك في الحجز. ممكن أعرف اسمك والموعد المناسب ليك؟",
            "action": "booking",
            "item_or_service": "كشف",
            "requested_datetime": "",
            "notes": "",
        }

    order = re.search(r"(?:اطلب|order)\s+(\d+)\s+(.+)", m)
    if order:
        return {
            "reply": "تمام، سجلت طلبك مبدئياً وفي انتظار تأكيد الفريق.",
            "action": "order",
            "quantity": order[1],
            "item_or_service": order[2].strip(),
        }
    if any(
        x in m for x in ["اطلب", "اوردر", "أوردر", "order", "عايز اشتري", "عايزة اشتري"]
    ):
        return {
            "reply": "تمام! تحب تطلب إيه والكمية كام؟ وابعتلي اسمك ورقم تليفونك لتسجيل الطلب مبدئياً.",
            "action": "order",
            "item_or_service": "",
            "quantity": "",
            "notes": "",
        }
    if any(
        x in m for x in ["موظف", "انسان", "إنسان", "human", "agent", "استقبال", "خاص"]
    ):
        return {
            "reply": "أكيد، هحوّل طلبك لفريق الاستقبال وهيتواصل معاك حالاً لمساعدتك في استفسارك.",
            "action": "human",
        }
    if any(x in m for x in ["سعر", "أسعار", "اسعار", "مواعيد"]):
        return {
            "reply": "أهلاً بيك! عشان أساعدك بشكل أدق، تحب تستفسر عن كشف إيه؟ وهقولك المواعيد المتاحة فوراً.",
            "action": "none",
        }
    return {
        "reply": f"أهلاً بيك في {settings.business_name}! أنا المساعد الذكي. أقدر أساعدك في معرفة الخدمات، تسجيل طلب، أو حجز موعد. تحب أساعدك في إيه؟",
        "action": "none",
    }


async def generate_reply(message: str, history: list[dict[str, str]]) -> dict[str, Any]:
    system = SYSTEM_PROMPT.format(
        name=settings.business_name,
        kind=settings.business_type,
        description=settings.business_description,
        hours=settings.business_hours,
        phone=settings.business_phone,
        address=settings.business_address,
        currency=settings.currency,
    )

    gemini_key = os.getenv("GEMINI_API_KEY")
    if gemini_key:
        try:
            client = genai.Client(api_key=gemini_key)
            conversation = "\n".join(
                f"{m.get('role', 'user')}: {m.get('content', '')}"
                for m in history[-6:]
                if isinstance(m, dict)
            )
            prompt = f"{conversation}\nuser: {message}".strip()
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    response_mime_type="application/json",
                    temperature=0.3,
                ),
            )
            content = response.text or "{}"
            start = content.find("{")
            end = content.rfind("}")
            if start != -1 and end != -1:
                data = json.loads(content[start : end + 1])
            else:
                data = {"reply": content.strip(), "action": "none"}
        except Exception as e:
            print("GEMINI ERROR:", repr(e))
            return _mock_reply(message)
    else:
        return _mock_reply(message)

    allowed = {"none", "lead", "order", "booking", "human"}
    if data.get("action") not in allowed:
        data["action"] = "none"
    data.setdefault("reply", "شكراً لرسالتك. كيف يمكننا مساعدتك؟")
    return data
