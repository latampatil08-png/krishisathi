"""AI interpretation for multilingual voice/text farming commands, record extraction, and saved data queries."""

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import logging

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    PermissionDeniedError,
    RateLimitError,
)

from app.core.config import get_settings
from app.db import repository
from app.services import assistant

logger = logging.getLogger(__name__)

VALID_CATEGORIES = {"fertilizer", "pesticide", "seeds", "labour", "tractor", "irrigation", "other"}
VALID_ACTIVITIES = {"sowing", "watering", "spraying", "harvesting", "fertilizing", "weeding", "ploughing", "other"}
VALID_LAND_UNITS = {"acre", "hectare"}

INTERPRET_PROMPT = """You are KrishiSathi's intent classifier and structured agricultural record extractor.
Today's date is {today} (ISO YYYY-MM-DD). Yesterday was {yesterday}.
Current month is {month_start} to {month_end}.

Classify the farmer's message (in English, Kannada, or Hindi) into exactly one intent:
1. "record": The farmer is reporting or logging a purchase, farming expense, or field activity they did/paid for (e.g., fertilizer purchase, pesticide, seeds, labour charges, tractor rental, irrigation cost, sowing/watering/spraying/harvesting date, land area, farmer name/village).
2. "query": The farmer is asking about their OWN saved farming records, past expenses, spending totals, or field activity dates (e.g., "How much have I spent on fertilizer this month?", "What did I spend on paddy?", "When did I last spray pesticides?").
3. "question": General farming advice, crop/pest diagnosis, or any general knowledge question.

Return strictly valid JSON matching this schema:
{{
  "intent": "record" | "query" | "question",
  "expenses": [
    {{
      "farmer_name": string | null,
      "village": string | null,
      "crop_name": string | null,
      "land_area": number | null,
      "land_unit": "acre" | "hectare",
      "category": "fertilizer" | "pesticide" | "seeds" | "labour" | "tractor" | "irrigation" | "other",
      "item_name": string,
      "quantity": number | null,
      "quantity_unit": string | null,
      "unit_price": number | null,
      "total_cost": number | null,
      "expense_date": "YYYY-MM-DD",
      "notes": string | null
    }}
  ],
  "activities": [
    {{
      "farmer_name": string | null,
      "village": string | null,
      "crop_name": string,
      "land_area": number | null,
      "land_unit": "acre" | "hectare",
      "activity_type": "sowing" | "watering" | "spraying" | "harvesting" | "fertilizing" | "weeding" | "ploughing" | "other",
      "activity_date": "YYYY-MM-DD",
      "details": string | null,
      "cost": number | null,
      "notes": string | null
    }}
  ],
  "query_filter": {{
    "domain": "expenses" | "activities" | "all",
    "category": "fertilizer" | "pesticide" | "seeds" | "labour" | "tractor" | "irrigation" | "other" | "all" | null,
    "activity_type": "sowing" | "watering" | "spraying" | "harvesting" | "fertilizing" | "weeding" | "ploughing" | "other" | null,
    "crop_name": string | null,
    "farmer_name": string | null,
    "village": string | null,
    "date_from": "YYYY-MM-DD" | null,
    "date_to": "YYYY-MM-DD" | null
  }} | null
}}

Rules:
- For "record", compute total_cost = quantity * unit_price when quantity and unit_price are both given and total_cost is not stated separately.
- Normalize quantity_unit to lowercase English (e.g., "bag", "kg", "litre", "packet", "hour", "day") when clear.
- Translate item_name, crop_name, and details to concise readable English or keep proper names clear; preserve farmer_name and village accurately.
- If a date is omitted on a record, use "{today}". Resolve relative words like "today", "yesterday", "ನಿನ್ನೆ", "ಇಂದು", "कल", "आज" accurately.
- If a pesticide/fertilizer/seed purchase is combined with spraying/sowing/fertilizing on a crop, extract the expense in "expenses" AND the field event in "activities" with cost 0 on the activity so costs are never double-counted.
- For "query", if the farmer says "this month" / "ಈ ತಿಂಗಳು" / "इस महीने", set date_from="{month_start}" and date_to="{month_end}".
- For "question", set expenses=[], activities=[], query_filter=null.
"""

CATEGORY_LABELS = {
    "en": {
        "fertilizer": "fertilizer",
        "pesticide": "pesticide",
        "seeds": "seeds",
        "labour": "labour",
        "tractor": "tractor rental",
        "irrigation": "irrigation",
        "other": "other farming expenses",
        "all": "all farming expenses",
    },
    "kn": {
        "fertilizer": "ಗೊಬ್ಬರ",
        "pesticide": "ಕೀಟನಾಶಕ",
        "seeds": "ಬೀಜ",
        "labour": "ಕೂಲಿ",
        "tractor": "ಟ್ರ್ಯಾಕ್ಟರ್ ಬಾಡಿಗೆ",
        "irrigation": "ನೀರಾವರಿ",
        "other": "ಇತರೆ ಕೃಷಿ ವೆಚ್ಚ",
        "all": "ಎಲ್ಲ ಕೃಷಿ ವೆಚ್ಚಗಳು",
    },
    "hi": {
        "fertilizer": "उर्वरक",
        "pesticide": "कीटनाशक",
        "seeds": "बीज",
        "labour": "मजदूरी",
        "tractor": "ट्रैक्टर किराया",
        "irrigation": "सिंचाई",
        "other": "अन्य खेती खर्च",
        "all": "सभी खेती खर्च",
    },
}


def _to_decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    if not dec.is_finite():
        return None
    return dec


def _safe_iso_date(value: object, fallback: date) -> str:
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip()[:10]).isoformat()
        except ValueError:
            pass
    return fallback.isoformat()


def _normalize_expense_draft(raw: dict, fallback_date: date, source_text: str) -> dict:
    category = str(raw.get("category") or "other").strip().lower()
    if category not in VALID_CATEGORIES:
        category = "other"
    land_unit = str(raw.get("land_unit") or "acre").strip().lower()
    if land_unit not in VALID_LAND_UNITS:
        land_unit = "acre"

    quantity = _to_decimal(raw.get("quantity"))
    if quantity is not None and quantity <= 0:
        quantity = None
    unit_price = _to_decimal(raw.get("unit_price"))
    if unit_price is not None and unit_price < 0:
        unit_price = None
    total_cost = _to_decimal(raw.get("total_cost"))
    if total_cost is not None and total_cost < 0:
        total_cost = None

    if total_cost is None and quantity is not None and unit_price is not None:
        total_cost = (quantity * unit_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    elif unit_price is None and total_cost is not None and quantity is not None and quantity > 0:
        unit_price = (total_cost / quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    land_area = _to_decimal(raw.get("land_area"))
    if land_area is not None and land_area <= 0:
        land_area = None

    return {
        "farmer_id": None,
        "farmer_name": (raw.get("farmer_name") or "").strip() or None,
        "village": (raw.get("village") or "").strip() or None,
        "crop_name": (raw.get("crop_name") or "").strip() or None,
        "land_area": float(land_area) if land_area is not None else None,
        "land_unit": land_unit,
        "category": category,
        "item_name": (raw.get("item_name") or category.title()).strip(),
        "quantity": float(quantity) if quantity is not None else None,
        "quantity_unit": (raw.get("quantity_unit") or "").strip().lower() or None,
        "unit_price": float(unit_price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) if unit_price is not None else None,
        "total_cost": float(total_cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) if total_cost is not None else None,
        "expense_date": _safe_iso_date(raw.get("expense_date"), fallback_date),
        "notes": (raw.get("notes") or "").strip() or None,
        "source_text": source_text,
    }


def _normalize_activity_draft(raw: dict, fallback_date: date, source_text: str) -> dict:
    activity_type = str(raw.get("activity_type") or "other").strip().lower()
    if activity_type not in VALID_ACTIVITIES:
        activity_type = "other"
    land_unit = str(raw.get("land_unit") or "acre").strip().lower()
    if land_unit not in VALID_LAND_UNITS:
        land_unit = "acre"

    land_area = _to_decimal(raw.get("land_area"))
    if land_area is not None and land_area <= 0:
        land_area = None
    cost = _to_decimal(raw.get("cost"))
    if cost is None or cost < 0:
        cost = Decimal("0")

    return {
        "farmer_id": None,
        "farmer_name": (raw.get("farmer_name") or "").strip() or None,
        "village": (raw.get("village") or "").strip() or None,
        "crop_name": (raw.get("crop_name") or "General").strip(),
        "land_area": float(land_area) if land_area is not None else None,
        "land_unit": land_unit,
        "activity_type": activity_type,
        "activity_date": _safe_iso_date(raw.get("activity_date"), fallback_date),
        "details": (raw.get("details") or "").strip() or None,
        "cost": float(cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "notes": (raw.get("notes") or "").strip() or None,
        "source_text": source_text,
    }


def _format_currency(value: Decimal | float) -> str:
    return f"₹{Decimal(str(value)):,.2f}"


def _build_draft_prompt_message(language: str, expenses: list[dict], activities: list[dict]) -> str:
    exp_count = len(expenses)
    act_count = len(activities)
    first_item = expenses[0]["item_name"] if expenses else (activities[0]["activity_type"] if activities else "")
    first_total = _format_currency(expenses[0]["total_cost"]) if expenses and expenses[0].get("total_cost") is not None else ""

    if language == "kn":
        detail = f" ({first_item}{f' — {first_total}' if first_total else ''})" if first_item else ""
        return f"ನಾನು {exp_count} ವೆಚ್ಚ ಮತ್ತು {act_count} ಚಟುವಟಿಕೆಯ ವಿವರಗಳನ್ನು ಗುರುತಿಸಿದ್ದೇನೆ{detail}. ಉಳಿಸುವ ಮೊದಲು ದಯವಿಟ್ಟು ಪರಿಶೀಲಿಸಿ ಮತ್ತು ದೃಢೀಕರಿಸಿ."
    if language == "hi":
        detail = f" ({first_item}{f' — {first_total}' if first_total else ''})" if first_item else ""
        return f"मैंने {exp_count} खर्च और {act_count} गतिविधि का विवरण निकाला है{detail}। सहेजने से पहले कृपया विवरण जाँचें और पुष्टि करें।"
    detail = f" ({first_item}{f' — {first_total}' if first_total else ''})" if first_item else ""
    return f"I extracted {exp_count} expense(s) and {act_count} activity record(s){detail}. Please review and confirm before saving."


def _format_query_answer(language: str, query_filter: dict, summary: dict) -> str:
    total = summary["total_expense"]
    exp_count = summary["expense_count"]
    act_count = summary["activity_count"]
    category = query_filter.get("category") or "all"
    cat_label = CATEGORY_LABELS[language].get(category, CATEGORY_LABELS[language]["all"])
    crop = query_filter.get("crop_name")
    date_from = query_filter.get("date_from")
    date_to = query_filter.get("date_to")

    if exp_count == 0 and act_count == 0:
        if language == "kn":
            return f"ಆಯ್ಕೆಮಾಡಿದ ಅವಧಿಯಲ್ಲಿ {cat_label} ಕುರಿತು ಯಾವುದೇ ಉಳಿಸಿದ ದಾಖಲೆಗಳು ಕಂಡುಬಂದಿಲ್ಲ."
        if language == "hi":
            return f"चुनी गई अवधि में {cat_label} से संबंधित कोई सहेजा गया रिकॉर्ड नहीं मिला।"
        return f"No saved records were found for {cat_label} in the selected period."

    parts: list[str] = []
    if exp_count > 0:
        top_items = ", ".join(
            f"{item['item_name']} ({_format_currency(item['total_cost'])})"
            for item in summary["expenses"][:4]
        )
        if language == "kn":
            period_text = f"{date_from} ರಿಂದ {date_to} ರವರೆಗೆ " if date_from and date_to else ""
            crop_text = f"{crop} ಬೆಳೆಗೆ " if crop else ""
            parts.append(f"{period_text}{crop_text}{cat_label} ವೆಚ್ಚ ಒಟ್ಟು {_format_currency(total)} ({exp_count} ದಾಖಲೆಗಳು: {top_items}).")
        elif language == "hi":
            period_text = f"{date_from} से {date_to} तक " if date_from and date_to else ""
            crop_text = f"{crop} फसल के लिए " if crop else ""
            parts.append(f"{period_text}{crop_text}{cat_label} पर कुल खर्च {_format_currency(total)} रहा ({exp_count} रिकॉर्ड: {top_items}).")
        else:
            period_text = f"From {date_from} to {date_to}, " if date_from and date_to else ""
            crop_text = f"for {crop} " if crop else ""
            parts.append(f"{period_text}your total spending {crop_text}on {cat_label} is {_format_currency(total)} across {exp_count} record(s): {top_items}.")

    if act_count > 0:
        recent_acts = ", ".join(
            f"{act['activity_type']} on {act['crop_name']} ({act['date']})"
            for act in summary["activities"][:3]
        )
        if language == "kn":
            parts.append(f"{act_count} ಕ್ಷೇತ್ರ ಚಟುವಟಿಕೆಗಳು ಕಂಡುಬಂದಿವೆ: {recent_acts}.")
        elif language == "hi":
            parts.append(f"{act_count} खेत गतिविधियाँ मिलीं: {recent_acts}.")
        else:
            parts.append(f"Found {act_count} field activity record(s): {recent_acts}.")

    return " ".join(parts)


def build_saved_confirmation(language: str, expenses: list[dict], activities: list[dict]) -> str:
    total = sum((Decimal(str(exp["total_cost"])) for exp in expenses), Decimal("0")) + sum(
        (Decimal(str(act.get("cost") or 0)) for act in activities), Decimal("0")
    )
    exp_count = len(expenses)
    act_count = len(activities)
    first_desc = ""
    if expenses:
        first = expenses[0]
        qty_part = f", {first['quantity']} {first.get('quantity_unit') or ''}".strip() if first.get("quantity") else ""
        first_desc = f"{first['item_name']}{qty_part}".strip(", ")
    elif activities:
        first = activities[0]
        first_desc = f"{first['activity_type']} ({first['crop_name']})"

    if language == "kn":
        return f"{exp_count} ವೆಚ್ಚ ಮತ್ತು {act_count} ಚಟುವಟಿಕೆಯನ್ನು ಉಳಿಸಲಾಗಿದೆ ({first_desc}). ಒಟ್ಟು ಮೊತ್ತ {_format_currency(total)}."
    if language == "hi":
        return f"{exp_count} खर्च और {act_count} गतिविधि सहेजी गई ({first_desc})। कुल राशि {_format_currency(total)}."
    return f"Saved {exp_count} expense(s) and {act_count} activity record(s) ({first_desc}). Total amount {_format_currency(total)}."


async def classify_and_extract(text: str, reference_date: date) -> dict:
    settings = get_settings()
    client = assistant._client()
    month_start = reference_date.replace(day=1)
    if reference_date.month == 12:
        month_end = reference_date.replace(year=reference_date.year + 1, month=1, day=1) - timedelta(days=1)
    else:
        month_end = reference_date.replace(month=reference_date.month + 1, day=1) - timedelta(days=1)

    system_prompt = INTERPRET_PROMPT.format(
        today=reference_date.isoformat(),
        yesterday=(reference_date - timedelta(days=1)).isoformat(),
        month_start=month_start.isoformat(),
        month_end=month_end.isoformat(),
    )
    try:
        response = await client.chat.completions.create(
            model=settings.openai_model,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text},
            ],
            max_tokens=900,
        )
    except APITimeoutError as exc:
        logger.warning("Command interpretation timed out for model=%s", settings.openai_model)
        raise assistant.AssistantTimedOut from exc
    except (AuthenticationError, PermissionDeniedError) as exc:
        logger.error("Command interpretation auth failed: %s", exc)
        raise assistant.AssistantAuthenticationFailed from exc
    except RateLimitError as exc:
        logger.warning("Command interpretation rate limited: %s", exc)
        raise assistant.AssistantRateLimited from exc
    except (APIConnectionError, APIStatusError) as exc:
        logger.error("Command interpretation provider error: %s", exc)
        raise assistant.AssistantUnavailable from exc
    finally:
        await client.close()

    raw_content = ""
    if getattr(response, "choices", None):
        raw_content = (response.choices[0].message.content or "").strip()
    if not raw_content:
        return {"intent": "question", "expenses": [], "activities": [], "query_filter": None}

    try:
        parsed = json.loads(raw_content)
    except json.JSONDecodeError:
        logger.warning("Interpreter returned non-JSON output; falling back to question intent.")
        return {"intent": "question", "expenses": [], "activities": [], "query_filter": None}

    intent = parsed.get("intent")
    if intent not in {"record", "query", "question"}:
        intent = "question"

    return {
        "intent": intent,
        "expenses": parsed.get("expenses") if isinstance(parsed.get("expenses"), list) else [],
        "activities": parsed.get("activities") if isinstance(parsed.get("activities"), list) else [],
        "query_filter": parsed.get("query_filter") if isinstance(parsed.get("query_filter"), dict) else None,
    }


async def process_voice_command(
    language: str,
    history: list[dict[str, str]],
    text: str,
    reference_date: date | None = None,
) -> dict:
    today = reference_date or date.today()
    extracted = await classify_and_extract(text, today)
    intent = extracted["intent"]

    if intent == "record":
        expenses = [_normalize_expense_draft(item, today, text) for item in extracted["expenses"] if isinstance(item, dict)]
        activities = [_normalize_activity_draft(item, today, text) for item in extracted["activities"] if isinstance(item, dict)]
        if expenses or activities:
            return {
                "intent": "record",
                "answer": _build_draft_prompt_message(language, expenses, activities),
                "draft_expenses": expenses,
                "draft_activities": activities,
                "query_summary": None,
            }

    if intent == "query":
        qfilter = dict(extracted["query_filter"] or {})
        summary = repository.query_farming_summary(qfilter)
        return {
            "intent": "query",
            "answer": _format_query_answer(language, qfilter, summary),
            "draft_expenses": [],
            "draft_activities": [],
            "query_summary": {
                "total_expense": float(summary["total_expense"]),
                "expense_count": summary["expense_count"],
                "activity_count": summary["activity_count"],
            },
        }

    answer = await assistant.generate_answer(language, history, text)
    return {
        "intent": "question",
        "answer": answer,
        "draft_expenses": [],
        "draft_activities": [],
        "query_summary": None,
    }
