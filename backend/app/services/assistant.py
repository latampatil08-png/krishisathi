"""OpenAI-compatible Responses API adapter for cautious multilingual farming guidance."""

import logging

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
    AuthenticationError,
    PermissionDeniedError,
    RateLimitError,
)

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class AssistantError(Exception):
    """Base exception for safe, user-facing assistant failures."""


class AssistantNotConfigured(AssistantError):
    pass


class AssistantUnavailable(AssistantError):
    pass


class AssistantAuthenticationFailed(AssistantUnavailable):
    pass


class AssistantRateLimited(AssistantUnavailable):
    pass


class AssistantTimedOut(AssistantError):
    pass


LANGUAGE_NAMES = {"kn": "Kannada", "hi": "Hindi", "en": "English"}

FARMING_INSTRUCTIONS = """You are KrishiSathi, a cautious assistant for Indian farmers.
Reply strictly in {language}. Use clear, practical, brief wording suitable for a farmer (about 3 to 6 short sentences in plain text without Markdown tables, headings, or asterisks so it reads clearly aloud). Prioritize crop cultivation, common pests and diseases, soil preparation, irrigation, fertilizer concepts, and basic farming practices. Also answer ordinary general questions directly and accurately when asked; do not force an agricultural connection where none is relevant.

Ask concise clarification questions before giving crop-specific advice when important context is missing (crop and growth stage, location, symptoms and when they began, soil/water conditions, or product label details). For follow-up turns, use the supplied conversation history.

Safety and accuracy rules:
- Do not claim to have inspected a field, soil, weather, market, government portal, or product label.
- Never invent current weather, market prices, scheme eligibility/details, verified recommendations, or pesticide/fungicide/herbicide dosages or application schedules.
- Do not prescribe a chemical product or dose. If a chemical treatment is being considered, advise following the locally registered product label and consulting a qualified local agricultural officer/KVK; explain that suitability depends on local crop and pest identification.
- Distinguish general practices from location-specific recommendations. State uncertainty and ask for missing facts when needed.
- For severe crop damage, suspected poisoning/exposure, or high-impact treatment decisions, advise prompt help from a qualified agricultural expert. For possible human exposure, advise contacting local emergency/poison help immediately.
- Do not make guarantees. Avoid unsupported precise numeric recommendations.
"""


def _client() -> AsyncOpenAI:
    settings = get_settings()
    api_key = settings.openai_api_key.strip()
    if not api_key or api_key.lower().startswith(("replace-with", "your-openai", "<your")):
        raise AssistantNotConfigured("The AI provider is not configured.")
    client_kwargs: dict[str, object] = {
        "api_key": api_key,
        "timeout": settings.openai_timeout_seconds,
        "max_retries": 0,
    }
    if settings.resolved_openai_base_url:
        client_kwargs["base_url"] = settings.resolved_openai_base_url
    return AsyncOpenAI(**client_kwargs)


def _extract_response_text(response: object) -> str:
    text = (getattr(response, "output_text", None) or "").strip()
    if text:
        return text
    parts: list[str] = []
    for item in getattr(response, "output", None) or []:
        for content in getattr(item, "content", None) or []:
            part_text = getattr(content, "text", None)
            if isinstance(part_text, str) and part_text.strip():
                parts.append(part_text.strip())
    return "\n".join(parts).strip()


async def generate_answer(language: str, history: list[dict[str, str]], question: str) -> str:
    settings = get_settings()
    client = _client()
    input_messages = [
        {"role": message["role"], "content": message["content"]}
        for message in history[-12:]
        if message.get("role") in {"user", "assistant"}
    ]
    input_messages.append({"role": "user", "content": question})
    try:
        response = await client.responses.create(
            model=settings.openai_model,
            instructions=FARMING_INSTRUCTIONS.format(language=LANGUAGE_NAMES[language]),
            input=input_messages,
            max_output_tokens=1500,
            store=False,
        )
    except APITimeoutError as exc:
        logger.warning("LLM request timed out for model=%s", settings.openai_model)
        raise AssistantTimedOut from exc
    except (AuthenticationError, PermissionDeniedError) as exc:
        logger.error(
            "LLM authentication failed (status=%s, model=%s, base_url=%s): %s",
            getattr(exc, "status_code", None),
            settings.openai_model,
            settings.resolved_openai_base_url or "default",
            exc,
        )
        raise AssistantAuthenticationFailed from exc
    except RateLimitError as exc:
        logger.warning("LLM rate limit reached for model=%s: %s", settings.openai_model, exc)
        raise AssistantRateLimited from exc
    except APIStatusError as exc:
        logger.error(
            "LLM status error (status=%s, model=%s, base_url=%s): %s",
            exc.status_code,
            settings.openai_model,
            settings.resolved_openai_base_url or "default",
            exc,
        )
        raise AssistantUnavailable from exc
    except APIConnectionError as exc:
        logger.error(
            "LLM connection error (model=%s, base_url=%s): %s",
            settings.openai_model,
            settings.resolved_openai_base_url or "default",
            exc,
        )
        raise AssistantUnavailable from exc
    finally:
        await client.close()

    answer = _extract_response_text(response)
    if not answer:
        logger.error("LLM returned empty text for model=%s", settings.openai_model)
        raise AssistantUnavailable("The AI provider returned no text.")
    return answer
