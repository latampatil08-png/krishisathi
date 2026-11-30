from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import sqlite3
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, Response, status

from app.db import repository
from app.schemas import (
    AskRequest, AskResponse, BatchSaveRequest, BatchSaveResponse,
    ConversationDetail, ConversationListResponse,
    FarmerInput, FarmerListResponse, FarmerResponse,
    FarmingExpenseInput, FarmingExpenseListResponse, FarmingExpenseResponse, FarmingReport,
    FertilizerRecordInput, FertilizerRecordListResponse, FertilizerRecordResponse, FertilizerReport,
    FieldActivityInput, FieldActivityListResponse, FieldActivityResponse,
    VoiceCommandRequest, VoiceCommandResponse,
)
from app.services import assistant
from app.services import transcription
from app.services import voice_records

router = APIRouter()


def _record_values(record: FertilizerRecordInput) -> dict:
    values = record.model_dump()
    price = record.price_per_unit.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total = (record.quantity * price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    values["price_per_unit_paise"] = int(price * 100)
    values["total_expense_paise"] = int(total * 100)
    values["application_date"] = record.application_date.isoformat()
    return values


@router.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/ask", response_model=AskResponse, tags=["assistant"])
async def ask_question(request: AskRequest) -> AskResponse:
    conversation_id = request.conversation_id or str(uuid4())
    history: list[dict[str, str]] = []
    if request.conversation_id:
        conversation = repository.get_conversation(conversation_id)
        if conversation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "conversation_not_found", "message": "Conversation was not found."},
            )
        history = [
            {"role": message["role"], "content": message["content"]}
            for message in conversation["messages"]
        ]

    try:
        answer = await assistant.generate_answer(request.language, history, request.question)
    except assistant.AssistantNotConfigured as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "ai_not_configured", "message": "The AI service is not configured. Add OPENAI_API_KEY to backend/.env."},
        ) from exc
    except assistant.AssistantTimedOut as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={"code": "ai_timeout", "message": "The assistant took too long to respond. Please try again."},
        ) from exc
    except assistant.AssistantAuthenticationFailed as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "ai_auth_failed", "message": "AI provider authentication failed. Check OPENAI_API_KEY and OPENAI_BASE_URL in backend/.env."},
        ) from exc
    except assistant.AssistantRateLimited as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "ai_rate_limited", "message": "The AI service is busy right now. Please wait a moment and try again."},
        ) from exc
    except assistant.AssistantUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "ai_unavailable", "message": "The assistant is temporarily unavailable. Please try again."},
        ) from exc

    saved = repository.save_exchange(conversation_id, request.language, request.question, answer)
    question_message, answer_message = saved["messages"][-2:]
    return AskResponse(
        conversation_id=conversation_id,
        language=request.language,
        question=question_message["content"],
        question_message_id=question_message["id"],
        answer=answer_message["content"],
        created_at=answer_message["created_at"],
        message_id=answer_message["id"],
    )


@router.post("/transcribe", tags=["voice"])
async def transcribe_question(
    audio: UploadFile = File(...),
    language: str = Form(...),
) -> dict[str, str]:
    if language not in {"en", "hi", "kn"}:
        raise HTTPException(status_code=422, detail={"code": "unsupported_language", "message": "Choose English, Hindi, or Kannada."})
    content_type = (audio.content_type or "").split(";")[0].lower()
    allowed_types = {"audio/webm", "audio/ogg", "audio/mp4", "audio/wav", "audio/mpeg", "audio/mp3", "audio/x-wav"}
    if content_type not in allowed_types:
        raise HTTPException(status_code=415, detail={"code": "unsupported_audio", "message": "Use a browser-supported WebM, Ogg, MP4, or WAV recording."})
    content = await audio.read(20 * 1024 * 1024 + 1)
    if not content:
        raise HTTPException(status_code=422, detail={"code": "empty_audio", "message": "No audio was recorded. Please try again."})
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(status_code=413, detail={"code": "audio_too_large", "message": "The recording is too long. Keep it under 20 MB."})
    try:
        text = await transcription.transcribe_audio(content, audio.filename or "question.webm", content_type, language)
    except assistant.AssistantNotConfigured as exc:
        raise HTTPException(status_code=503, detail={"code": "ai_not_configured", "message": "Voice transcription is not configured. Add OPENAI_API_KEY to backend/.env."}) from exc
    except assistant.AssistantTimedOut as exc:
        raise HTTPException(status_code=504, detail={"code": "transcription_timeout", "message": "Speech recognition took too long. Please try again."}) from exc
    except assistant.AssistantUnavailable as exc:
        raise HTTPException(status_code=502, detail={"code": "transcription_unavailable", "message": "Speech recognition is temporarily unavailable. Please try typing your question."}) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"code": "unclear_speech", "message": "No clear speech was recognized. Record again or type your question."}) from exc
    return {"text": text, "language": language}


@router.get("/farmers", response_model=FarmerListResponse, tags=["farmers"])
def get_farmers(search: str = Query(default="", max_length=120), limit: int = Query(default=200, ge=1, le=500)) -> FarmerListResponse:
    return FarmerListResponse(farmers=repository.list_farmers(search, limit))


@router.post("/farmers", response_model=FarmerResponse, status_code=201, tags=["farmers"])
def add_farmer(request: FarmerInput) -> FarmerResponse:
    try:
        return FarmerResponse(farmer=repository.create_farmer(**request.model_dump()))
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail={"code": "farmer_code_exists", "message": "That farmer ID is already registered."}) from exc


@router.get("/farmers/{farmer_id}", response_model=FarmerResponse, tags=["farmers"])
def get_farmer(farmer_id: str) -> FarmerResponse:
    farmer = repository.get_farmer(farmer_id)
    if farmer is None:
        raise HTTPException(status_code=404, detail={"code": "farmer_not_found", "message": "Farmer was not found."})
    return FarmerResponse(farmer=farmer)


@router.put("/farmers/{farmer_id}", response_model=FarmerResponse, tags=["farmers"])
def edit_farmer(farmer_id: str, request: FarmerInput) -> FarmerResponse:
    try:
        farmer = repository.update_farmer(farmer_id, **request.model_dump())
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail={"code": "farmer_code_exists", "message": "That farmer ID is already registered."}) from exc
    if farmer is None:
        raise HTTPException(status_code=404, detail={"code": "farmer_not_found", "message": "Farmer was not found."})
    return FarmerResponse(farmer=farmer)


@router.delete("/farmers/{farmer_id}", status_code=204, tags=["farmers"])
def remove_farmer(farmer_id: str) -> Response:
    try:
        deleted = repository.delete_farmer(farmer_id)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail={"code": "farmer_has_records", "message": "Delete or reassign this farmer’s fertilizer records first."}) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail={"code": "farmer_not_found", "message": "Farmer was not found."})
    return Response(status_code=204)


@router.get("/fertilizer-records", response_model=FertilizerRecordListResponse, tags=["fertilizer"])
def get_fertilizer_records(
    farmer_id: str | None = None,
    crop: str | None = Query(default=None, max_length=100),
    fertilizer: str | None = Query(default=None, max_length=120),
    village: str | None = Query(default=None, max_length=120),
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = Query(default=200, ge=1, le=500),
) -> FertilizerRecordListResponse:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail={"code": "invalid_date_range", "message": "Start date must be on or before end date."})
    filters = {"farmer_id": farmer_id, "crop": crop, "fertilizer": fertilizer, "village": village,
               "date_from": date_from.isoformat() if date_from else None,
               "date_to": date_to.isoformat() if date_to else None}
    return FertilizerRecordListResponse(records=repository.list_fertilizer_records(filters, limit))


@router.post("/fertilizer-records", response_model=FertilizerRecordResponse, status_code=201, tags=["fertilizer"])
def add_fertilizer_record(request: FertilizerRecordInput) -> FertilizerRecordResponse:
    if repository.get_farmer(request.farmer_id) is None:
        raise HTTPException(status_code=404, detail={"code": "farmer_not_found", "message": "Register or select a farmer first."})
    return FertilizerRecordResponse(record=repository.create_fertilizer_record(_record_values(request)))


@router.get("/fertilizer-records/{record_id}", response_model=FertilizerRecordResponse, tags=["fertilizer"])
def get_fertilizer_record(record_id: str) -> FertilizerRecordResponse:
    record = repository.get_fertilizer_record(record_id)
    if record is None:
        raise HTTPException(status_code=404, detail={"code": "record_not_found", "message": "Fertilizer record was not found."})
    return FertilizerRecordResponse(record=record)


@router.put("/fertilizer-records/{record_id}", response_model=FertilizerRecordResponse, tags=["fertilizer"])
def edit_fertilizer_record(record_id: str, request: FertilizerRecordInput) -> FertilizerRecordResponse:
    if repository.get_farmer(request.farmer_id) is None:
        raise HTTPException(status_code=404, detail={"code": "farmer_not_found", "message": "Register or select a farmer first."})
    record = repository.update_fertilizer_record(record_id, _record_values(request))
    if record is None:
        raise HTTPException(status_code=404, detail={"code": "record_not_found", "message": "Fertilizer record was not found."})
    return FertilizerRecordResponse(record=record)


@router.delete("/fertilizer-records/{record_id}", status_code=204, tags=["fertilizer"])
def remove_fertilizer_record(record_id: str) -> Response:
    if not repository.delete_fertilizer_record(record_id):
        raise HTTPException(status_code=404, detail={"code": "record_not_found", "message": "Fertilizer record was not found."})
    return Response(status_code=204)


@router.get("/reports/fertilizer", response_model=FertilizerReport, tags=["reports"])
def get_fertilizer_report() -> FertilizerReport:
    return FertilizerReport(**repository.fertilizer_report())


@router.get("/conversations", response_model=ConversationListResponse, tags=["conversations"])
def get_conversations(limit: int = Query(default=50, ge=1, le=100)) -> ConversationListResponse:
    return ConversationListResponse(conversations=repository.list_conversations(limit))


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail, tags=["conversations"])
def get_conversation(conversation_id: str) -> ConversationDetail:
    conversation = repository.get_conversation(conversation_id)
    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "conversation_not_found", "message": "Conversation was not found."},
        )
    return ConversationDetail(**conversation)


def _expense_values(expense: FarmingExpenseInput) -> dict:
    values = expense.model_dump()
    if expense.unit_price is not None:
        price = expense.unit_price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        values["unit_price_paise"] = int(price * 100)
    else:
        values["unit_price_paise"] = None

    if expense.total_cost is not None:
        total = expense.total_cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    elif expense.quantity is not None and expense.unit_price is not None:
        total = (expense.quantity * expense.unit_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    else:
        raise HTTPException(status_code=422, detail={"code": "invalid_amount", "message": "Provide total cost or quantity and unit price."})

    values["total_cost_paise"] = int(total * 100)
    values["expense_date"] = expense.expense_date.isoformat()
    return values


def _activity_values(activity: FieldActivityInput) -> dict:
    values = activity.model_dump()
    cost = activity.cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    values["cost_paise"] = int(cost * 100)
    values["activity_date"] = activity.activity_date.isoformat()
    return values


@router.post("/assistant/command", response_model=VoiceCommandResponse, tags=["assistant"])
async def handle_voice_command(request: VoiceCommandRequest) -> VoiceCommandResponse:
    conversation_id = request.conversation_id or str(uuid4())
    history: list[dict[str, str]] = []
    if request.conversation_id:
        conversation = repository.get_conversation(conversation_id)
        if conversation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "conversation_not_found", "message": "Conversation was not found."},
            )
        history = [
            {"role": message["role"], "content": message["content"]}
            for message in conversation["messages"]
        ]

    try:
        result = await voice_records.process_voice_command(
            request.language,
            history,
            request.text,
            request.local_date,
        )
    except assistant.AssistantNotConfigured as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "ai_not_configured", "message": "The AI service is not configured. Add OPENAI_API_KEY to backend/.env."},
        ) from exc
    except assistant.AssistantTimedOut as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={"code": "ai_timeout", "message": "The assistant took too long to respond. Please try again."},
        ) from exc
    except assistant.AssistantAuthenticationFailed as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "ai_auth_failed", "message": "AI provider authentication failed. Check OPENAI_API_KEY and OPENAI_BASE_URL in backend/.env."},
        ) from exc
    except assistant.AssistantRateLimited as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "ai_rate_limited", "message": "The AI service is busy right now. Please wait a moment and try again."},
        ) from exc
    except assistant.AssistantUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "ai_unavailable", "message": "The assistant is temporarily unavailable. Please try again."},
        ) from exc

    saved = repository.save_exchange(conversation_id, request.language, request.text, result["answer"])
    question_message, answer_message = saved["messages"][-2:]
    return VoiceCommandResponse(
        intent=result["intent"],
        conversation_id=conversation_id,
        language=request.language,
        question=question_message["content"],
        question_message_id=question_message["id"],
        answer=answer_message["content"],
        created_at=answer_message["created_at"],
        message_id=answer_message["id"],
        draft_expenses=result["draft_expenses"],
        draft_activities=result["draft_activities"],
        query_summary=result["query_summary"],
    )


@router.get("/expenses", response_model=FarmingExpenseListResponse, tags=["expenses"])
def get_expenses(
    category: str | None = Query(default=None, max_length=40),
    crop: str | None = Query(default=None, max_length=100),
    village: str | None = Query(default=None, max_length=120),
    farmer: str | None = Query(default=None, max_length=120),
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = Query(default=200, ge=1, le=500),
) -> FarmingExpenseListResponse:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail={"code": "invalid_date_range", "message": "Start date must be on or before end date."})
    filters = {
        "category": category,
        "crop": crop,
        "village": village,
        "farmer": farmer,
        "date_from": date_from.isoformat() if date_from else None,
        "date_to": date_to.isoformat() if date_to else None,
    }
    return FarmingExpenseListResponse(expenses=repository.list_farming_expenses(filters, limit))


@router.post("/expenses", response_model=FarmingExpenseResponse, status_code=201, tags=["expenses"])
def add_expense(request: FarmingExpenseInput) -> FarmingExpenseResponse:
    return FarmingExpenseResponse(expense=repository.create_farming_expense(_expense_values(request)))


@router.put("/expenses/{expense_id}", response_model=FarmingExpenseResponse, tags=["expenses"])
def edit_expense(expense_id: str, request: FarmingExpenseInput) -> FarmingExpenseResponse:
    updated = repository.update_farming_expense(expense_id, _expense_values(request))
    if updated is None:
        raise HTTPException(status_code=404, detail={"code": "expense_not_found", "message": "Expense record was not found."})
    return FarmingExpenseResponse(expense=updated)


@router.delete("/expenses/{expense_id}", status_code=204, tags=["expenses"])
def remove_expense(expense_id: str) -> Response:
    if not repository.delete_farming_expense(expense_id):
        raise HTTPException(status_code=404, detail={"code": "expense_not_found", "message": "Expense record was not found."})
    return Response(status_code=204)


@router.get("/activities", response_model=FieldActivityListResponse, tags=["activities"])
def get_activities(
    activity_type: str | None = Query(default=None, max_length=40),
    crop: str | None = Query(default=None, max_length=100),
    village: str | None = Query(default=None, max_length=120),
    farmer: str | None = Query(default=None, max_length=120),
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = Query(default=200, ge=1, le=500),
) -> FieldActivityListResponse:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail={"code": "invalid_date_range", "message": "Start date must be on or before end date."})
    filters = {
        "activity_type": activity_type,
        "crop": crop,
        "village": village,
        "farmer": farmer,
        "date_from": date_from.isoformat() if date_from else None,
        "date_to": date_to.isoformat() if date_to else None,
    }
    return FieldActivityListResponse(activities=repository.list_field_activities(filters, limit))


@router.post("/activities", response_model=FieldActivityResponse, status_code=201, tags=["activities"])
def add_activity(request: FieldActivityInput) -> FieldActivityResponse:
    return FieldActivityResponse(activity=repository.create_field_activity(_activity_values(request)))


@router.put("/activities/{activity_id}", response_model=FieldActivityResponse, tags=["activities"])
def edit_activity(activity_id: str, request: FieldActivityInput) -> FieldActivityResponse:
    updated = repository.update_field_activity(activity_id, _activity_values(request))
    if updated is None:
        raise HTTPException(status_code=404, detail={"code": "activity_not_found", "message": "Field activity record was not found."})
    return FieldActivityResponse(activity=updated)


@router.delete("/activities/{activity_id}", status_code=204, tags=["activities"])
def remove_activity(activity_id: str) -> Response:
    if not repository.delete_field_activity(activity_id):
        raise HTTPException(status_code=404, detail={"code": "activity_not_found", "message": "Field activity record was not found."})
    return Response(status_code=204)


@router.post("/records/batch", response_model=BatchSaveResponse, status_code=201, tags=["records"])
def save_records_batch(request: BatchSaveRequest) -> BatchSaveResponse:
    expenses_payload = [_expense_values(item) for item in request.expenses]
    activities_payload = [_activity_values(item) for item in request.activities]
    saved_expenses, saved_activities = repository.create_records_batch(expenses_payload, activities_payload)
    total_saved = sum((Decimal(str(item["total_cost"])) for item in saved_expenses), Decimal("0")) + sum(
        (Decimal(str(item["cost"])) for item in saved_activities), Decimal("0")
    )
    confirmation_text = voice_records.build_saved_confirmation(request.language, saved_expenses, saved_activities)
    return BatchSaveResponse(
        expenses=saved_expenses,
        activities=saved_activities,
        total_saved_amount=total_saved,
        confirmation_text=confirmation_text,
    )


@router.get("/reports/farming", response_model=FarmingReport, tags=["reports"])
def get_farming_report() -> FarmingReport:
    return FarmingReport(**repository.farming_report())
