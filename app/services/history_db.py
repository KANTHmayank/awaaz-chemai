"""Lightweight SQLite persistence for Awaaz ChemAI invoice history."""

from __future__ import annotations

import os
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from app.config import BASE_DIR
from app.models.schemas import InvoiceDraft
from app.services.stickers import generate_stickers

_SUMMARY_COLUMNS = (
    "invoice_number, party_name, party_gstin, invoice_date, gst_mode, "
    "item_count, sticker_count, grand_total, created_at, updated_at"
)

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS invoices (
    invoice_number TEXT PRIMARY KEY,
    party_name TEXT NOT NULL,
    party_gstin TEXT NOT NULL DEFAULT '',
    invoice_date TEXT NOT NULL,
    gst_mode TEXT NOT NULL,
    item_count INTEGER NOT NULL,
    sticker_count INTEGER NOT NULL,
    grand_total REAL NOT NULL,
    invoice_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_invoices_date ON invoices(invoice_date);
CREATE INDEX IF NOT EXISTS idx_invoices_updated ON invoices(updated_at DESC);
"""


def resolve_db_path(db_path: Path | str | None = None) -> Path:
    """Return configured SQLite database path (respecting DB_PATH env override)."""
    if db_path is not None:
        return Path(db_path)
    env_override = (os.getenv("DB_PATH") or "").strip()
    if env_override:
        return Path(env_override)
    if os.getenv("VERCEL"):
        return Path("/tmp") / "invoices.db"
    return BASE_DIR / "data" / "invoices.db"


def _connect(db_path: Path | str | None = None) -> tuple[sqlite3.Connection, Path]:
    target = resolve_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA_SQL)
    return conn, target


def _row_to_summary(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "invoice_number": row["invoice_number"],
        "party_name": row["party_name"],
        "party_gstin": row["party_gstin"],
        "invoice_date": row["invoice_date"],
        "gst_mode": row["gst_mode"],
        "item_count": int(row["item_count"]),
        "sticker_count": int(row["sticker_count"]),
        "grand_total": float(row["grand_total"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def init_db(db_path: Path | str | None = None) -> Path:
    """Ensure the SQLite data directory, database file, and schema exist."""
    conn, target = _connect(db_path)
    conn.close()
    return target


def save_invoice(
    invoice: InvoiceDraft,
    sticker_count: int | None = None,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Idempotently UPSERT an InvoiceDraft keyed by invoice_number."""
    invoice_number = (invoice.invoice_number or "").strip() or "INV-2026-001"
    normalized_invoice = (
        invoice
        if invoice.invoice_number == invoice_number
        else invoice.model_copy(update={"invoice_number": invoice_number})
    )
    resolved_stickers = (
        len(generate_stickers(normalized_invoice))
        if sticker_count is None
        else int(sticker_count)
    )
    party_name = (
        normalized_invoice.party.name.strip()
        if normalized_invoice.party and normalized_invoice.party.name.strip()
        else "Walk-in / Unassigned Party"
    )
    party_gstin = (
        normalized_invoice.party.gstin.strip()
        if normalized_invoice.party and normalized_invoice.party.gstin
        else ""
    )
    invoice_date = (normalized_invoice.invoice_date or "").strip() or date.today().isoformat()
    now_iso = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    invoice_json = normalized_invoice.model_dump_json()

    conn, _ = _connect(db_path)
    with closing(conn):
        with conn:
            conn.execute(
                """
                INSERT INTO invoices (
                    invoice_number, party_name, party_gstin, invoice_date, gst_mode,
                    item_count, sticker_count, grand_total, invoice_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(invoice_number) DO UPDATE SET
                    party_name = excluded.party_name,
                    party_gstin = excluded.party_gstin,
                    invoice_date = excluded.invoice_date,
                    gst_mode = excluded.gst_mode,
                    item_count = excluded.item_count,
                    sticker_count = excluded.sticker_count,
                    grand_total = excluded.grand_total,
                    invoice_json = excluded.invoice_json,
                    updated_at = excluded.updated_at
                """,
                (
                    invoice_number,
                    party_name,
                    party_gstin,
                    invoice_date,
                    normalized_invoice.gst_mode,
                    len(normalized_invoice.items),
                    resolved_stickers,
                    float(normalized_invoice.grand_total),
                    invoice_json,
                    now_iso,
                    now_iso,
                ),
            )
            row = conn.execute(
                f"SELECT {_SUMMARY_COLUMNS} FROM invoices WHERE invoice_number = ?",
                (invoice_number,),
            ).fetchone()
        return _row_to_summary(row)


def list_invoices(
    q: str | None = None,
    party: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """List saved invoice summaries with case-insensitive search and date range filters."""
    clauses: list[str] = []
    params: list[Any] = []

    if q and q.strip():
        needle = f"%{q.strip().lower()}%"
        clauses.append("(LOWER(party_name) LIKE ? OR LOWER(invoice_number) LIKE ?)")
        params.extend([needle, needle])

    if party and party.strip():
        party_needle = f"%{party.strip().lower()}%"
        clauses.append("LOWER(party_name) LIKE ?")
        params.append(party_needle)

    if date_from and date_from.strip():
        clauses.append("invoice_date >= ?")
        params.append(date_from.strip())

    if date_to and date_to.strip():
        clauses.append("invoice_date <= ?")
        params.append(date_to.strip())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = (
        f"SELECT {_SUMMARY_COLUMNS} FROM invoices "
        f"{where_sql} "
        "ORDER BY updated_at DESC, invoice_date DESC, invoice_number DESC"
    )

    conn, _ = _connect(db_path)
    with closing(conn):
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_summary(row) for row in rows]


def get_invoice(
    invoice_number: str,
    db_path: Path | str | None = None,
) -> dict[str, Any] | None:
    """Retrieve full InvoiceDraft, generated stickers, and metadata by invoice_number."""
    cleaned = (invoice_number or "").strip()
    if not cleaned:
        return None

    conn, _ = _connect(db_path)
    with closing(conn):
        row = conn.execute(
            f"SELECT {_SUMMARY_COLUMNS}, invoice_json FROM invoices WHERE invoice_number = ?",
            (cleaned,),
        ).fetchone()

    if row is None:
        return None

    invoice = InvoiceDraft.model_validate_json(row["invoice_json"])
    stickers = generate_stickers(invoice)
    return {
        "invoice": invoice,
        "stickers": stickers,
        "metadata": _row_to_summary(row),
    }


def delete_invoice(
    invoice_number: str,
    db_path: Path | str | None = None,
) -> bool:
    """Delete an invoice record by invoice_number; returns True if a row was removed."""
    cleaned = (invoice_number or "").strip()
    if not cleaned:
        return False

    conn, _ = _connect(db_path)
    with closing(conn):
        with conn:
            cursor = conn.execute(
                "DELETE FROM invoices WHERE invoice_number = ?",
                (cleaned,),
            )
            return cursor.rowcount > 0


def get_next_invoice_number(
    year: int | None = None,
    db_path: Path | str | None = None,
) -> str:
    """Return the next sequential invoice ID for the given year (e.g. INV-2026-001)."""
    target_year = year if year is not None else date.today().year
    pattern = re.compile(rf"^INV-{target_year}-(\d+)$")

    conn, _ = _connect(db_path)
    with closing(conn):
        rows = conn.execute(
            "SELECT invoice_number FROM invoices WHERE invoice_number LIKE ?",
            (f"INV-{target_year}-%",),
        ).fetchall()

    max_seq = 0
    for row in rows:
        match = pattern.match(str(row["invoice_number"]).strip())
        if match:
            max_seq = max(max_seq, int(match.group(1)))

    return f"INV-{target_year}-{max_seq + 1:03d}"
