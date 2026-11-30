from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

LanguageCode = Literal["kn", "hi", "en"]
ExpenseCategory = Literal["fertilizer", "pesticide", "seeds", "labour", "tractor", "irrigation", "other"]
ActivityType = Literal["sowing", "watering", "spraying", "harvesting", "fertilizing", "weeding", "ploughing", "other"]


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=2000)
    language: LanguageCode
    conversation_id: str | None = Field(default=None, min_length=1, max_length=36)

    @field_validator("question", mode="before")
    @classmethod
    def trim_question(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class MessageRecord(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    language: LanguageCode
    content: str
    created_at: datetime


class AskResponse(BaseModel):
    conversation_id: str
    language: LanguageCode
    question: str
    question_message_id: str
    answer: str
    created_at: datetime
    message_id: str


class ConversationSummary(BaseModel):
    id: str
    language: LanguageCode
    created_at: datetime
    updated_at: datetime
    message_count: int
    first_question: str | None


class ConversationListResponse(BaseModel):
    conversations: list[ConversationSummary]


class ConversationDetail(BaseModel):
    id: str
    language: LanguageCode
    created_at: datetime
    updated_at: datetime
    messages: list[MessageRecord]


class FarmerInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farmer_code: str | None = Field(default=None, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    village: str = Field(min_length=1, max_length=120)
    district: str = Field(min_length=1, max_length=120)

    @field_validator("farmer_code", "name", "village", "district", mode="before")
    @classmethod
    def trim_text(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value


class FarmerRecord(FarmerInput):
    id: str
    created_at: datetime
    updated_at: datetime


class FarmerListResponse(BaseModel):
    farmers: list[FarmerRecord]


class FertilizerRecordInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farmer_id: str = Field(min_length=1, max_length=36)
    crop_name: str = Field(min_length=1, max_length=100)
    land_area: Decimal = Field(gt=0, le=1000000, allow_inf_nan=False)
    land_unit: Literal["acre", "hectare"]
    fertilizer_name: str = Field(min_length=1, max_length=120)
    fertilizer_type: str = Field(min_length=1, max_length=80)
    quantity: Decimal = Field(gt=0, le=1000000, allow_inf_nan=False)
    quantity_unit: Literal["kg", "litre", "bag"]
    price_per_unit: Decimal = Field(ge=0, le=10000000, allow_inf_nan=False)
    application_date: date
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("crop_name", "fertilizer_name", "fertilizer_type", "notes", mode="before")
    @classmethod
    def trim_record_text(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("price_per_unit")
    @classmethod
    def price_has_at_most_two_decimal_places(cls, value: Decimal) -> Decimal:
        if value.quantize(Decimal("0.01")) != value:
            raise ValueError("price_per_unit must have no more than two decimal places")
        return value


class FertilizerRecord(FertilizerRecordInput):
    id: str
    farmer_code: str | None
    farmer_name: str
    village: str
    district: str
    total_expense: Decimal
    created_at: datetime
    updated_at: datetime


class FertilizerRecordListResponse(BaseModel):
    records: list[FertilizerRecord]


class FertilizerRecordResponse(BaseModel):
    record: FertilizerRecord


class FarmerResponse(BaseModel):
    farmer: FarmerRecord


class UsageGroup(BaseModel):
    record_count: int
    total_expense: Decimal
    quantity_by_unit: dict[str, Decimal]


class FertilizerUsageGroup(UsageGroup):
    fertilizer_name: str


class CropUsageGroup(UsageGroup):
    crop_name: str


class VillageUsageGroup(UsageGroup):
    village: str


class MonthlyExpense(BaseModel):
    month: str
    total_expense: Decimal


class FertilizerReport(BaseModel):
    total_farmers: int
    total_records: int
    total_expense: Decimal
    average_expense_per_farmer: Decimal
    total_quantity_by_unit: dict[str, Decimal]
    most_used_fertilizers: list[FertilizerUsageGroup]
    usage_by_crop: list[CropUsageGroup]
    village_summary: list[VillageUsageGroup]
    monthly_expense: list[MonthlyExpense]


def _trim_optional_str(value: object) -> object:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


def _check_max_two_decimals(value: Decimal | None, field_name: str) -> Decimal | None:
    if value is not None and value.quantize(Decimal("0.01")) != value:
        raise ValueError(f"{field_name} must have no more than two decimal places")
    return value


class FarmingExpenseInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farmer_id: str | None = Field(default=None, max_length=36)
    farmer_name: str | None = Field(default=None, max_length=120)
    village: str | None = Field(default=None, max_length=120)
    crop_name: str | None = Field(default=None, max_length=100)
    land_area: Decimal | None = Field(default=None, gt=0, le=1000000, allow_inf_nan=False)
    land_unit: Literal["acre", "hectare"] = "acre"
    category: ExpenseCategory
    item_name: str = Field(min_length=1, max_length=120)
    quantity: Decimal | None = Field(default=None, gt=0, le=1000000, allow_inf_nan=False)
    quantity_unit: str | None = Field(default=None, max_length=40)
    unit_price: Decimal | None = Field(default=None, ge=0, le=10000000, allow_inf_nan=False)
    total_cost: Decimal | None = Field(default=None, ge=0, le=100000000, allow_inf_nan=False)
    expense_date: date
    notes: str | None = Field(default=None, max_length=1000)
    source_text: str | None = Field(default=None, max_length=2000)

    @field_validator(
        "farmer_id",
        "farmer_name",
        "village",
        "crop_name",
        "item_name",
        "quantity_unit",
        "notes",
        "source_text",
        mode="before",
    )
    @classmethod
    def clean_strings(cls, value: object) -> object:
        return _trim_optional_str(value)

    @field_validator("unit_price")
    @classmethod
    def validate_unit_price(cls, value: Decimal | None) -> Decimal | None:
        return _check_max_two_decimals(value, "unit_price")

    @field_validator("total_cost")
    @classmethod
    def validate_total_cost(cls, value: Decimal | None) -> Decimal | None:
        return _check_max_two_decimals(value, "total_cost")

    @model_validator(mode="after")
    def require_cost_or_price_and_quantity(self) -> "FarmingExpenseInput":
        if self.total_cost is None and (self.quantity is None or self.unit_price is None):
            raise ValueError("Provide total_cost or both quantity and unit_price.")
        return self


class FarmingExpenseRecord(BaseModel):
    id: str
    farmer_id: str | None
    farmer_name: str | None
    village: str | None
    crop_name: str | None
    land_area: Decimal | None
    land_unit: Literal["acre", "hectare"]
    category: ExpenseCategory
    item_name: str
    quantity: Decimal | None
    quantity_unit: str | None
    unit_price: Decimal | None
    total_cost: Decimal
    expense_date: date
    notes: str | None
    source_text: str | None
    created_at: datetime
    updated_at: datetime


class FarmingExpenseResponse(BaseModel):
    expense: FarmingExpenseRecord


class FarmingExpenseListResponse(BaseModel):
    expenses: list[FarmingExpenseRecord]


class FieldActivityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farmer_id: str | None = Field(default=None, max_length=36)
    farmer_name: str | None = Field(default=None, max_length=120)
    village: str | None = Field(default=None, max_length=120)
    crop_name: str = Field(min_length=1, max_length=100)
    land_area: Decimal | None = Field(default=None, gt=0, le=1000000, allow_inf_nan=False)
    land_unit: Literal["acre", "hectare"] = "acre"
    activity_type: ActivityType
    activity_date: date
    details: str | None = Field(default=None, max_length=500)
    cost: Decimal = Field(default=Decimal("0"), ge=0, le=100000000, allow_inf_nan=False)
    notes: str | None = Field(default=None, max_length=1000)
    source_text: str | None = Field(default=None, max_length=2000)

    @field_validator(
        "farmer_id",
        "farmer_name",
        "village",
        "crop_name",
        "details",
        "notes",
        "source_text",
        mode="before",
    )
    @classmethod
    def clean_activity_strings(cls, value: object) -> object:
        return _trim_optional_str(value)

    @field_validator("cost")
    @classmethod
    def validate_cost(cls, value: Decimal) -> Decimal:
        result = _check_max_two_decimals(value, "cost")
        return result if result is not None else Decimal("0")


class FieldActivityRecord(BaseModel):
    id: str
    farmer_id: str | None
    farmer_name: str | None
    village: str | None
    crop_name: str
    land_area: Decimal | None
    land_unit: Literal["acre", "hectare"]
    activity_type: ActivityType
    activity_date: date
    details: str | None
    cost: Decimal
    notes: str | None
    source_text: str | None
    created_at: datetime
    updated_at: datetime


class FieldActivityResponse(BaseModel):
    activity: FieldActivityRecord


class FieldActivityListResponse(BaseModel):
    activities: list[FieldActivityRecord]


class BatchSaveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: LanguageCode = "en"
    expenses: list[FarmingExpenseInput] = Field(default_factory=list, max_length=20)
    activities: list[FieldActivityInput] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def require_at_least_one_record(self) -> "BatchSaveRequest":
        if not self.expenses and not self.activities:
            raise ValueError("Provide at least one expense or field activity to save.")
        return self


class BatchSaveResponse(BaseModel):
    expenses: list[FarmingExpenseRecord]
    activities: list[FieldActivityRecord]
    total_saved_amount: Decimal
    confirmation_text: str


class VoiceCommandRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=2000)
    language: LanguageCode
    conversation_id: str | None = Field(default=None, min_length=1, max_length=36)
    local_date: date | None = None

    @field_validator("text", mode="before")
    @classmethod
    def trim_command_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class VoiceCommandResponse(BaseModel):
    intent: Literal["question", "record", "query"]
    conversation_id: str
    language: LanguageCode
    question: str
    question_message_id: str
    answer: str
    created_at: datetime
    message_id: str
    draft_expenses: list[dict[str, Any]] = Field(default_factory=list)
    draft_activities: list[dict[str, Any]] = Field(default_factory=list)
    query_summary: dict[str, Any] | None = None


class CategoryExpenseSummary(BaseModel):
    category: ExpenseCategory
    total_expense: Decimal


class CropExpenseSummary(BaseModel):
    crop_name: str
    record_count: int
    total_expense: Decimal


class MonthlyExpenseSummary(BaseModel):
    month: str
    record_count: int
    total_expense: Decimal


class FarmingReport(BaseModel):
    total_farmers: int
    total_expense_records: int
    total_activity_records: int
    total_farming_investment: Decimal
    fertilizer_expenses: Decimal
    pesticide_expenses: Decimal
    labour_expenses: Decimal
    other_field_expenses: Decimal
    total_land_acres: Decimal
    total_investment_per_acre: Decimal | None
    category_breakdown: list[CategoryExpenseSummary]
    crop_wise_expenses: list[CropExpenseSummary]
    monthly_expense_reports: list[MonthlyExpenseSummary]

