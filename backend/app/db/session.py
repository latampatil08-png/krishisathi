"""SQLite connection settings for future persistence; no tables are created in Phase 1."""
from app.core.config import get_settings


def get_database_url() -> str:
    return get_settings().database_url
