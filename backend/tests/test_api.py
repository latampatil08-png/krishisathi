from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from types import SimpleNamespace

from app.core.config import get_settings
from app.main import app
from app.services import assistant
from app.services import transcription
from app.services import voice_records


@pytest.fixture
def client(monkeypatch) -> Iterator[TestClient]:
    database_path = Path.cwd() / f"test-{uuid4()}.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{database_path}")
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-key")
    get_settings.cache_clear()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()
    database_path.unlink(missing_ok=True)


@pytest.mark.parametrize("language", ["en", "kn", "hi"])
def test_ask_returns_language_specific_provider_text_and_saves_exchange(client, monkeypatch, language):
    async def fake_answer(selected_language, history, question):
        assert selected_language == language
        assert question == "My crop leaves are yellow"
        assert history == []
        return f"Test provider answer in {language}; please share the crop and growth stage."

    monkeypatch.setattr(assistant, "generate_answer", fake_answer)
    response = client.post("/ask", json={"question": "  My crop leaves are yellow  ", "language": language})

    assert response.status_code == 200
    payload = response.json()
    assert payload["language"] == language
    assert payload["question"] == "My crop leaves are yellow"
    assert "Test provider answer" in payload["answer"]
    assert payload["conversation_id"]
    conversation = client.get(f"/conversations/{payload['conversation_id']}").json()
    assert [message["role"] for message in conversation["messages"]] == ["user", "assistant"]
    assert all(message["language"] == language for message in conversation["messages"])


def test_follow_up_passes_saved_context_to_provider(client, monkeypatch):
    calls = []

    async def fake_answer(language, history, question):
        calls.append((language, history, question))
        return "Test follow-up answer."

    monkeypatch.setattr(assistant, "generate_answer", fake_answer)
    first = client.post("/ask", json={"question": "My tomato leaves have spots", "language": "en"}).json()
    second = client.post("/ask", json={"question": "They are spreading", "language": "en", "conversation_id": first["conversation_id"]})

    assert second.status_code == 200
    assert len(calls[1][1]) == 2
    assert calls[1][1][0] == {"role": "user", "content": "My tomato leaves have spots"}
    assert calls[1][1][1] == {"role": "assistant", "content": "Test follow-up answer."}


def test_conversation_list_detail_and_health(client, monkeypatch):
    async def fake_answer(_language, _history, _question):
        return "Test stored answer."

    monkeypatch.setattr(assistant, "generate_answer", fake_answer)
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/conversations").json() == {"conversations": []}
    result = client.post("/ask", json={"question": "How should I prepare soil?", "language": "en"}).json()
    listing = client.get("/conversations")
    assert listing.status_code == 200
    assert listing.json()["conversations"][0]["id"] == result["conversation_id"]
    assert listing.json()["conversations"][0]["message_count"] == 2
    assert client.get(f"/conversations/{result['conversation_id']}").json()["messages"][1]["content"] == "Test stored answer."


def test_unclear_empty_language_invalid_and_missing_conversation(client, monkeypatch):
    async def unexpected_answer(*_args):
        pytest.fail("Invalid requests must not be sent to the AI provider")

    monkeypatch.setattr(assistant, "generate_answer", unexpected_answer)
    assert client.post("/ask", json={"question": "   ", "language": "en"}).status_code == 422
    assert client.post("/ask", json={"question": "hello", "language": "fr"}).status_code == 422
    assert client.post("/ask", json={"question": "follow-up", "language": "en", "conversation_id": "missing"}).status_code == 404
    assert client.get("/conversations/missing").status_code == 404


@pytest.mark.parametrize(
    ("error", "expected_status", "expected_code"),
    [
        (assistant.AssistantNotConfigured(), 503, "ai_not_configured"),
        (assistant.AssistantAuthenticationFailed(), 502, "ai_auth_failed"),
        (assistant.AssistantRateLimited(), 429, "ai_rate_limited"),
        (assistant.AssistantTimedOut(), 504, "ai_timeout"),
        (assistant.AssistantUnavailable(), 502, "ai_unavailable"),
    ],
)
def test_provider_failures_return_safe_structured_errors(client, monkeypatch, error, expected_status, expected_code):
    async def failed_answer(*_args):
        raise error

    monkeypatch.setattr(assistant, "generate_answer", failed_answer)
    response = client.post("/ask", json={"question": "How can I protect my crop?", "language": "en"})
    assert response.status_code == expected_status
    assert response.json()["detail"]["code"] == expected_code
    assert "test-only-key" not in response.text


def test_groq_key_resolves_groq_base_url_automatically(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "gsk_example_test_key")
    monkeypatch.setenv("OPENAI_BASE_URL", "")
    get_settings.cache_clear()
    assert get_settings().resolved_openai_base_url == "https://api.groq.com/openai/v1"
    monkeypatch.setenv("OPENAI_BASE_URL", "https://custom.example/v1")
    get_settings.cache_clear()
    assert get_settings().resolved_openai_base_url == "https://custom.example/v1"


def test_missing_api_key_fails_without_calling_provider(client, monkeypatch):
    # An environment file may still provide the key after the process env is cleared.
    # Explicitly blank it so this test never reaches the live provider.
    monkeypatch.setenv("OPENAI_API_KEY", "")
    get_settings.cache_clear()
    response = client.post("/ask", json={"question": "What is a cover crop?", "language": "en"})
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "ai_not_configured"


def test_example_placeholder_api_key_is_treated_as_unconfigured(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "replace-with-your-openai-api-key")
    get_settings.cache_clear()
    response = client.post("/ask", json={"question":"What should I check?", "language":"en"})
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "ai_not_configured"


@pytest.mark.parametrize("language,language_name", [("en", "English"), ("kn", "Kannada"), ("hi", "Hindi")])
def test_openai_adapter_uses_selected_language_and_local_context(client, monkeypatch, language, language_name):
    captured = {}

    class FakeResponses:
        async def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(output_text="Mocked provider output for adapter test.")

    class FakeClient:
        def __init__(self, **kwargs):
            captured["client_config"] = kwargs
            self.responses = FakeResponses()

        async def close(self):
            return None

    monkeypatch.setattr(assistant, "AsyncOpenAI", FakeClient)
    answer = client.portal.call(
        assistant.generate_answer,
        language,
        [{"role": "user", "content": "Earlier question"}, {"role": "assistant", "content": "Earlier answer"}],
        "Follow-up question",
    )

    assert answer == "Mocked provider output for adapter test."
    assert language_name in captured["instructions"]
    assert "Ask concise clarification questions" in captured["instructions"]
    assert "Never invent current weather" in captured["instructions"]
    assert captured["input"][-1] == {"role": "user", "content": "Follow-up question"}
    assert captured["input"][0]["content"] == "Earlier question"
    assert captured["store"] is False
    assert captured["client_config"]["timeout"] == 30.0


def test_fertilizer_record_crud_calculation_filters_and_report(client):
    farmer = client.post("/farmers", json={"name":"Lakshmi","farmer_code":"F-1","village":"Hulikere","district":"Mandya"})
    assert farmer.status_code == 201
    farmer_id = farmer.json()["farmer"]["id"]
    payload = {"farmer_id":farmer_id,"crop_name":"Paddy","land_area":2,"land_unit":"acre","fertilizer_name":"Urea","fertilizer_type":"Granular","quantity":3.5,"quantity_unit":"kg","price_per_unit":20,"application_date":"2026-11-12","notes":"Test"}
    created = client.post("/fertilizer-records", json=payload)
    assert created.status_code == 201
    record_id = created.json()["record"]["id"]
    assert float(created.json()["record"]["total_expense"]) == 70
    assert len(client.get("/fertilizer-records?crop=Paddy&village=Huli").json()["records"]) == 1
    report = client.get("/reports/fertilizer").json()
    assert report["total_farmers"] == 1
    assert float(report["total_expense"]) == 70
    assert float(report["total_quantity_by_unit"]["kg"]) == 3.5
    updated = {**payload, "quantity": 4, "price_per_unit": 25}
    assert float(client.put(f"/fertilizer-records/{record_id}", json=updated).json()["record"]["total_expense"]) == 100
    assert client.delete(f"/fertilizer-records/{record_id}").status_code == 204
    assert client.delete(f"/farmers/{farmer_id}").status_code == 204
    assert client.get("/reports/fertilizer").json()["total_records"] == 0


def test_farming_expense_activity_crud_and_dashboard_use_saved_rows(client):
    expense = {
        "farmer_name": "Lakshmi", "village": "Hulikere", "crop_name": "Paddy", "land_area": 2,
        "category": "fertilizer", "item_name": "Urea", "quantity": 3, "quantity_unit": "bag",
        "unit_price": 900, "expense_date": "2026-11-12",
    }
    created = client.post("/expenses", json=expense)
    assert created.status_code == 201
    expense_id = created.json()["expense"]["id"]
    assert float(created.json()["expense"]["total_cost"]) == 2700
    assert float(client.get("/expenses?category=fertilizer").json()["expenses"][0]["total_cost"]) == 2700

    activity = {
        "farmer_name": "Lakshmi", "village": "Hulikere", "crop_name": "Paddy",
        "activity_type": "sowing", "activity_date": "2026-06-01", "cost": 500,
    }
    activity_response = client.post("/activities", json=activity)
    assert activity_response.status_code == 201
    activity_id = activity_response.json()["activity"]["id"]
    assert len(client.get("/activities?activity_type=sowing").json()["activities"]) == 1

    report = client.get("/reports/farming").json()
    assert float(report["total_farming_investment"]) == 3200
    assert float(report["fertilizer_expenses"]) == 2700
    assert float(report["total_investment_per_acre"]) == 1600
    assert float(report["crop_wise_expenses"][0]["total_expense"]) == 3200

    edited_expense = {**expense, "unit_price": 1000}
    assert float(client.put(f"/expenses/{expense_id}", json=edited_expense).json()["expense"]["total_cost"]) == 3000
    assert client.put(f"/activities/{activity_id}", json={**activity, "activity_type": "watering"}).status_code == 200
    assert client.delete(f"/expenses/{expense_id}").status_code == 204
    assert client.delete(f"/activities/{activity_id}").status_code == 204
    assert float(client.get("/reports/farming").json()["total_farming_investment"]) == 0


def test_batch_save_and_voice_query_use_persisted_expenses(client, monkeypatch):
    result = client.post("/records/batch", json={
        "language": "en",
        "expenses": [{"category": "fertilizer", "item_name": "Urea", "quantity": 3, "quantity_unit": "bag",
                      "unit_price": 900, "expense_date": "2026-11-10", "source_text": "Bought urea"}],
    })
    assert result.status_code == 201
    assert float(result.json()["expenses"][0]["total_cost"]) == 2700
    assert "Saved" in result.json()["confirmation_text"]

    async def fake_classify(_text, _date):
        return {"intent": "query", "expenses": [], "activities": [], "query_filter": {
            "domain": "expenses", "category": "fertilizer", "date_from": "2026-11-01", "date_to": "2026-11-30",
        }}

    monkeypatch.setattr(voice_records, "classify_and_extract", fake_classify)
    response = client.post("/assistant/command", json={"text": "How much did I spend on fertilizer this month?", "language": "en", "local_date": "2026-11-30"})
    assert response.status_code == 200
    assert response.json()["intent"] == "query"
    assert "₹2,700.00" in response.json()["answer"]


def test_transcribe_endpoint_validates_and_returns_provider_transcript(client, monkeypatch):
    async def fake_transcribe(audio, filename, content_type, language):
        assert audio == b"audio bytes"
        assert content_type == "audio/webm"
        assert language == "kn"
        return "ಬೆಳೆ ಎಲೆಗಳ ಬಗ್ಗೆ ಪ್ರಶ್ನೆ"

    monkeypatch.setattr(transcription, "transcribe_audio", fake_transcribe)
    response = client.post("/transcribe", data={"language":"kn"}, files={"audio":("question.webm", b"audio bytes", "audio/webm")})
    assert response.status_code == 200
    assert response.json()["text"] == "ಬೆಳೆ ಎಲೆಗಳ ಬಗ್ಗೆ ಪ್ರಶ್ನೆ"
    invalid = client.post("/transcribe", data={"language":"en"}, files={"audio":("question.txt", b"audio", "text/plain")})
    assert invalid.status_code == 415


def test_transcribe_provider_configuration_failure_is_safe(client, monkeypatch):
    async def not_configured(*_args):
        raise assistant.AssistantNotConfigured()

    monkeypatch.setattr(transcription, "transcribe_audio", not_configured)
    response = client.post("/transcribe", data={"language":"en"}, files={"audio":("question.webm", b"audio", "audio/webm")})
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "ai_not_configured"


def test_cors_preflight_allows_record_updates(client):
    response = client.options(
        "/fertilizer-records/record-id",
        headers={
            "Origin":"http://127.0.0.1:5173",
            "Access-Control-Request-Method":"PUT",
            "Access-Control-Request-Headers":"content-type",
        },
    )
    assert response.status_code == 200
    assert "PUT" in response.headers["access-control-allow-methods"]
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
