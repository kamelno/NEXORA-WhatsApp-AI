import asyncio
import json
import logging
import os
import re
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types

from .config import settings

load_dotenv()

logger = logging.getLogger("nexora.ai")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_TIMEOUT_SECONDS = 12

SYSTEM_PROMPT = """You are the customer-support assistant for the business described below.
Reply naturally in the customer's language, using Egyptian Arabic when they write Arabic.
Never invent prices, stock, policies, availability, appointment availability, or business facts.
Never say a real-world booking is confirmed. This application can only save a demo booking request.
If a booking is in progress, continue it. Never send a generic welcome or restart the conversation.
Ask only for booking information that is missing: customer name, requested date, and requested time.
Do not treat a booking request as complete if its name, date, or time is missing.
Return ONLY one valid JSON object with exactly these string keys:
reply, action, customer_name, interest, item_or_service, quantity,
requested_datetime, requested_date, requested_time, notes.
action must be one of: none, lead, order, booking, human.
Extract customer_name and the date/time expressions from the entire conversation.
Leave unavailable information as an empty string. Do not invent a date or time.
Business profile:
Name: {name}
Type: {kind}
Description: {description}
Hours: {hours}
Timezone: {timezone}
Phone: {phone}
Address: {address}
Currency: {currency}
"""

_REQUIRED_FIELDS = {
    "reply",
    "action",
    "customer_name",
    "interest",
    "item_or_service",
    "quantity",
    "requested_datetime",
    "requested_date",
    "requested_time",
    "notes",
}
_ALLOWED_ACTIONS = {"none", "lead", "order", "booking", "human"}


class GeminiConfigurationError(RuntimeError):
    pass


class GeminiTimeoutError(RuntimeError):
    pass


class GeminiRateLimitError(RuntimeError):
    pass


class GeminiProviderError(RuntimeError):
    pass


def _mock_reply(message: str, booking_in_progress: bool = False) -> dict[str, Any]:
    m = message.lower()
    if booking_in_progress or re.search(
        r"حجز|احجز|احجزي|book|appointment|reservation", m, re.IGNORECASE
    ):
        return {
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

    order = re.search(r"(?:اطلب|order)\s+(\d+)\s+(.+)", m)
    if order:
        return {
            "reply": "تم حفظ طلبك التجريبي مبدئياً، وهو غير مؤكد حتى يراجعه فريق العمل.",
            "action": "order",
            "customer_name": "",
            "interest": "",
            "item_or_service": order.group(2).strip(),
            "quantity": order.group(1),
            "requested_datetime": "",
            "requested_date": "",
            "requested_time": "",
            "notes": "",
        }
    if any(x in m for x in ["موظف", "انسان", "إنسان", "human", "agent", "استقبال"]):
        reply = "أكيد، يمكن لفريق العمل متابعة طلبك."
        action = "human"
    else:
        reply = (
            f"أهلاً بيك في {settings.business_name}! أقدر أساعدك في استفسار أو تسجيل طلب تجريبي."
        )
        action = "none"
    return {
        "reply": reply,
        "action": action,
        "customer_name": "",
        "interest": "",
        "item_or_service": "",
        "quantity": "",
        "requested_datetime": "",
        "requested_date": "",
        "requested_time": "",
        "notes": "",
    }


def _validate_response(content: str) -> dict[str, str]:
    try:
        data = json.loads(content)
    except (TypeError, json.JSONDecodeError) as exc:
        raise GeminiProviderError("Gemini returned invalid structured output.") from exc
    if not isinstance(data, dict) or set(data) != _REQUIRED_FIELDS:
        raise GeminiProviderError("Gemini returned an unexpected response schema.")
    if any(not isinstance(data[key], str) for key in _REQUIRED_FIELDS):
        raise GeminiProviderError("Gemini returned invalid field types.")
    if data["action"] not in _ALLOWED_ACTIONS:
        raise GeminiProviderError("Gemini returned an invalid action.")
    if len(data["reply"]) > 4000 or len(data["customer_name"]) > 160:
        raise GeminiProviderError("Gemini returned fields exceeding allowed lengths.")
    return data


def _generate_sync(client: genai.Client, system: str, prompt: str):
    return client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            temperature=0.2,
        ),
    )


async def generate_reply(
    message: str,
    history: list[dict[str, str]],
    booking_in_progress: bool = False,
) -> dict[str, Any]:
    provider = settings.ai_provider.strip().lower()
    if provider == "mock":
        return _mock_reply(message, booking_in_progress)
    if provider != "gemini":
        raise GeminiConfigurationError("AI_PROVIDER must be set to 'gemini' or 'mock'.")

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not gemini_key:
        raise GeminiConfigurationError(
            "Gemini is configured but GEMINI_API_KEY is missing."
        )

    system = SYSTEM_PROMPT.format(
        name=settings.business_name,
        kind=settings.business_type,
        description=settings.business_description,
        hours=settings.business_hours,
        timezone=settings.business_timezone,
        phone=settings.business_phone,
        address=settings.business_address,
        currency=settings.currency,
    )
    prior_turns = "\n".join(
        f"{turn['role']}: {turn['content']}"
        for turn in history[-12:]
        if turn.get("role") in {"user", "assistant"}
        and isinstance(turn.get("content"), str)
    )
    conversation = f"{prior_turns}\nuser: {message}".strip()
    if booking_in_progress:
        conversation = (
            "[booking_in_progress=true; continue collecting only missing booking fields]\n"
            + conversation
        )

    try:
        client = genai.Client(
            api_key=gemini_key,
            http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_SECONDS * 1000),
        )
        response = await asyncio.wait_for(
            asyncio.to_thread(_generate_sync, client, system, conversation),
            timeout=GEMINI_TIMEOUT_SECONDS + 1,
        )
    except (asyncio.TimeoutError, TimeoutError) as exc:
        logger.warning("Gemini request timed out")
        raise GeminiTimeoutError("Gemini request timed out.") from exc
    except Exception as exc:
        status_code = getattr(exc, "status_code", None)
        if not isinstance(status_code, int):
            status_code = getattr(exc, "code", None)
        if status_code == 429:
            logger.warning("Gemini rate limit reached")
            raise GeminiRateLimitError("Gemini rate limit reached.") from exc
        if "timeout" in type(exc).__name__.lower():
            logger.warning("Gemini request timed out")
            raise GeminiTimeoutError("Gemini request timed out.") from exc
        logger.warning(
            "Gemini request failed (status=%s, error_type=%s)",
            status_code if isinstance(status_code, int) else "unknown",
            type(exc).__name__,
        )
        raise GeminiProviderError("Gemini request failed. Retry later.") from exc

    content = getattr(response, "text", None)
    if not isinstance(content, str) or not content.strip():
        raise GeminiProviderError("Gemini returned an empty response.")
    return _validate_response(content)
