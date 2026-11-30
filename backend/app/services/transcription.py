"""Short audio transcription via the configured OpenAI-compatible audio API."""

import logging

from openai import APIConnectionError, APIStatusError, APITimeoutError

from app.core.config import get_settings
from app.services.assistant import AssistantNotConfigured, AssistantTimedOut, AssistantUnavailable, _client

logger = logging.getLogger(__name__)

LANGUAGES = {"kn": "kn", "hi": "hi", "en": "en"}


async def transcribe_audio(audio: bytes, filename: str, content_type: str, language: str) -> str:
    settings = get_settings()
    client = _client()
    try:
        result = await client.audio.transcriptions.create(
            file=(filename, audio, content_type),
            model=settings.openai_transcription_model,
            language=LANGUAGES[language],
        )
    except APITimeoutError as exc:
        logger.warning("Audio transcription timed out for model=%s", settings.openai_transcription_model)
        raise AssistantTimedOut from exc
    except (APIConnectionError, APIStatusError) as exc:
        logger.error("Audio transcription error for model=%s: %s", settings.openai_transcription_model, exc)
        raise AssistantUnavailable from exc
    finally:
        await client.close()
    text = (result.text or "").strip()
    if not text:
        raise ValueError("No clear speech was found in the recording.")
    return text
