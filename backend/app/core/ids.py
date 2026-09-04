"""Reproducible identifiers (plan section 34)."""
from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timezone


def new_uuid() -> str:
    return str(uuid.uuid4())


def short_id(prefix: str = "") -> str:
    return f"{prefix}{secrets.token_hex(6)}" if prefix else secrets.token_hex(6)


def current_year() -> int:
    return datetime.now(tz=timezone.utc).year


def format_mdt_id(year: int, sequence: int) -> str:
    """MDT-2026-000001"""
    return f"MDT-{year}-{sequence:06d}"


def utcnow() -> datetime:
    """Naive UTC, matching how SQLAlchemy DateTime columns are stored.

    All persisted timestamps are naive UTC so that comparisons against column
    defaults (datetime.utcnow) never mix aware and naive datetimes.
    """
    return datetime.now(tz=timezone.utc).replace(tzinfo=None)
