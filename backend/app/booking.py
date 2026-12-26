import re
import unicodedata
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_BOOKING_INTENT = re.compile(
    r"(?:احجز|احجزي|حجز|حجزي|حجزلي|عاوز\s+احجز|عايزة?\s+احجز|"
    r"اريد\s+الحجز|أريد\s+الحجز|book(?:ing)?|appointment|reservation)",
    re.IGNORECASE,
)
_DATE_TERMS = re.compile(
    r"\b(?:today|tomorrow)\b|النهارده|النهاردة|اليوم|بكره|بكرة|غدا|غداً|غدًا",
    re.IGNORECASE,
)
_TIME_PATTERN = re.compile(
    r"(?:الساعة\s*)?(\d{1,2})(?::(\d{2}))?\s*"
    r"(صباح(?:ا|اً)?|مساء(?:ا|ً)?|ظهر|مسا|ص|م|am|pm)?",
    re.IGNORECASE,
)
_NAME_MARKER = re.compile(
    r"(?:اسمي|اسمى|الاسم\s*:?)\s*([\w\u0600-\u06ff]+(?:\s+[\w\u0600-\u06ff]+){0,3})"
    r"|(?:my name is|i am|i'm)\s+([A-Za-z][A-Za-z -]{0,80})",
    re.IGNORECASE,
)
_FILLER = re.compile(
    r"\b(?:today|tomorrow|book(?:ing)?|appointment|reservation|at|my|name|is|i|am)\b|"
    r"النهارده|النهاردة|اليوم|بكره|بكرة|غدا|غداً|غدًا|الساعة|احجزلي|احجزي|احجز|حجز|"
    r"عاوز|عايزة|عايز|أريد|اريد|لو\s+سمحت|من\s+فضلك",
    re.IGNORECASE,
)


def normalize_digits(value: str) -> str:
    return value.translate(_ARABIC_DIGITS)


def _clean(value: str) -> str:
    value = unicodedata.normalize("NFKC", normalize_digits(value)).lower()
    value = value.translate(str.maketrans("أإآ", "ااا"))
    return re.sub(r"[\u064b-\u065f\u0670]", "", value)


def has_booking_intent(message: str) -> bool:
    return bool(_BOOKING_INTENT.search(_clean(message)))


def is_booking_confirmation(message: str) -> bool:
    return bool(
        re.search(
            r"^\s*(?:yes|yeah|yep|confirm|confirmed|نعم|ايوه|أيوه|أيوة|تمام|"
            r"موافق|موافقة|اكد|أكد|تأكيد)\s*[.!؟]*\s*$",
            _clean(message),
            re.IGNORECASE,
        )
    )


def _user_texts(messages: list[dict[str, str]]) -> list[str]:
    return [message["content"] for message in messages if message.get("role") == "user"]


def booking_context(
    history: list[dict[str, str]], current_message: str
) -> list[dict[str, str]]:
    turns = history + [{"role": "user", "content": current_message}]
    starts = [
        index
        for index, turn in enumerate(turns)
        if turn.get("role") == "user"
        and has_booking_intent(str(turn.get("content", "")))
    ]
    return turns[starts[-1]:] if starts else [turns[-1]]


def _extract_name(texts: list[str], model_name: str, known_name: str) -> str:
    for text in reversed(texts):
        match = _NAME_MARKER.search(normalize_digits(text))
        if match:
            candidate = (match.group(1) or match.group(2) or "").strip(" ,،.!؟")
            candidate = _DATE_TERMS.sub(" ", candidate)
            candidate = re.sub(
                r"(?:الساعة\s*)?\d{1,2}(?::\d{2})?\s*"
                r"(?:صباح(?:ا|اً)?|مساء(?:ا|ً)?|ظهر|مسا|ص|م|am|pm)?",
                " ",
                candidate,
                flags=re.IGNORECASE,
            )
            candidate = _FILLER.sub(" ", candidate)
            candidate = re.sub(r"\s+", " ", candidate).strip(" ,،.!؟")
            if candidate:
                return candidate[:160]

    if known_name and known_name.strip().lower() not in {"guest", "demo customer", "whatsapp customer"}:
        return known_name.strip()[:160]

    for text in reversed(texts):
        candidate = _DATE_TERMS.sub(" ", _clean(text))
        candidate = re.sub(
            r"(?:الساعة\s*)?\d{1,2}(?::\d{2})?\s*"
            r"(?:صباح(?:ا|اً)?|مساء(?:ا|ً)?|ظهر|مسا|ص|م|am|pm)?",
            " ",
            candidate,
            flags=re.IGNORECASE,
        )
        candidate = _FILLER.sub(" ", candidate)
        candidate = re.sub(r"[\d:،,;.!؟?]+", " ", candidate)
        candidate = re.sub(r"\s+", " ", candidate).strip()
        if candidate and len(candidate) <= 160 and len(candidate.split()) <= 4:
            return candidate

    candidate = model_name.strip()
    if candidate.lower() in {"guest", "demo customer", "whatsapp customer"}:
        return ""
    return candidate[:160]


def _parse_relative_date(texts: list[str], tz: ZoneInfo, now: datetime) -> date | None:
    for text in reversed(texts):
        normalized = _clean(text)
        if re.search(r"\btomorrow\b|بكره|بكرة|غدا|غداً|غدًا", normalized):
            return now.astimezone(tz).date() + timedelta(days=1)
        if re.search(r"\btoday\b|النهارده|النهاردة|اليوم", normalized):
            return now.astimezone(tz).date()
        match = re.search(r"\b(20\d{2})-(\d{1,2})-(\d{1,2})\b", normalized)
        if match:
            try:
                return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
            except ValueError:
                return None
        if _has_date_reference([text]):
            return None
    return None


def _has_date_reference(texts: list[str]) -> bool:
    return any(
        re.search(
            r"\b(?:today|tomorrow|next\s+week|next\s+"
            r"(?:mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|"
            r"fri(?:day)?|sat(?:urday)?|sun(?:day)?))\b|"
            r"النهارده|النهاردة|اليوم|بكره|بكرة|غدا|غداً|غدًا|"
            r"(?:السبت|الاحد|الأحد|الاثنين|الإثنين|الثلاثاء|الأربعاء|الخميس|الجمعة)|"
            r"\b20\d{2}-\d{1,2}-\d{1,2}\b",
            _clean(text),
            re.IGNORECASE,
        )
        for text in texts
    )


def _business_hour_range(business_hours: str) -> tuple[int, int]:
    match = re.search(r"(\d{1,2}):\d{2}\s*[-–]\s*(\d{1,2}):\d{2}", business_hours)
    if not match:
        return 0, 24
    return int(match.group(1)), int(match.group(2))


def _is_within_business_hours(requested_time: time, business_hours: str) -> bool:
    start, end = _business_hour_range(business_hours)
    if start == 0 and end == 24:
        return True
    requested_minutes = requested_time.hour * 60 + requested_time.minute
    return start * 60 <= requested_minutes < end * 60


def _parse_time_value(value: str, business_hours: str) -> time | None:
    match = re.search(
        r"(?<!\d)(\d{1,2})(?::(\d{2}))?\s*(صباح(?:ا|اً)?|مساء(?:ا|ً)?|ظهر|مسا|ص|م|am|pm)?",
        _clean(value),
        re.IGNORECASE,
    )
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    meridiem = (match.group(3) or "").lower()
    if minute > 59 or hour > 23:
        return None
    if meridiem in {"pm", "م", "مسا", "ظهر"} or meridiem.startswith("مساء"):
        if hour < 12:
            hour += 12
    elif meridiem == "am" or meridiem == "ص" or meridiem.startswith("صباح"):
        if hour == 12:
            hour = 0
    elif hour <= 12:
        # With no meridiem, prefer the occurrence inside the configured daytime
        # business window (e.g. 06:00 becomes 18:00 for 10:00-22:00).
        start, end = _business_hour_range(business_hours)
        candidates = [hour % 12, (hour % 12) + 12]
        in_window = [candidate for candidate in candidates if start <= candidate < end]
        if len(in_window) == 1:
            hour = in_window[0]
        elif start <= hour < end:
            pass
        elif hour < 12 and hour + 12 < end:
            hour += 12
    return time(hour, minute)


def _parse_requested_time(
    texts: list[str], model_time: str, business_hours: str
) -> time | None:
    for text in reversed(texts):
        normalized = normalize_digits(text)
        for match in _TIME_PATTERN.finditer(normalized):
            before = normalized[max(0, match.start() - 12):match.start()].lower()
            after = normalized[match.end():match.end() + 8].lower()
            if (
                "الساعة" in before
                or "الساعة" in match.group(0)
                or match.group(3)
                or re.search(r"\bat\s*$", before, re.I)
            ):
                parsed = _parse_time_value(match.group(0), business_hours)
                if parsed:
                    return parsed
            elif re.match(r"\s*(?:am|pm)\b", after, re.I):
                parsed = _parse_time_value(match.group(0) + after[:2], business_hours)
                if parsed:
                    return parsed
    time_reference = any(
        re.search(
            r"الساعة|صباح|مساء|ظهر|مسا|\b(?:am|pm|o'clock)\b|"
            r"\bat\s+(?:\d|one|two|three|four|five|six|seven|eight|nine|ten|"
            r"eleven|twelve)\b",
            text,
            re.IGNORECASE,
        )
        for text in texts
    )
    return (
        _parse_time_value(model_time, business_hours)
        if model_time and time_reference
        else None
    )


def extract_booking_details(
    messages: list[dict[str, str]],
    model_result: dict,
    timezone_name: str,
    business_hours: str,
    known_name: str = "",
    now: datetime | None = None,
) -> dict[str, str]:
    try:
        tz = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError("Business timezone is not configured correctly.") from exc
    local_now = now or datetime.now(tz)
    if local_now.tzinfo is None:
        local_now = local_now.replace(tzinfo=tz)

    texts = _user_texts(messages)
    requested_date = _parse_relative_date(texts, tz, local_now)
    if not requested_date and model_result.get("requested_date") and _has_date_reference(texts):
        try:
            requested_date = date.fromisoformat(model_result["requested_date"])
        except (TypeError, ValueError):
            requested_date = None
    requested_time = _parse_requested_time(
        texts, model_result.get("requested_time", ""), business_hours
    )
    if requested_time and not _is_within_business_hours(requested_time, business_hours):
        requested_time = None
    name = _extract_name(texts, model_result.get("customer_name", ""), known_name)

    today = local_now.astimezone(tz).date()
    if requested_date and requested_date < today:
        requested_date = None
    if requested_date == today and requested_time:
        requested_at = datetime.combine(requested_date, requested_time, tzinfo=tz)
        if requested_at <= local_now.astimezone(tz):
            requested_time = None

    return {
        "customer_name": name,
        "requested_date": requested_date.isoformat() if requested_date else "",
        "requested_time": requested_time.strftime("%H:%M") if requested_time else "",
    }
