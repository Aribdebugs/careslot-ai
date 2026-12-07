"""Small helpers shared by several apps."""
from datetime import date

from django.utils.dateparse import parse_date


def safe_parse_date(value: str | None) -> date | None:
    """Parse ``YYYY-MM-DD``; return ``None`` for empty, badly formatted or impossible dates."""
    if not value:
        return None
    try:
        return parse_date(str(value).strip())
    except ValueError:  # e.g. 2026-02-30
        return None


def safe_int(value, default: int | None = None) -> int | None:
    """Convert query-string values such as ``"12"`` to int, returning ``default`` on failure."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
