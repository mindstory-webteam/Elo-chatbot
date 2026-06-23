"""Site registry — a tiny SQLite store mapping each website to its API token.

Phase 5 of the plan: every website gets a unique token, and its content is kept
separate (the actual vectors live in their own Chroma collection — see
vectorstore.py). This module owns the metadata: name, base_url, token, counts.

SQLite (stdlib) keeps the project dependency-light and runnable out of the box.
For production multi-tenant scale, point SQLITE_PATH at Postgres-backed storage
or swap this module for SQLAlchemy + Postgres (see the README).
"""

from __future__ import annotations

import secrets
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from .config import settings
from .models import SiteOut

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sites (
    id              TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    base_url        TEXT NOT NULL,
    api_token       TEXT NOT NULL UNIQUE,
    chunk_count     INTEGER NOT NULL DEFAULT 0,
    last_ingested_at TEXT,
    created_at      TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect() -> sqlite3.Connection:
    Path(settings.sqlite_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.sqlite_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(_SCHEMA)


def _row_to_site(row: sqlite3.Row) -> SiteOut:
    return SiteOut(
        id=row["id"],
        name=row["name"],
        base_url=row["base_url"],
        api_token=row["api_token"],
        chunk_count=row["chunk_count"],
        last_ingested_at=row["last_ingested_at"],
        created_at=row["created_at"],
    )


def create_site(name: str, base_url: str) -> SiteOut:
    site_id = uuid.uuid4().hex[:12]
    token = "site_" + secrets.token_urlsafe(24)
    created = _now()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO sites (id, name, base_url, api_token, chunk_count, created_at) "
            "VALUES (?, ?, ?, ?, 0, ?)",
            (site_id, name, base_url, token, created),
        )
    return get_site(site_id)  # type: ignore[return-value]


def get_site(site_id: str) -> Optional[SiteOut]:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM sites WHERE id = ?", (site_id,)).fetchone()
    return _row_to_site(row) if row else None


def get_site_by_token(token: str) -> Optional[SiteOut]:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM sites WHERE api_token = ?", (token,)).fetchone()
    return _row_to_site(row) if row else None


def list_sites() -> List[SiteOut]:
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM sites ORDER BY created_at DESC").fetchall()
    return [_row_to_site(r) for r in rows]


def update_ingest_stats(site_id: str, chunk_count: int) -> None:
    with _connect() as conn:
        conn.execute(
            "UPDATE sites SET chunk_count = ?, last_ingested_at = ? WHERE id = ?",
            (chunk_count, _now(), site_id),
        )


def delete_site(site_id: str) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM sites WHERE id = ?", (site_id,))
