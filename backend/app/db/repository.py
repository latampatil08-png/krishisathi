"""SQLite persistence for conversations and message exchanges."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Iterator
from urllib.parse import unquote
from uuid import uuid4

from app.core.config import get_settings


def _database_path() -> str:
    url = get_settings().database_url
    prefix = "sqlite:///"
    if not url.startswith(prefix):
        raise RuntimeError("DATABASE_URL must use sqlite:/// for Phase 3.")
    path = unquote(url[len(prefix):])
    if path == ":memory:":
        return path
    db_path = Path(path)
    if not db_path.is_absolute():
        db_path = (Path.cwd() / db_path).resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return str(db_path)


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(_database_path(), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def initialize_database() -> None:
    with _connect() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                language TEXT NOT NULL CHECK (language IN ('kn', 'hi', 'en')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                language TEXT NOT NULL CHECK (language IN ('kn', 'hi', 'en')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_messages_conversation_created
                ON messages(conversation_id, created_at);
            CREATE TABLE IF NOT EXISTS farmers (
                id TEXT PRIMARY KEY,
                farmer_code TEXT UNIQUE,
                name TEXT NOT NULL,
                village TEXT NOT NULL,
                district TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS fertilizer_usage (
                id TEXT PRIMARY KEY,
                farmer_id TEXT NOT NULL REFERENCES farmers(id) ON DELETE RESTRICT,
                crop_name TEXT NOT NULL,
                land_area TEXT NOT NULL,
                land_unit TEXT NOT NULL CHECK (land_unit IN ('acre', 'hectare')),
                fertilizer_name TEXT NOT NULL,
                fertilizer_type TEXT NOT NULL,
                quantity TEXT NOT NULL,
                quantity_unit TEXT NOT NULL CHECK (quantity_unit IN ('kg', 'litre', 'bag')),
                price_per_unit_paise INTEGER NOT NULL CHECK (price_per_unit_paise >= 0),
                total_expense_paise INTEGER NOT NULL CHECK (total_expense_paise >= 0),
                application_date TEXT NOT NULL,
                notes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_fertilizer_farmer_date
                ON fertilizer_usage(farmer_id, application_date);
            CREATE INDEX IF NOT EXISTS idx_fertilizer_crop_name
                ON fertilizer_usage(crop_name, fertilizer_name);
            CREATE TABLE IF NOT EXISTS farming_expenses (
                id TEXT PRIMARY KEY,
                farmer_id TEXT REFERENCES farmers(id) ON DELETE SET NULL,
                farmer_name TEXT,
                village TEXT,
                crop_name TEXT,
                land_area TEXT,
                land_unit TEXT NOT NULL DEFAULT 'acre' CHECK (land_unit IN ('acre', 'hectare')),
                category TEXT NOT NULL CHECK (category IN ('fertilizer', 'pesticide', 'seeds', 'labour', 'tractor', 'irrigation', 'other')),
                item_name TEXT NOT NULL,
                quantity TEXT,
                quantity_unit TEXT,
                unit_price_paise INTEGER CHECK (unit_price_paise >= 0),
                total_cost_paise INTEGER NOT NULL CHECK (total_cost_paise >= 0),
                expense_date TEXT NOT NULL,
                notes TEXT,
                source_text TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_farming_expenses_date
                ON farming_expenses(expense_date, category);
            CREATE INDEX IF NOT EXISTS idx_farming_expenses_crop
                ON farming_expenses(crop_name, category);
            CREATE TABLE IF NOT EXISTS field_activities (
                id TEXT PRIMARY KEY,
                farmer_id TEXT REFERENCES farmers(id) ON DELETE SET NULL,
                farmer_name TEXT,
                village TEXT,
                crop_name TEXT NOT NULL,
                land_area TEXT,
                land_unit TEXT NOT NULL DEFAULT 'acre' CHECK (land_unit IN ('acre', 'hectare')),
                activity_type TEXT NOT NULL CHECK (activity_type IN ('sowing', 'watering', 'spraying', 'harvesting', 'fertilizing', 'weeding', 'ploughing', 'other')),
                activity_date TEXT NOT NULL,
                details TEXT,
                cost_paise INTEGER NOT NULL DEFAULT 0 CHECK (cost_paise >= 0),
                notes TEXT,
                source_text TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_field_activities_date
                ON field_activities(activity_date, activity_type);
            CREATE INDEX IF NOT EXISTS idx_field_activities_crop
                ON field_activities(crop_name, activity_type);
            """
        )


def get_conversation(conversation_id: str) -> dict | None:
    with _connect() as connection:
        conversation = connection.execute(
            "SELECT id, language, created_at, updated_at FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()
        if conversation is None:
            return None
        messages = connection.execute(
            "SELECT id, role, language, content, created_at FROM messages WHERE conversation_id = ? ORDER BY rowid",
            (conversation_id,),
        ).fetchall()
    return {**dict(conversation), "messages": [dict(message) for message in messages]}


def list_conversations(limit: int = 50) -> list[dict]:
    with _connect() as connection:
        rows = connection.execute(
            """SELECT c.id, c.language, c.created_at, c.updated_at,
                      COUNT(m.id) AS message_count,
                      (SELECT content FROM messages WHERE conversation_id = c.id AND role = 'user' ORDER BY rowid LIMIT 1) AS first_question
               FROM conversations c LEFT JOIN messages m ON m.conversation_id = c.id
               GROUP BY c.id ORDER BY c.updated_at DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def save_exchange(conversation_id: str, language: str, question: str, answer: str) -> dict:
    now = _now()
    with _connect() as connection:
        exists = connection.execute("SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        if exists:
            connection.execute(
                "UPDATE conversations SET language = ?, updated_at = ? WHERE id = ?",
                (language, now, conversation_id),
            )
        else:
            connection.execute(
                "INSERT INTO conversations (id, language, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (conversation_id, language, now, now),
            )
        connection.executemany(
            "INSERT INTO messages (id, conversation_id, role, language, content, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (str(uuid4()), conversation_id, "user", language, question, now),
                (str(uuid4()), conversation_id, "assistant", language, answer, _now()),
            ],
        )
    saved = get_conversation(conversation_id)
    if saved is None:
        raise RuntimeError("Saved conversation could not be read back.")
    return saved


def _farmer(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row else None


def create_farmer(name: str, village: str, district: str, farmer_code: str | None = None) -> dict:
    farmer_id = str(uuid4())
    now = _now()
    with _connect() as connection:
        connection.execute(
            "INSERT INTO farmers (id, farmer_code, name, village, district, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (farmer_id, farmer_code, name, village, district, now, now),
        )
    farmer = get_farmer(farmer_id)
    if farmer is None:
        raise RuntimeError("Created farmer could not be read back.")
    return farmer


def list_farmers(search: str = "", limit: int = 200) -> list[dict]:
    term = f"%{search.strip()}%"
    with _connect() as connection:
        rows = connection.execute(
            """SELECT id, farmer_code, name, village, district, created_at, updated_at
               FROM farmers WHERE (? = '%%' OR name LIKE ? COLLATE NOCASE OR farmer_code LIKE ? COLLATE NOCASE OR village LIKE ? COLLATE NOCASE OR district LIKE ? COLLATE NOCASE)
               ORDER BY name COLLATE NOCASE LIMIT ?""",
            (term, term, term, term, term, limit),
        ).fetchall()
    return [dict(row) for row in rows]


def get_farmer(farmer_id: str) -> dict | None:
    with _connect() as connection:
        row = connection.execute(
            "SELECT id, farmer_code, name, village, district, created_at, updated_at FROM farmers WHERE id = ?",
            (farmer_id,),
        ).fetchone()
    return _farmer(row)


def update_farmer(farmer_id: str, name: str, village: str, district: str, farmer_code: str | None) -> dict | None:
    with _connect() as connection:
        cursor = connection.execute(
            "UPDATE farmers SET name = ?, village = ?, district = ?, farmer_code = ?, updated_at = ? WHERE id = ?",
            (name, village, district, farmer_code, _now(), farmer_id),
        )
        if cursor.rowcount == 0:
            return None
    return get_farmer(farmer_id)


def delete_farmer(farmer_id: str) -> bool:
    with _connect() as connection:
        cursor = connection.execute("DELETE FROM farmers WHERE id = ?", (farmer_id,))
    return cursor.rowcount > 0


def _usage_record(row: sqlite3.Row) -> dict:
    result = dict(row)
    result["land_area"] = Decimal(result["land_area"])
    result["quantity"] = Decimal(result["quantity"])
    result["price_per_unit"] = Decimal(result.pop("price_per_unit_paise")) / Decimal(100)
    result["total_expense"] = Decimal(result.pop("total_expense_paise")) / Decimal(100)
    return result


def create_fertilizer_record(record: dict) -> dict:
    record_id = str(uuid4())
    now = _now()
    values = (
        record_id, record["farmer_id"], record["crop_name"], str(record["land_area"]),
        record["land_unit"], record["fertilizer_name"], record["fertilizer_type"],
        str(record["quantity"]), record["quantity_unit"], record["price_per_unit_paise"],
        record["total_expense_paise"], record["application_date"], record.get("notes"), now, now,
    )
    with _connect() as connection:
        connection.execute(
            """INSERT INTO fertilizer_usage
               (id, farmer_id, crop_name, land_area, land_unit, fertilizer_name, fertilizer_type, quantity, quantity_unit, price_per_unit_paise, total_expense_paise, application_date, notes, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            values,
        )
    result = get_fertilizer_record(record_id)
    if result is None:
        raise RuntimeError("Created fertilizer record could not be read back.")
    return result


def get_fertilizer_record(record_id: str) -> dict | None:
    with _connect() as connection:
        row = connection.execute(
            """SELECT u.id, u.farmer_id, f.farmer_code, f.name AS farmer_name, f.village, f.district,
                      u.crop_name, u.land_area, u.land_unit, u.fertilizer_name, u.fertilizer_type,
                      u.quantity, u.quantity_unit, u.price_per_unit_paise, u.total_expense_paise,
                      u.application_date, u.notes, u.created_at, u.updated_at
               FROM fertilizer_usage u JOIN farmers f ON f.id = u.farmer_id WHERE u.id = ?""",
            (record_id,),
        ).fetchone()
    return _usage_record(row) if row else None


def list_fertilizer_records(filters: dict | None = None, limit: int = 200) -> list[dict]:
    filters = filters or {}
    clauses: list[str] = []
    values: list[object] = []
    for key, column in (("farmer_id", "u.farmer_id"), ("crop", "u.crop_name"), ("fertilizer", "u.fertilizer_name"), ("village", "f.village")):
        value = filters.get(key)
        if value:
            clauses.append(f"{column} LIKE ? COLLATE NOCASE")
            values.append(f"%{value.strip()}%")
    if filters.get("date_from"):
        clauses.append("u.application_date >= ?")
        values.append(filters["date_from"])
    if filters.get("date_to"):
        clauses.append("u.application_date <= ?")
        values.append(filters["date_to"])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with _connect() as connection:
        rows = connection.execute(
            f"""SELECT u.id, u.farmer_id, f.farmer_code, f.name AS farmer_name, f.village, f.district,
                       u.crop_name, u.land_area, u.land_unit, u.fertilizer_name, u.fertilizer_type,
                       u.quantity, u.quantity_unit, u.price_per_unit_paise, u.total_expense_paise,
                       u.application_date, u.notes, u.created_at, u.updated_at
                FROM fertilizer_usage u JOIN farmers f ON f.id = u.farmer_id
                {where} ORDER BY u.application_date DESC, u.created_at DESC LIMIT ?""",
            (*values, limit),
        ).fetchall()
    return [_usage_record(row) for row in rows]


def update_fertilizer_record(record_id: str, record: dict) -> dict | None:
    with _connect() as connection:
        cursor = connection.execute(
            """UPDATE fertilizer_usage SET farmer_id = ?, crop_name = ?, land_area = ?, land_unit = ?,
                      fertilizer_name = ?, fertilizer_type = ?, quantity = ?, quantity_unit = ?,
                      price_per_unit_paise = ?, total_expense_paise = ?, application_date = ?, notes = ?, updated_at = ?
               WHERE id = ?""",
            (
                record["farmer_id"], record["crop_name"], str(record["land_area"]), record["land_unit"],
                record["fertilizer_name"], record["fertilizer_type"], str(record["quantity"]),
                record["quantity_unit"], record["price_per_unit_paise"], record["total_expense_paise"],
                record["application_date"], record.get("notes"), _now(), record_id,
            ),
        )
        if cursor.rowcount == 0:
            return None
    return get_fertilizer_record(record_id)


def delete_fertilizer_record(record_id: str) -> bool:
    with _connect() as connection:
        cursor = connection.execute("DELETE FROM fertilizer_usage WHERE id = ?", (record_id,))
    return cursor.rowcount > 0


def fertilizer_report() -> dict:
    with _connect() as connection:
        farmer_count = connection.execute("SELECT COUNT(*) FROM farmers").fetchone()[0]
        rows = connection.execute(
            """SELECT u.quantity, u.quantity_unit, u.fertilizer_name, u.crop_name, u.total_expense_paise,
                      u.application_date, f.village
               FROM fertilizer_usage u JOIN farmers f ON f.id = u.farmer_id"""
        ).fetchall()

    total_expense_paise = 0
    quantity_by_unit: dict[str, Decimal] = {}
    fertilizers: dict[str, dict] = {}
    crops: dict[str, dict] = {}
    villages: dict[str, dict] = {}
    months: dict[str, int] = {}
    for row in rows:
        quantity = Decimal(row["quantity"])
        unit = row["quantity_unit"]
        expense = row["total_expense_paise"]
        name = row["fertilizer_name"]
        crop = row["crop_name"]
        village = row["village"]
        month = row["application_date"][:7]
        total_expense_paise += expense
        quantity_by_unit[unit] = quantity_by_unit.get(unit, Decimal(0)) + quantity
        for groups, key in ((fertilizers, name), (crops, crop), (villages, village)):
            entry = groups.setdefault(key, {"count": 0, "expense_paise": 0, "quantity_by_unit": {}})
            entry["count"] += 1
            entry["expense_paise"] += expense
            entry["quantity_by_unit"][unit] = entry["quantity_by_unit"].get(unit, Decimal(0)) + quantity
        months[month] = months.get(month, 0) + expense

    def by_group(groups: dict, key_name: str, order_key: str) -> list[dict]:
        return [
            {key_name: name, "record_count": values["count"], "total_expense": Decimal(values["expense_paise"]) / 100,
             "quantity_by_unit": values["quantity_by_unit"]}
            for name, values in sorted(groups.items(), key=lambda item: (-item[1][order_key], item[0].casefold()))
        ]

    count = len(rows)
    return {
        "total_farmers": farmer_count,
        "total_records": count,
        "total_expense": Decimal(total_expense_paise) / 100,
        "average_expense_per_farmer": Decimal(total_expense_paise) / Decimal(farmer_count * 100) if farmer_count else Decimal(0),
        "total_quantity_by_unit": quantity_by_unit,
        "most_used_fertilizers": by_group(fertilizers, "fertilizer_name", "count"),
        "usage_by_crop": by_group(crops, "crop_name", "count"),
        "village_summary": [
            {"village": name, "record_count": values["count"], "total_expense": Decimal(values["expense_paise"]) / 100,
             "quantity_by_unit": values["quantity_by_unit"]}
            for name, values in sorted(villages.items(), key=lambda item: (-item[1]["expense_paise"], item[0].casefold()))
        ],
        "monthly_expense": [
            {"month": month, "total_expense": Decimal(expense) / 100}
            for month, expense in sorted(months.items())
        ],
    }


HECTARES_TO_ACRES = Decimal("2.47105")


def _resolve_farmer_fields(connection: sqlite3.Connection, data: dict) -> tuple[str | None, str | None, str | None]:
    farmer_id = data.get("farmer_id") or None
    farmer_name = data.get("farmer_name") or None
    village = data.get("village") or None
    if farmer_id:
        row = connection.execute(
            "SELECT id, name, village FROM farmers WHERE id = ?",
            (farmer_id,),
        ).fetchone()
        if row is not None:
            return row["id"], farmer_name or row["name"], village or row["village"]
        return None, farmer_name, village
    if farmer_name:
        if village:
            row = connection.execute(
                "SELECT id, name, village FROM farmers WHERE name = ? COLLATE NOCASE AND village = ? COLLATE NOCASE LIMIT 1",
                (farmer_name, village),
            ).fetchone()
        else:
            row = connection.execute(
                "SELECT id, name, village FROM farmers WHERE name = ? COLLATE NOCASE LIMIT 1",
                (farmer_name,),
            ).fetchone()
        if row is not None:
            return row["id"], row["name"], village or row["village"]
    return None, farmer_name, village


def _expense_row(row: sqlite3.Row) -> dict:
    result = dict(row)
    result["land_area"] = Decimal(result["land_area"]) if result["land_area"] is not None else None
    result["quantity"] = Decimal(result["quantity"]) if result["quantity"] is not None else None
    unit_paise = result.pop("unit_price_paise")
    result["unit_price"] = Decimal(unit_paise) / Decimal(100) if unit_paise is not None else None
    result["total_cost"] = Decimal(result.pop("total_cost_paise")) / Decimal(100)
    return result


def _activity_row(row: sqlite3.Row) -> dict:
    result = dict(row)
    result["land_area"] = Decimal(result["land_area"]) if result["land_area"] is not None else None
    result["cost"] = Decimal(result.pop("cost_paise")) / Decimal(100)
    return result


def _insert_expense(connection: sqlite3.Connection, record: dict, now: str) -> str:
    expense_id = str(uuid4())
    farmer_id, farmer_name, village = _resolve_farmer_fields(connection, record)
    connection.execute(
        """INSERT INTO farming_expenses
           (id, farmer_id, farmer_name, village, crop_name, land_area, land_unit, category, item_name,
            quantity, quantity_unit, unit_price_paise, total_cost_paise, expense_date, notes, source_text, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            expense_id,
            farmer_id,
            farmer_name,
            village,
            record.get("crop_name"),
            str(record["land_area"]) if record.get("land_area") is not None else None,
            record.get("land_unit") or "acre",
            record["category"],
            record["item_name"],
            str(record["quantity"]) if record.get("quantity") is not None else None,
            record.get("quantity_unit"),
            record.get("unit_price_paise"),
            record["total_cost_paise"],
            record["expense_date"],
            record.get("notes"),
            record.get("source_text"),
            now,
            now,
        ),
    )
    return expense_id


def _insert_activity(connection: sqlite3.Connection, record: dict, now: str) -> str:
    activity_id = str(uuid4())
    farmer_id, farmer_name, village = _resolve_farmer_fields(connection, record)
    connection.execute(
        """INSERT INTO field_activities
           (id, farmer_id, farmer_name, village, crop_name, land_area, land_unit, activity_type,
            activity_date, details, cost_paise, notes, source_text, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            activity_id,
            farmer_id,
            farmer_name,
            village,
            record["crop_name"],
            str(record["land_area"]) if record.get("land_area") is not None else None,
            record.get("land_unit") or "acre",
            record["activity_type"],
            record["activity_date"],
            record.get("details"),
            record.get("cost_paise", 0),
            record.get("notes"),
            record.get("source_text"),
            now,
            now,
        ),
    )
    return activity_id


def create_farming_expense(record: dict) -> dict:
    now = _now()
    with _connect() as connection:
        expense_id = _insert_expense(connection, record, now)
    created = get_farming_expense(expense_id)
    if created is None:
        raise RuntimeError("Created farming expense could not be read back.")
    return created


def get_farming_expense(expense_id: str) -> dict | None:
    with _connect() as connection:
        row = connection.execute(
            """SELECT e.id, e.farmer_id, COALESCE(e.farmer_name, f.name) AS farmer_name,
                      COALESCE(e.village, f.village) AS village, e.crop_name, e.land_area, e.land_unit,
                      e.category, e.item_name, e.quantity, e.quantity_unit, e.unit_price_paise,
                      e.total_cost_paise, e.expense_date, e.notes, e.source_text, e.created_at, e.updated_at
               FROM farming_expenses e LEFT JOIN farmers f ON f.id = e.farmer_id WHERE e.id = ?""",
            (expense_id,),
        ).fetchone()
    return _expense_row(row) if row else None


def list_farming_expenses(filters: dict | None = None, limit: int = 200) -> list[dict]:
    filters = filters or {}
    clauses: list[str] = []
    values: list[object] = []
    if filters.get("category"):
        clauses.append("e.category = ?")
        values.append(filters["category"])
    for key, expr in (
        ("crop", "e.crop_name"),
        ("item", "e.item_name"),
        ("village", "COALESCE(e.village, f.village)"),
        ("farmer", "COALESCE(e.farmer_name, f.name)"),
    ):
        value = filters.get(key)
        if value:
            clauses.append(f"{expr} LIKE ? COLLATE NOCASE")
            values.append(f"%{value.strip()}%")
    if filters.get("date_from"):
        clauses.append("e.expense_date >= ?")
        values.append(filters["date_from"])
    if filters.get("date_to"):
        clauses.append("e.expense_date <= ?")
        values.append(filters["date_to"])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with _connect() as connection:
        rows = connection.execute(
            f"""SELECT e.id, e.farmer_id, COALESCE(e.farmer_name, f.name) AS farmer_name,
                       COALESCE(e.village, f.village) AS village, e.crop_name, e.land_area, e.land_unit,
                       e.category, e.item_name, e.quantity, e.quantity_unit, e.unit_price_paise,
                       e.total_cost_paise, e.expense_date, e.notes, e.source_text, e.created_at, e.updated_at
                FROM farming_expenses e LEFT JOIN farmers f ON f.id = e.farmer_id
                {where} ORDER BY e.expense_date DESC, e.created_at DESC LIMIT ?""",
            (*values, limit),
        ).fetchall()
    return [_expense_row(row) for row in rows]


def update_farming_expense(expense_id: str, record: dict) -> dict | None:
    with _connect() as connection:
        farmer_id, farmer_name, village = _resolve_farmer_fields(connection, record)
        cursor = connection.execute(
            """UPDATE farming_expenses
               SET farmer_id = ?, farmer_name = ?, village = ?, crop_name = ?, land_area = ?, land_unit = ?,
                   category = ?, item_name = ?, quantity = ?, quantity_unit = ?, unit_price_paise = ?,
                   total_cost_paise = ?, expense_date = ?, notes = ?, updated_at = ?
               WHERE id = ?""",
            (
                farmer_id,
                farmer_name,
                village,
                record.get("crop_name"),
                str(record["land_area"]) if record.get("land_area") is not None else None,
                record.get("land_unit") or "acre",
                record["category"],
                record["item_name"],
                str(record["quantity"]) if record.get("quantity") is not None else None,
                record.get("quantity_unit"),
                record.get("unit_price_paise"),
                record["total_cost_paise"],
                record["expense_date"],
                record.get("notes"),
                _now(),
                expense_id,
            ),
        )
        if cursor.rowcount == 0:
            return None
    return get_farming_expense(expense_id)


def delete_farming_expense(expense_id: str) -> bool:
    with _connect() as connection:
        cursor = connection.execute("DELETE FROM farming_expenses WHERE id = ?", (expense_id,))
    return cursor.rowcount > 0


def create_field_activity(record: dict) -> dict:
    now = _now()
    with _connect() as connection:
        activity_id = _insert_activity(connection, record, now)
    created = get_field_activity(activity_id)
    if created is None:
        raise RuntimeError("Created field activity could not be read back.")
    return created


def get_field_activity(activity_id: str) -> dict | None:
    with _connect() as connection:
        row = connection.execute(
            """SELECT a.id, a.farmer_id, COALESCE(a.farmer_name, f.name) AS farmer_name,
                      COALESCE(a.village, f.village) AS village, a.crop_name, a.land_area, a.land_unit,
                      a.activity_type, a.activity_date, a.details, a.cost_paise, a.notes, a.source_text,
                      a.created_at, a.updated_at
               FROM field_activities a LEFT JOIN farmers f ON f.id = a.farmer_id WHERE a.id = ?""",
            (activity_id,),
        ).fetchone()
    return _activity_row(row) if row else None


def list_field_activities(filters: dict | None = None, limit: int = 200) -> list[dict]:
    filters = filters or {}
    clauses: list[str] = []
    values: list[object] = []
    if filters.get("activity_type"):
        clauses.append("a.activity_type = ?")
        values.append(filters["activity_type"])
    for key, expr in (
        ("crop", "a.crop_name"),
        ("village", "COALESCE(a.village, f.village)"),
        ("farmer", "COALESCE(a.farmer_name, f.name)"),
    ):
        value = filters.get(key)
        if value:
            clauses.append(f"{expr} LIKE ? COLLATE NOCASE")
            values.append(f"%{value.strip()}%")
    if filters.get("date_from"):
        clauses.append("a.activity_date >= ?")
        values.append(filters["date_from"])
    if filters.get("date_to"):
        clauses.append("a.activity_date <= ?")
        values.append(filters["date_to"])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with _connect() as connection:
        rows = connection.execute(
            f"""SELECT a.id, a.farmer_id, COALESCE(a.farmer_name, f.name) AS farmer_name,
                       COALESCE(a.village, f.village) AS village, a.crop_name, a.land_area, a.land_unit,
                       a.activity_type, a.activity_date, a.details, a.cost_paise, a.notes, a.source_text,
                       a.created_at, a.updated_at
                FROM field_activities a LEFT JOIN farmers f ON f.id = a.farmer_id
                {where} ORDER BY a.activity_date DESC, a.created_at DESC LIMIT ?""",
            (*values, limit),
        ).fetchall()
    return [_activity_row(row) for row in rows]


def update_field_activity(activity_id: str, record: dict) -> dict | None:
    with _connect() as connection:
        farmer_id, farmer_name, village = _resolve_farmer_fields(connection, record)
        cursor = connection.execute(
            """UPDATE field_activities
               SET farmer_id = ?, farmer_name = ?, village = ?, crop_name = ?, land_area = ?, land_unit = ?,
                   activity_type = ?, activity_date = ?, details = ?, cost_paise = ?, notes = ?, updated_at = ?
               WHERE id = ?""",
            (
                farmer_id,
                farmer_name,
                village,
                record["crop_name"],
                str(record["land_area"]) if record.get("land_area") is not None else None,
                record.get("land_unit") or "acre",
                record["activity_type"],
                record["activity_date"],
                record.get("details"),
                record.get("cost_paise", 0),
                record.get("notes"),
                _now(),
                activity_id,
            ),
        )
        if cursor.rowcount == 0:
            return None
    return get_field_activity(activity_id)


def delete_field_activity(activity_id: str) -> bool:
    with _connect() as connection:
        cursor = connection.execute("DELETE FROM field_activities WHERE id = ?", (activity_id,))
    return cursor.rowcount > 0


def create_records_batch(expenses: list[dict], activities: list[dict]) -> tuple[list[dict], list[dict]]:
    now = _now()
    expense_ids: list[str] = []
    activity_ids: list[str] = []
    with _connect() as connection:
        for expense in expenses:
            expense_ids.append(_insert_expense(connection, expense, now))
        for activity in activities:
            activity_ids.append(_insert_activity(connection, activity, now))
    saved_expenses = [item for item in (get_farming_expense(eid) for eid in expense_ids) if item is not None]
    saved_activities = [item for item in (get_field_activity(aid) for aid in activity_ids) if item is not None]
    if len(saved_expenses) != len(expense_ids) or len(saved_activities) != len(activity_ids):
        raise RuntimeError("Saved records could not be read back.")
    return saved_expenses, saved_activities


def _area_in_acres(land_area: str | None, land_unit: str | None) -> Decimal | None:
    if not land_area:
        return None
    value = Decimal(land_area)
    if value <= 0:
        return None
    if land_unit == "hectare":
        return value * HECTARES_TO_ACRES
    return value


def farming_report() -> dict:
    with _connect() as connection:
        farmer_count = connection.execute("SELECT COUNT(*) FROM farmers").fetchone()[0]
        fert_rows = connection.execute(
            """SELECT u.farmer_id, f.name AS farmer_name, u.crop_name, u.land_area, u.land_unit,
                      u.total_expense_paise AS cost_paise, u.application_date AS entry_date
               FROM fertilizer_usage u JOIN farmers f ON f.id = u.farmer_id"""
        ).fetchall()
        expense_rows = connection.execute(
            """SELECT e.farmer_id, COALESCE(e.farmer_name, f.name) AS farmer_name, e.crop_name,
                      e.land_area, e.land_unit, e.category, e.total_cost_paise AS cost_paise,
                      e.expense_date AS entry_date
               FROM farming_expenses e LEFT JOIN farmers f ON f.id = e.farmer_id"""
        ).fetchall()
        activity_rows = connection.execute(
            """SELECT a.farmer_id, COALESCE(a.farmer_name, f.name) AS farmer_name, a.crop_name,
                      a.land_area, a.land_unit, a.activity_type, a.cost_paise, a.activity_date AS entry_date
               FROM field_activities a LEFT JOIN farmers f ON f.id = a.farmer_id"""
        ).fetchall()

    category_paise: dict[str, int] = {
        "fertilizer": 0,
        "pesticide": 0,
        "seeds": 0,
        "labour": 0,
        "tractor": 0,
        "irrigation": 0,
        "other": 0,
    }
    crop_groups: dict[str, dict] = {}
    monthly_groups: dict[str, dict] = {}
    plot_acres: dict[tuple[str, str], Decimal] = {}
    total_paise = 0

    def register_entry(
        category: str,
        cost_paise: int,
        crop_name: str | None,
        entry_date: str,
        farmer_key: str,
        land_area: str | None,
        land_unit: str | None,
        count_as_expense: bool = True,
    ) -> None:
        nonlocal total_paise
        if cost_paise > 0 or count_as_expense:
            total_paise += cost_paise
            category_paise[category] = category_paise.get(category, 0) + cost_paise
            crop_key = (crop_name or "").strip() or "General"
            crop_entry = crop_groups.setdefault(crop_key, {"count": 0, "paise": 0})
            crop_entry["count"] += 1
            crop_entry["paise"] += cost_paise
            month_key = entry_date[:7]
            month_entry = monthly_groups.setdefault(month_key, {"count": 0, "paise": 0})
            month_entry["count"] += 1
            month_entry["paise"] += cost_paise

        acres = _area_in_acres(land_area, land_unit)
        if acres is not None:
            plot_key = (farmer_key.lower(), ((crop_name or "").strip() or "general").lower())
            existing = plot_acres.get(plot_key)
            if existing is None or acres > existing:
                plot_acres[plot_key] = acres

    for row in fert_rows:
        farmer_key = row["farmer_id"] or row["farmer_name"] or "default"
        register_entry("fertilizer", row["cost_paise"], row["crop_name"], row["entry_date"], farmer_key, row["land_area"], row["land_unit"])

    for row in expense_rows:
        farmer_key = row["farmer_id"] or row["farmer_name"] or "default"
        register_entry(row["category"], row["cost_paise"], row["crop_name"], row["entry_date"], farmer_key, row["land_area"], row["land_unit"])

    for row in activity_rows:
        farmer_key = row["farmer_id"] or row["farmer_name"] or "default"
        register_entry("other", row["cost_paise"], row["crop_name"], row["entry_date"], farmer_key, row["land_area"], row["land_unit"], count_as_expense=False)

    total_acres = sum(plot_acres.values(), Decimal(0))
    total_investment = Decimal(total_paise) / Decimal(100)
    investment_per_acre = (
        (total_investment / total_acres).quantize(Decimal("0.01"))
        if total_acres > 0
        else None
    )
    other_paise = category_paise["seeds"] + category_paise["tractor"] + category_paise["irrigation"] + category_paise["other"]

    return {
        "total_farmers": farmer_count,
        "total_expense_records": len(fert_rows) + len(expense_rows),
        "total_activity_records": len(activity_rows),
        "total_farming_investment": total_investment,
        "fertilizer_expenses": Decimal(category_paise["fertilizer"]) / Decimal(100),
        "pesticide_expenses": Decimal(category_paise["pesticide"]) / Decimal(100),
        "labour_expenses": Decimal(category_paise["labour"]) / Decimal(100),
        "other_field_expenses": Decimal(other_paise) / Decimal(100),
        "total_land_acres": total_acres.quantize(Decimal("0.01")) if total_acres > 0 else Decimal(0),
        "total_investment_per_acre": investment_per_acre,
        "category_breakdown": [
            {"category": cat, "total_expense": Decimal(paise) / Decimal(100)}
            for cat, paise in category_paise.items()
        ],
        "crop_wise_expenses": [
            {"crop_name": name, "record_count": vals["count"], "total_expense": Decimal(vals["paise"]) / Decimal(100)}
            for name, vals in sorted(crop_groups.items(), key=lambda item: (-item[1]["paise"], item[0].casefold()))
        ],
        "monthly_expense_reports": [
            {"month": month, "record_count": vals["count"], "total_expense": Decimal(vals["paise"]) / Decimal(100)}
            for month, vals in sorted(monthly_groups.items())
        ],
    }


def query_farming_summary(filters: dict | None = None) -> dict:
    filters = filters or {}
    category = filters.get("category")
    crop_name = filters.get("crop_name")
    village = filters.get("village")
    farmer_name = filters.get("farmer_name")
    activity_type = filters.get("activity_type")
    date_from = filters.get("date_from")
    date_to = filters.get("date_to")

    items: list[dict] = []
    total_paise = 0

    include_expenses = filters.get("domain") in (None, "all", "expenses")
    include_activities = filters.get("domain") in (None, "all", "activities")

    if include_expenses:
        if category in (None, "", "all", "fertilizer"):
            fert_records = list_fertilizer_records(
                {
                    "crop": crop_name,
                    "village": village,
                    "date_from": date_from,
                    "date_to": date_to,
                },
                limit=500,
            )
            for rec in fert_records:
                if farmer_name and farmer_name.strip().lower() not in (rec.get("farmer_name") or "").lower():
                    continue
                paise = int((rec["total_expense"] * Decimal(100)).to_integral_value())
                total_paise += paise
                items.append({
                    "kind": "expense",
                    "category": "fertilizer",
                    "item_name": rec["fertilizer_name"],
                    "crop_name": rec["crop_name"],
                    "quantity": str(rec["quantity"]),
                    "quantity_unit": rec["quantity_unit"],
                    "total_cost": str(rec["total_expense"]),
                    "date": rec["application_date"],
                })

        expense_records = list_farming_expenses(
            {
                "category": category if category and category != "all" else None,
                "crop": crop_name,
                "village": village,
                "farmer": farmer_name,
                "date_from": date_from,
                "date_to": date_to,
            },
            limit=500,
        )
        for rec in expense_records:
            paise = int((rec["total_cost"] * Decimal(100)).to_integral_value())
            total_paise += paise
            items.append({
                "kind": "expense",
                "category": rec["category"],
                "item_name": rec["item_name"],
                "crop_name": rec.get("crop_name"),
                "quantity": str(rec["quantity"]) if rec.get("quantity") is not None else None,
                "quantity_unit": rec.get("quantity_unit"),
                "total_cost": str(rec["total_cost"]),
                "date": rec["expense_date"],
            })

    activities_out: list[dict] = []
    if include_activities or activity_type:
        activity_records = list_field_activities(
            {
                "activity_type": activity_type,
                "crop": crop_name,
                "village": village,
                "farmer": farmer_name,
                "date_from": date_from,
                "date_to": date_to,
            },
            limit=500,
        )
        for rec in activity_records:
            paise = int((rec["cost"] * Decimal(100)).to_integral_value())
            if paise > 0 and include_expenses and not category:
                total_paise += paise
            activities_out.append({
                "kind": "activity",
                "activity_type": rec["activity_type"],
                "crop_name": rec["crop_name"],
                "date": rec["activity_date"],
                "details": rec.get("details"),
                "cost": str(rec["cost"]),
            })

    return {
        "total_expense": Decimal(total_paise) / Decimal(100),
        "expense_count": len(items),
        "activity_count": len(activities_out),
        "expenses": items,
        "activities": activities_out,
    }
