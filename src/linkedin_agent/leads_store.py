"""SQLite-backed lead store with CSV export."""

from __future__ import annotations

import csv
import logging
import re
import sqlite3
from pathlib import Path

from src.linkedin_agent.models import LeadInput, LeadRecord, utc_now_iso

logger = logging.getLogger("sta_leads.linkedin_agent.leads_store")

CSV_HEADERS = ["firm_name", "source", "context", "first_seen_at", "url", "category"]


def normalize_firm_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.lower())


class LeadsStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS leads (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    firm_name TEXT NOT NULL UNIQUE,
                    firm_name_normalized TEXT NOT NULL,
                    sources TEXT NOT NULL DEFAULT '',
                    context TEXT NOT NULL DEFAULT '',
                    url TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL DEFAULT '',
                    first_seen_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_leads_normalized
                    ON leads(firm_name_normalized);

                CREATE TABLE IF NOT EXISTS connections_sent (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    profile_url TEXT NOT NULL UNIQUE,
                    person_name TEXT NOT NULL DEFAULT '',
                    firm_name TEXT NOT NULL DEFAULT '',
                    sent_at TEXT NOT NULL
                );
                """
            )

    def upsert_lead(self, lead: LeadInput) -> bool:
        """Insert or merge a lead. Returns True if this was a new firm."""
        now = utc_now_iso()
        norm = normalize_firm_name(lead.firm_name)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM leads WHERE firm_name_normalized = ?",
                (norm,),
            ).fetchone()

            if row is None:
                conn.execute(
                    """
                    INSERT INTO leads (
                        firm_name, firm_name_normalized, sources, context,
                        url, category, first_seen_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        lead.firm_name.strip(),
                        norm,
                        lead.source,
                        lead.context.strip(),
                        lead.url.strip(),
                        lead.category.strip(),
                        now,
                        now,
                    ),
                )
                return True

            sources = [s.strip() for s in row["sources"].split(";") if s.strip()]
            if lead.source not in sources:
                sources.append(lead.source)

            context_parts = [p.strip() for p in row["context"].split(" | ") if p.strip()]
            if lead.context.strip() and lead.context.strip() not in context_parts:
                context_parts.append(lead.context.strip())

            url = row["url"] or lead.url.strip()
            category = row["category"] or lead.category.strip()

            conn.execute(
                """
                UPDATE leads SET
                    firm_name = ?,
                    sources = ?,
                    context = ?,
                    url = ?,
                    category = ?,
                    updated_at = ?
                WHERE firm_name_normalized = ?
                """,
                (
                    lead.firm_name.strip(),
                    "; ".join(sources),
                    " | ".join(context_parts),
                    url,
                    category,
                    now,
                    norm,
                ),
            )
            return False

    def upsert_many(self, leads: list[LeadInput]) -> tuple[int, int]:
        added = 0
        updated = 0
        for lead in leads:
            if self.upsert_lead(lead):
                added += 1
            else:
                updated += 1
        return added, updated

    def list_leads(self) -> list[LeadRecord]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM leads ORDER BY firm_name COLLATE NOCASE").fetchall()
        results: list[LeadRecord] = []
        for row in rows:
            results.append(
                LeadRecord(
                    firm_name=row["firm_name"],
                    sources=[s.strip() for s in row["sources"].split(";") if s.strip()],
                    context=row["context"],
                    url=row["url"],
                    category=row["category"],
                    first_seen_at=row["first_seen_at"],
                    updated_at=row["updated_at"],
                )
            )
        return results

    def firm_names(self) -> set[str]:
        return {normalize_firm_name(r.firm_name) for r in self.list_leads()}

    def record_connection_sent(self, profile_url: str, person_name: str, firm_name: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO connections_sent (profile_url, person_name, firm_name, sent_at)
                VALUES (?, ?, ?, ?)
                """,
                (profile_url, person_name, firm_name, utc_now_iso()),
            )

    def connections_sent_today(self) -> int:
        today = utc_now_iso()[:10]
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM connections_sent WHERE sent_at LIKE ?",
                (f"{today}%",),
            ).fetchone()
        return int(row["c"]) if row else 0

    def has_sent_connection(self, profile_url: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM connections_sent WHERE profile_url = ?",
                (profile_url,),
            ).fetchone()
        return row is not None


def export_leads_to_csv(store: LeadsStore, csv_path: Path) -> int:
    leads = store.list_leads()
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_HEADERS)
        writer.writeheader()
        for lead in leads:
            writer.writerow(
                {
                    "firm_name": lead.firm_name,
                    "source": lead.source_display,
                    "context": lead.context,
                    "first_seen_at": lead.first_seen_at,
                    "url": lead.url,
                    "category": lead.category,
                }
            )
    logger.info("Exported %d leads to %s", len(leads), csv_path)
    return len(leads)


def update_leads_store(store: LeadsStore, leads: list[LeadInput]) -> tuple[int, int]:
    added, updated = store.upsert_many(leads)
    logger.info("Leads store: %d new, %d updated", added, updated)
    return added, updated
