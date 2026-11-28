import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Optional
from config import DB_PATH


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS filings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dedup_key TEXT UNIQUE NOT NULL,
                pdf_hash TEXT,
                company TEXT NOT NULL,
                nse_symbol TEXT NOT NULL,
                scrip_code TEXT NOT NULL,
                source TEXT NOT NULL,
                source_url TEXT NOT NULL,
                filing_date TEXT,
                subject TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                pdf_path TEXT,
                summary_json TEXT,
                summary_md TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def is_already_processed(dedup_key: str, pdf_hash: Optional[str] = None) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM filings WHERE dedup_key = ?", (dedup_key,)
        ).fetchone()
        if row:
            return True
        if pdf_hash:
            row = conn.execute(
                "SELECT id FROM filings WHERE pdf_hash = ?", (pdf_hash,)
            ).fetchone()
            if row:
                return True
    return False


def save_filing(
    dedup_key: str,
    company: str,
    nse_symbol: str,
    scrip_code: str,
    source: str,
    source_url: str,
    filing_date: str,
    subject: str,
    status: str,
    pdf_hash: Optional[str] = None,
    pdf_path: Optional[str] = None,
    summary_json: Optional[dict[str, Any]] = None,
    summary_md: Optional[str] = None,
) -> int:
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT OR REPLACE INTO filings (
                dedup_key, pdf_hash, company, nse_symbol, scrip_code,
                source, source_url, filing_date, subject, status,
                pdf_path, summary_json, summary_md, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dedup_key,
                pdf_hash,
                company,
                nse_symbol,
                scrip_code,
                source,
                source_url,
                filing_date,
                subject,
                status,
                pdf_path,
                json.dumps(summary_json) if summary_json else None,
                summary_md,
                now,
            ),
        )
        conn.commit()
        return cur.lastrowid


def list_summaries() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, company, nse_symbol, scrip_code, source, source_url,
                   filing_date, subject, status, summary_json, summary_md, created_at
            FROM filings
            WHERE status IN ('completed', 'audio_only')
            ORDER BY filing_date DESC, created_at DESC
            """
        ).fetchall()

    results = []
    for r in rows:
        item = dict(r)
        if item["summary_json"]:
            item["summary_json"] = json.loads(item["summary_json"])
        results.append(item)
    return results