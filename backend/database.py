from __future__ import annotations

import copy
import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import config


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    return utc_now().replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


def recent_cutoff_iso(*, hours: int = 24) -> str:
    return (utc_now() - timedelta(hours=hours)).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def json_dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True)


def json_load(value: str | None, default: Any) -> Any:
    if value in (None, ""):
        return copy.deepcopy(default)
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return copy.deepcopy(default)


class Database:
    def __init__(self, path: Path) -> None:
        self.path = str(path)
        self._lock = threading.Lock()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = NORMAL")
        connection.execute("PRAGMA temp_store = MEMORY")
        connection.execute("PRAGMA cache_size = -20000")
        return connection

    def initialize(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                PRAGMA foreign_keys = ON;

                CREATE TABLE IF NOT EXISTS app_settings (
                    setting_key TEXT PRIMARY KEY,
                    setting_value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS recipients (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    group_name TEXT NOT NULL DEFAULT 'Default',
                    provider TEXT NOT NULL DEFAULT 'gmail',
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS watchlists (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    keywords_json TEXT NOT NULL,
                    org_keywords_json TEXT NOT NULL,
                    strategic_keywords_json TEXT NOT NULL,
                    min_score INTEGER NOT NULL DEFAULT 60,
                    recipient_emails_json TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS schedules (
                    job_name TEXT PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 0,
                    run_time TEXT NOT NULL DEFAULT '08:30',
                    frequency TEXT NOT NULL DEFAULT 'daily',
                    mode TEXT NOT NULL DEFAULT 'central-full',
                    auto_send INTEGER NOT NULL DEFAULT 0,
                    attach_documents INTEGER NOT NULL DEFAULT 1,
                    last_run_at TEXT,
                    last_status TEXT,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tenders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tender_uid TEXT NOT NULL UNIQUE,
                    source_portal TEXT NOT NULL,
                    listing_page INTEGER,
                    listing_url TEXT,
                    detail_url TEXT,
                    document_page_url TEXT,
                    primary_document_url TEXT,
                    primary_document_path TEXT,
                    primary_document_name TEXT,
                    document_status TEXT NOT NULL DEFAULT 'pending',
                    summary_status TEXT NOT NULL DEFAULT 'pending',
                    corrigendum_status TEXT,
                    published_at TEXT,
                    closing_at TEXT,
                    opening_at TEXT,
                    document_start_at TEXT,
                    document_end_at TEXT,
                    bid_start_at TEXT,
                    bid_end_at TEXT,
                    title TEXT NOT NULL,
                    tender_ref_no TEXT,
                    tender_external_id TEXT,
                    organization TEXT NOT NULL,
                    organization_type TEXT,
                    tender_type TEXT,
                    tender_category TEXT,
                    product_category TEXT,
                    product_sub_category TEXT,
                    location TEXT,
                    tender_fee REAL,
                    emd_amount REAL,
                    tender_value REAL,
                    currency TEXT,
                    work_description TEXT,
                    contact_name TEXT,
                    contact_address TEXT,
                    submission_mode TEXT,
                    relevance_score INTEGER NOT NULL DEFAULT 0,
                    relevance_reasons_json TEXT NOT NULL,
                    priority TEXT NOT NULL DEFAULT 'Low',
                    risk_flags_json TEXT NOT NULL,
                    tags_json TEXT NOT NULL,
                    matched_watchlists_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'New',
                    notes TEXT,
                    summary_short TEXT,
                    summary_business TEXT,
                    scope_summary TEXT,
                    eligibility_summary TEXT,
                    pdf_summary TEXT,
                    recommended_action TEXT,
                    structured_dates_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    source_hash TEXT NOT NULL,
                    is_updated INTEGER NOT NULL DEFAULT 0,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    last_scraped_at TEXT NOT NULL,
                    last_dispatched_at TEXT,
                    last_digest_hash TEXT,
                    dispatch_count INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_tenders_closing_at ON tenders(closing_at);
                CREATE INDEX IF NOT EXISTS idx_tenders_organization ON tenders(organization);
                CREATE INDEX IF NOT EXISTS idx_tenders_priority ON tenders(priority);
                CREATE INDEX IF NOT EXISTS idx_tenders_status ON tenders(status);
                CREATE INDEX IF NOT EXISTS idx_tenders_source_portal ON tenders(source_portal);
                CREATE INDEX IF NOT EXISTS idx_tenders_published_at ON tenders(published_at);
                CREATE INDEX IF NOT EXISTS idx_tenders_updated_at ON tenders(updated_at);
                CREATE INDEX IF NOT EXISTS idx_tenders_relevance_score ON tenders(relevance_score);
                CREATE INDEX IF NOT EXISTS idx_tenders_title ON tenders(title);
                CREATE INDEX IF NOT EXISTS idx_tenders_tender_ref_no ON tenders(tender_ref_no);
                CREATE INDEX IF NOT EXISTS idx_tenders_tender_external_id ON tenders(tender_external_id);
                CREATE INDEX IF NOT EXISTS idx_tenders_bank_name_expr ON tenders(json_extract(metadata_json, '$.bank_name'));
                CREATE INDEX IF NOT EXISTS idx_tenders_focus_match_expr ON tenders(json_extract(metadata_json, '$.focus_match'));
                CREATE INDEX IF NOT EXISTS idx_tenders_opportunity_type_expr ON tenders(json_extract(metadata_json, '$.opportunity_type'));

                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tender_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    document_type TEXT,
                    source_url TEXT,
                    download_url TEXT,
                    local_path TEXT,
                    content_type TEXT,
                    file_extension TEXT,
                    file_size_bytes INTEGER,
                    parse_status TEXT NOT NULL DEFAULT 'pending',
                    extracted_text TEXT,
                    summary TEXT,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (tender_id) REFERENCES tenders(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_documents_tender_id ON documents(tender_id);

                CREATE TABLE IF NOT EXISTS scrape_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    trigger_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    pages_scanned INTEGER NOT NULL DEFAULT 0,
                    rows_scanned INTEGER NOT NULL DEFAULT 0,
                    candidate_count INTEGER NOT NULL DEFAULT 0,
                    total_bank_related INTEGER NOT NULL DEFAULT 0,
                    new_tender_count INTEGER NOT NULL DEFAULT 0,
                    updated_tender_count INTEGER NOT NULL DEFAULT 0,
                    total_documents INTEGER NOT NULL DEFAULT 0,
                    parsed_documents INTEGER NOT NULL DEFAULT 0,
                    total_failed INTEGER NOT NULL DEFAULT 0,
                    notes TEXT
                );

                CREATE TABLE IF NOT EXISTS email_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sent_at TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    recipients_json TEXT NOT NULL,
                    tender_count INTEGER NOT NULL DEFAULT 0,
                    attachment_count INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL,
                    error_message TEXT
                );

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    level TEXT NOT NULL,
                    source TEXT NOT NULL,
                    message TEXT NOT NULL,
                    metadata_json TEXT NOT NULL
                );
                """
            )
            schedule_columns = {row["name"] for row in conn.execute("PRAGMA table_info(schedules)").fetchall()}
            if "mode" not in schedule_columns:
                conn.execute("ALTER TABLE schedules ADD COLUMN mode TEXT NOT NULL DEFAULT 'central-full'")
            tender_columns = {row["name"] for row in conn.execute("PRAGMA table_info(tenders)").fetchall()}
            if "last_dispatched_at" not in tender_columns:
                conn.execute("ALTER TABLE tenders ADD COLUMN last_dispatched_at TEXT")
            if "last_digest_hash" not in tender_columns:
                conn.execute("ALTER TABLE tenders ADD COLUMN last_digest_hash TEXT")
            if "dispatch_count" not in tender_columns:
                conn.execute("ALTER TABLE tenders ADD COLUMN dispatch_count INTEGER NOT NULL DEFAULT 0")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tenders_last_dispatched_at ON tenders(last_dispatched_at)")
            conn.commit()
        self._ensure_defaults()

    def _ensure_defaults(self) -> None:
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            for key, value in config.DEFAULT_SETTINGS.items():
                conn.execute(
                    """
                    INSERT OR IGNORE INTO app_settings (setting_key, setting_value)
                    VALUES (?, ?)
                    """,
                    (key, json_dump(value)),
                )

            conn.execute(
                """
                INSERT OR IGNORE INTO schedules (
                    job_name, enabled, run_time, frequency, mode, auto_send,
                    attach_documents, last_run_at, last_status, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    config.DEFAULT_SCHEDULE["job_name"],
                    int(config.DEFAULT_SCHEDULE["enabled"]),
                    config.DEFAULT_SCHEDULE["run_time"],
                    config.DEFAULT_SCHEDULE["frequency"],
                    config.DEFAULT_SCHEDULE["mode"],
                    int(config.DEFAULT_SCHEDULE["auto_send"]),
                    int(config.DEFAULT_SCHEDULE["attach_documents"]),
                    config.DEFAULT_SCHEDULE["last_run_at"],
                    config.DEFAULT_SCHEDULE["last_status"],
                    now,
                ),
            )

            existing_watchlists = conn.execute("SELECT COUNT(*) AS count FROM watchlists").fetchone()["count"]
            if existing_watchlists == 0:
                for item in config.DEFAULT_WATCHLISTS:
                    conn.execute(
                        """
                        INSERT INTO watchlists (
                            name, keywords_json, org_keywords_json, strategic_keywords_json,
                            min_score, recipient_emails_json, active, created_at, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            item["name"],
                            json_dump(item["keywords"]),
                            json_dump(item["org_keywords"]),
                            json_dump(item["strategic_keywords"]),
                            int(item["min_score"]),
                            json_dump(item["recipient_emails"]),
                            int(item["active"]),
                            now,
                            now,
                        ),
                    )
            conn.commit()

    def log(self, source: str, message: str, level: str = "INFO", metadata: dict[str, Any] | None = None) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO audit_logs (created_at, level, source, message, metadata_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (utc_now_iso(), level.upper(), source, message, json_dump(metadata or {})),
            )
            conn.commit()

    def get_settings(self) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT setting_key, setting_value FROM app_settings").fetchall()
        settings = copy.deepcopy(config.DEFAULT_SETTINGS)
        for row in rows:
            settings[row["setting_key"]] = json_load(row["setting_value"], settings.get(row["setting_key"]))
        settings["status_options"] = list(config.APP_STATUSES)
        settings["priority_levels"] = list(config.PRIORITY_LEVELS)
        settings["lifecycle_stages"] = list(config.TENDER_LIFECYCLE_STAGES)
        settings["smtp_username_configured"] = bool(config.SMTP_USERNAME)
        settings["smtp_password_configured"] = bool(config.SMTP_PASSWORD)
        return settings

    def save_settings(self, updates: dict[str, Any]) -> dict[str, Any]:
        if not updates:
            return self.get_settings()
        with self._lock, self._connect() as conn:
            for key, value in updates.items():
                conn.execute(
                    """
                    INSERT INTO app_settings (setting_key, setting_value)
                    VALUES (?, ?)
                    ON CONFLICT(setting_key) DO UPDATE SET setting_value = excluded.setting_value
                    """,
                    (key, json_dump(value)),
                )
            conn.commit()
        return self.get_settings()

    def get_schedule(self) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT job_name, enabled, run_time, frequency, mode, auto_send,
                       attach_documents, last_run_at, last_status, updated_at
                FROM schedules
                WHERE job_name = ?
                """,
                (config.DEFAULT_SCHEDULE["job_name"],),
            ).fetchone()

        if row is None:
            return copy.deepcopy(config.DEFAULT_SCHEDULE)

        return {
            "job_name": row["job_name"],
            "enabled": bool(row["enabled"]),
            "run_time": row["run_time"],
            "frequency": row["frequency"],
            "mode": row["mode"],
            "auto_send": bool(row["auto_send"]),
            "attach_documents": bool(row["attach_documents"]),
            "last_run_at": row["last_run_at"],
            "last_status": row["last_status"],
            "updated_at": row["updated_at"],
        }

    def save_schedule(self, updates: dict[str, Any]) -> dict[str, Any]:
        current = self.get_schedule()
        current.update(updates)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO schedules (
                    job_name, enabled, run_time, frequency, mode, auto_send,
                    attach_documents, last_run_at, last_status, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_name) DO UPDATE SET
                    enabled = excluded.enabled,
                    run_time = excluded.run_time,
                    frequency = excluded.frequency,
                    mode = excluded.mode,
                    auto_send = excluded.auto_send,
                    attach_documents = excluded.attach_documents,
                    last_run_at = excluded.last_run_at,
                    last_status = excluded.last_status,
                    updated_at = excluded.updated_at
                """,
                (
                    current["job_name"],
                    int(bool(current["enabled"])),
                    current["run_time"],
                    current["frequency"],
                    current.get("mode", config.DEFAULT_SCHEDULE["mode"]),
                    int(bool(current["auto_send"])),
                    int(bool(current["attach_documents"])),
                    current["last_run_at"],
                    current["last_status"],
                    utc_now_iso(),
                ),
            )
            conn.commit()
        return self.get_schedule()

    def list_recipients(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, name, email, group_name, provider, active, created_at, updated_at
                FROM recipients
                ORDER BY active DESC, group_name ASC, name ASC
                """
            ).fetchall()
        return [
            {
                "id": row["id"],
                "name": row["name"],
                "email": row["email"],
                "group_name": row["group_name"],
                "provider": row["provider"],
                "active": bool(row["active"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
            for row in rows
        ]

    def save_recipient(self, payload: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            if payload.get("id"):
                conn.execute(
                    """
                    UPDATE recipients
                    SET name = ?, email = ?, group_name = ?, provider = ?, active = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        payload["name"],
                        payload["email"],
                        payload.get("group_name", "Default"),
                        payload.get("provider", "gmail"),
                        int(bool(payload.get("active", True))),
                        now,
                        payload["id"],
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO recipients (
                        name, email, group_name, provider, active, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(email) DO UPDATE SET
                        name = excluded.name,
                        group_name = excluded.group_name,
                        provider = excluded.provider,
                        active = excluded.active,
                        updated_at = excluded.updated_at
                    """,
                    (
                        payload["name"],
                        payload["email"],
                        payload.get("group_name", "Default"),
                        payload.get("provider", "gmail"),
                        int(bool(payload.get("active", True))),
                        now,
                        now,
                    ),
                )
            conn.commit()
        return next(item for item in self.list_recipients() if item["email"] == payload["email"])

    def delete_recipient(self, recipient_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM recipients WHERE id = ?", (recipient_id,))
            conn.commit()

    def list_watchlists(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, name, keywords_json, org_keywords_json, strategic_keywords_json,
                       min_score, recipient_emails_json, active, created_at, updated_at
                FROM watchlists
                ORDER BY active DESC, name ASC
                """
            ).fetchall()
        items: list[dict[str, Any]] = []
        for row in rows:
            items.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "keywords": json_load(row["keywords_json"], []),
                    "org_keywords": json_load(row["org_keywords_json"], []),
                    "strategic_keywords": json_load(row["strategic_keywords_json"], []),
                    "min_score": row["min_score"],
                    "recipient_emails": json_load(row["recipient_emails_json"], []),
                    "active": bool(row["active"]),
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                }
            )
        return items

    def save_watchlist(self, payload: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            if payload.get("id"):
                conn.execute(
                    """
                    UPDATE watchlists
                    SET name = ?, keywords_json = ?, org_keywords_json = ?, strategic_keywords_json = ?,
                        min_score = ?, recipient_emails_json = ?, active = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        payload["name"],
                        json_dump(payload.get("keywords", [])),
                        json_dump(payload.get("org_keywords", [])),
                        json_dump(payload.get("strategic_keywords", [])),
                        int(payload.get("min_score", 60)),
                        json_dump(payload.get("recipient_emails", [])),
                        int(bool(payload.get("active", True))),
                        now,
                        payload["id"],
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO watchlists (
                        name, keywords_json, org_keywords_json, strategic_keywords_json,
                        min_score, recipient_emails_json, active, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(name) DO UPDATE SET
                        keywords_json = excluded.keywords_json,
                        org_keywords_json = excluded.org_keywords_json,
                        strategic_keywords_json = excluded.strategic_keywords_json,
                        min_score = excluded.min_score,
                        recipient_emails_json = excluded.recipient_emails_json,
                        active = excluded.active,
                        updated_at = excluded.updated_at
                    """,
                    (
                        payload["name"],
                        json_dump(payload.get("keywords", [])),
                        json_dump(payload.get("org_keywords", [])),
                        json_dump(payload.get("strategic_keywords", [])),
                        int(payload.get("min_score", 60)),
                        json_dump(payload.get("recipient_emails", [])),
                        int(bool(payload.get("active", True))),
                        now,
                        now,
                    ),
                )
            conn.commit()
        return next(item for item in self.list_watchlists() if item["name"] == payload["name"])

    def delete_watchlist(self, watchlist_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM watchlists WHERE id = ?", (watchlist_id,))
            conn.commit()

    def create_scrape_run(self, trigger_type: str) -> int:
        with self._lock, self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO scrape_runs (started_at, trigger_type, status)
                VALUES (?, ?, ?)
                """,
                (utc_now_iso(), trigger_type, "running"),
            )
            conn.commit()
            return int(cursor.lastrowid)

    def finish_scrape_run(self, run_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        columns = [
            "finished_at",
            "status",
            "pages_scanned",
            "rows_scanned",
            "candidate_count",
            "total_bank_related",
            "new_tender_count",
            "updated_tender_count",
            "total_documents",
            "parsed_documents",
            "total_failed",
            "notes",
        ]
        values = [payload.get(column) for column in columns]
        with self._lock, self._connect() as conn:
            conn.execute(
                f"""
                UPDATE scrape_runs
                SET {", ".join(f"{column} = ?" for column in columns)}
                WHERE id = ?
                """,
                (*values, run_id),
            )
            conn.commit()
        return self.get_latest_scrape_run()

    def get_latest_scrape_run(self) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT *
                FROM scrape_runs
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        return dict(row) if row else None

    def get_last_successful_scrape_run(self) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT *
                FROM scrape_runs
                WHERE status = 'success'
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        return dict(row) if row else None

    def list_recent_scrape_runs(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT *
                FROM scrape_runs
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def record_email_log(
        self,
        *,
        subject: str,
        recipients: list[str],
        tender_count: int,
        attachment_count: int,
        status: str,
        error_message: str | None = None,
    ) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO email_logs (
                    sent_at, subject, recipients_json, tender_count,
                    attachment_count, status, error_message
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    utc_now_iso(),
                    subject,
                    json_dump(recipients),
                    tender_count,
                    attachment_count,
                    status,
                    error_message,
                ),
            )
            conn.commit()

    def list_email_logs(self, limit: int = 25) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT *
                FROM email_logs
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        items: list[dict[str, Any]] = []
        for row in rows:
            data = dict(row)
            data["recipients"] = json_load(row["recipients_json"], [])
            items.append(data)
        return items

    def list_logs(self, limit: int = 200) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT *
                FROM audit_logs
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "id": row["id"],
                "created_at": row["created_at"],
                "level": row["level"],
                "source": row["source"],
                "message": row["message"],
                "metadata": json_load(row["metadata_json"], {}),
            }
            for row in rows
        ]

    def _map_tender_row(self, row: sqlite3.Row) -> dict[str, Any]:
        first_seen_at = parse_iso_datetime(row["first_seen_at"])
        new_until_at = first_seen_at + timedelta(days=1) if first_seen_at else None
        return {
            **dict(row),
            "relevance_reasons": json_load(row["relevance_reasons_json"], []),
            "risk_flags": json_load(row["risk_flags_json"], []),
            "tags": json_load(row["tags_json"], []),
            "matched_watchlists": json_load(row["matched_watchlists_json"], []),
            "structured_dates": json_load(row["structured_dates_json"], {}),
            "metadata": json_load(row["metadata_json"], {}),
            "is_updated": bool(row["is_updated"]),
            "dispatch_count": int(row["dispatch_count"] or 0),
            "is_new": bool(new_until_at and new_until_at > utc_now()),
            "new_until_at": new_until_at.replace(microsecond=0).isoformat().replace("+00:00", "Z") if new_until_at else None,
        }

    def list_tenders(self, limit: int = 500) -> list[dict[str, Any]]:
        fresh_cutoff = recent_cutoff_iso()
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    t.*,
                    (
                        SELECT COUNT(*)
                        FROM documents d
                        WHERE d.tender_id = t.id
                    ) AS document_count,
                    (
                        SELECT COUNT(*)
                        FROM documents d
                        WHERE d.tender_id = t.id
                          AND d.local_path IS NOT NULL
                    ) AS downloaded_document_count,
                    (
                        SELECT COUNT(*)
                        FROM documents d
                        WHERE d.tender_id = t.id
                          AND d.parse_status = 'parsed'
                    ) AS parsed_document_count
                FROM tenders t
                ORDER BY
                    CASE WHEN t.first_seen_at >= ? THEN 0 ELSE 1 END,
                    CASE WHEN t.closing_at IS NULL THEN 1 ELSE 0 END,
                    t.first_seen_at DESC,
                    t.closing_at ASC,
                    t.relevance_score DESC,
                    t.updated_at DESC
                LIMIT ?
                """,
                (fresh_cutoff, limit),
            ).fetchall()
        return [self._map_tender_row(row) for row in rows]

    def list_bank_tenders(self, limit: int = 5000) -> list[dict[str, Any]]:
        fresh_cutoff = recent_cutoff_iso()
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    t.*,
                    (
                        SELECT COUNT(*)
                        FROM documents d
                        WHERE d.tender_id = t.id
                    ) AS document_count,
                    (
                        SELECT COUNT(*)
                        FROM documents d
                        WHERE d.tender_id = t.id
                          AND d.local_path IS NOT NULL
                    ) AS downloaded_document_count,
                    (
                        SELECT COUNT(*)
                        FROM documents d
                        WHERE d.tender_id = t.id
                          AND d.parse_status = 'parsed'
                    ) AS parsed_document_count
                FROM tenders t
                WHERE t.metadata_json LIKE '%"bank_name"%'
                ORDER BY
                    CASE WHEN t.first_seen_at >= ? THEN 0 ELSE 1 END,
                    CASE WHEN t.closing_at IS NULL THEN 1 ELSE 0 END,
                    t.first_seen_at DESC,
                    t.closing_at ASC,
                    t.relevance_score DESC,
                    t.updated_at DESC
                LIMIT ?
                """,
                (fresh_cutoff, limit),
            ).fetchall()
        return [self._map_tender_row(row) for row in rows]

    def database_overview(self, digest_selected_uids: list[str] | None = None) -> dict[str, Any]:
        digest_selected_uids = digest_selected_uids or []
        fresh_cutoff = recent_cutoff_iso()
        with self._lock, self._connect() as conn:
            counts = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_rows,
                    SUM(CASE WHEN first_seen_at >= ? THEN 1 ELSE 0 END) AS new_last_24h,
                    SUM(CASE WHEN json_extract(metadata_json, '$.bank_name') IS NOT NULL THEN 1 ELSE 0 END) AS bank_matched,
                    SUM(CASE WHEN COALESCE(json_extract(metadata_json, '$.focus_match'), 0) = 1 THEN 1 ELSE 0 END) AS consulting_matched
                FROM tenders
                """,
                (fresh_cutoff,),
            ).fetchone()
            bank_rows = conn.execute(
                """
                SELECT
                    COALESCE(json_extract(metadata_json, '$.bank_name'), 'Unmapped') AS bank_name,
                    COUNT(*) AS total
                FROM tenders
                WHERE json_extract(metadata_json, '$.bank_name') IS NOT NULL
                GROUP BY bank_name
                ORDER BY total DESC, bank_name ASC
                LIMIT 10
                """
            ).fetchall()
            opportunity_rows = conn.execute(
                """
                SELECT
                    COALESCE(json_extract(metadata_json, '$.opportunity_type'), 'Unclassified') AS opportunity_type,
                    COUNT(*) AS total
                FROM tenders
                GROUP BY opportunity_type
                ORDER BY total DESC, opportunity_type ASC
                LIMIT 12
                """
            ).fetchall()
            source_rows = conn.execute(
                """
                SELECT source_portal, COUNT(*) AS total
                FROM tenders
                GROUP BY source_portal
                ORDER BY total DESC, source_portal ASC
                """
            ).fetchall()

            digest_count = 0
            if digest_selected_uids:
                placeholders = ", ".join("?" for _ in digest_selected_uids)
                digest_row = conn.execute(
                    f"""
                    SELECT COUNT(*) AS total
                    FROM tenders
                    WHERE tender_uid IN ({placeholders})
                    """,
                    tuple(digest_selected_uids),
                ).fetchone()
                digest_count = int(digest_row["total"]) if digest_row else 0

        return {
            "stored_tenders": int(counts["total_rows"] or 0) if counts else 0,
            "new_last_24h": int(counts["new_last_24h"] or 0) if counts else 0,
            "bank_matched": int(counts["bank_matched"] or 0) if counts else 0,
            "consulting_matched": int(counts["consulting_matched"] or 0) if counts else 0,
            "digest_shortlist": digest_count,
            "bank_distribution": [{"name": row["bank_name"], "count": int(row["total"])} for row in bank_rows],
            "opportunity_types": [{"name": row["opportunity_type"], "count": int(row["total"])} for row in opportunity_rows],
            "source_distribution": [{"name": row["source_portal"], "count": int(row["total"])} for row in source_rows],
        }

    def query_database_tenders(
        self,
        *,
        page: int = 1,
        page_size: int = 75,
        search: str = "",
        source: str = "All",
        scope: str = "All",
        bank_name: str | None = None,
        priority: str = "All",
        status: str = "All",
        document_state: str = "All",
        opportunity_type: str = "All",
        keyword: str = "",
        digest_selected_uids: list[str] | None = None,
    ) -> dict[str, Any]:
        digest_selected_uids = digest_selected_uids or []
        page = max(1, int(page))
        page_size = max(25, min(200, int(page_size)))
        where_clauses: list[str] = []
        parameters: list[Any] = []

        if source and source != "All":
            where_clauses.append("t.source_portal = ?")
            parameters.append(source)
        if bank_name:
            where_clauses.append("json_extract(t.metadata_json, '$.bank_name') = ?")
            parameters.append(bank_name)
        if scope == "Bank Matched":
            where_clauses.append("json_extract(t.metadata_json, '$.bank_name') IS NOT NULL")
        elif scope == "Consulting Matched":
            where_clauses.append("COALESCE(json_extract(t.metadata_json, '$.focus_match'), 0) = 1")
        elif scope == "Digest Selected":
            if not digest_selected_uids:
                where_clauses.append("1 = 0")
            else:
                placeholders = ", ".join("?" for _ in digest_selected_uids)
                where_clauses.append(f"t.tender_uid IN ({placeholders})")
                parameters.extend(digest_selected_uids)
        if priority and priority != "All":
            where_clauses.append("t.priority = ?")
            parameters.append(priority)
        if status and status != "All":
            where_clauses.append("t.status = ?")
            parameters.append(status)
        if opportunity_type and opportunity_type != "All":
            where_clauses.append("COALESCE(json_extract(t.metadata_json, '$.opportunity_type'), 'Unclassified') = ?")
            parameters.append(opportunity_type)
        if document_state == "Has Documents":
            where_clauses.append("EXISTS (SELECT 1 FROM documents d WHERE d.tender_id = t.id)")
        elif document_state == "Parsed PDFs":
            where_clauses.append("EXISTS (SELECT 1 FROM documents d WHERE d.tender_id = t.id AND d.parse_status = 'parsed')")
        elif document_state == "Downloaded Only":
            where_clauses.append("EXISTS (SELECT 1 FROM documents d WHERE d.tender_id = t.id AND d.local_path IS NOT NULL)")
        elif document_state == "No Documents":
            where_clauses.append("NOT EXISTS (SELECT 1 FROM documents d WHERE d.tender_id = t.id)")

        normalized_search = search.strip().lower()
        if normalized_search:
            like = f"%{normalized_search}%"
            where_clauses.append(
                """
                (
                    lower(t.title) LIKE ?
                    OR lower(t.organization) LIKE ?
                    OR lower(COALESCE(t.tender_ref_no, '')) LIKE ?
                    OR lower(COALESCE(t.tender_external_id, '')) LIKE ?
                    OR lower(COALESCE(json_extract(t.metadata_json, '$.bank_name'), '')) LIKE ?
                    OR lower(COALESCE(json_extract(t.metadata_json, '$.opportunity_type'), '')) LIKE ?
                    OR lower(COALESCE(t.summary_business, '')) LIKE ?
                )
                """
            )
            parameters.extend([like] * 7)

        normalized_keyword = keyword.strip().lower()
        if normalized_keyword:
            like = f"%{normalized_keyword}%"
            where_clauses.append(
                """
                (
                    lower(t.tags_json) LIKE ?
                    OR lower(t.title) LIKE ?
                    OR lower(COALESCE(json_extract(t.metadata_json, '$.opportunity_type'), '')) LIKE ?
                    OR lower(COALESCE(json_extract(t.metadata_json, '$.bank_name'), '')) LIKE ?
                )
                """
            )
            parameters.extend([like] * 4)

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        offset = (page - 1) * page_size
        fresh_cutoff = recent_cutoff_iso()

        with self._lock, self._connect() as conn:
            total_row = conn.execute(
                f"""
                SELECT COUNT(*) AS total
                FROM tenders t
                {where_sql}
                """,
                tuple(parameters),
            ).fetchone()
            rows = conn.execute(
                f"""
                SELECT
                    t.*,
                    (
                        SELECT COUNT(*)
                        FROM documents d
                        WHERE d.tender_id = t.id
                    ) AS document_count,
                    (
                        SELECT COUNT(*)
                        FROM documents d
                        WHERE d.tender_id = t.id
                          AND d.local_path IS NOT NULL
                    ) AS downloaded_document_count,
                    (
                        SELECT COUNT(*)
                        FROM documents d
                        WHERE d.tender_id = t.id
                          AND d.parse_status = 'parsed'
                    ) AS parsed_document_count
                FROM tenders t
                {where_sql}
                ORDER BY
                    CASE WHEN t.first_seen_at >= ? THEN 0 ELSE 1 END,
                    CASE WHEN t.closing_at IS NULL THEN 1 ELSE 0 END,
                    t.first_seen_at DESC,
                    t.closing_at ASC,
                    t.relevance_score DESC,
                    t.updated_at DESC
                LIMIT ?
                OFFSET ?
                """,
                (*parameters, fresh_cutoff, page_size, offset),
            ).fetchall()

        total = int(total_row["total"]) if total_row else 0
        total_pages = max(1, (total + page_size - 1) // page_size) if total else 1
        return {
            "items": [self._map_tender_row(row) for row in rows],
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
        }

    def list_recent_tenders(
        self,
        *,
        kind: str,
        limit: int = 250,
        bank_names: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        now_iso = utc_now_iso()
        due_cutoff_iso = (utc_now() + timedelta(days=7)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        latest_success_run = self.get_last_successful_scrape_run()
        success_started_at = (latest_success_run or {}).get("started_at") or recent_cutoff_iso()

        where_clauses = [
            "json_extract(t.metadata_json, '$.bank_name') IS NOT NULL",
            "COALESCE(t.status, 'New') NOT IN ('Archived', 'Not Relevant')",
        ]
        parameters: list[Any] = []

        if bank_names:
            placeholders = ", ".join("?" for _ in bank_names)
            where_clauses.append(f"json_extract(t.metadata_json, '$.bank_name') IN ({placeholders})")
            parameters.extend(bank_names)

        if kind == "new_24h":
            where_clauses.append("t.first_seen_at >= ?")
            parameters.append(recent_cutoff_iso())
            order_sql = "t.first_seen_at DESC, CASE WHEN t.closing_at IS NULL THEN 1 ELSE 0 END, t.closing_at ASC, t.relevance_score DESC"
        elif kind == "updated_since_last_success":
            # Use the latest successful run as the operational checkpoint for "what changed".
            where_clauses.extend(
                [
                    "t.is_updated = 1",
                    "t.updated_at >= ?",
                    "t.first_seen_at < ?",
                ]
            )
            parameters.extend([success_started_at, success_started_at])
            order_sql = "t.updated_at DESC, CASE WHEN t.closing_at IS NULL THEN 1 ELSE 0 END, t.closing_at ASC, t.relevance_score DESC"
        elif kind == "due_next_7d":
            where_clauses.extend(
                [
                    "t.closing_at IS NOT NULL",
                    "t.closing_at >= ?",
                    "t.closing_at <= ?",
                ]
            )
            parameters.extend([now_iso, due_cutoff_iso])
            order_sql = "t.closing_at ASC, t.relevance_score DESC, t.updated_at DESC"
        else:
            raise ValueError(f"Unknown recent tender kind: {kind}")

        where_sql = f"WHERE {' AND '.join(where_clauses)}"
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT
                    t.*,
                    (
                        SELECT COUNT(*)
                        FROM documents d
                        WHERE d.tender_id = t.id
                    ) AS document_count,
                    (
                        SELECT COUNT(*)
                        FROM documents d
                        WHERE d.tender_id = t.id
                          AND d.local_path IS NOT NULL
                    ) AS downloaded_document_count,
                    (
                        SELECT COUNT(*)
                        FROM documents d
                        WHERE d.tender_id = t.id
                          AND d.parse_status = 'parsed'
                    ) AS parsed_document_count
                FROM tenders t
                {where_sql}
                ORDER BY {order_sql}
                LIMIT ?
                """,
                (*parameters, max(1, int(limit))),
            ).fetchall()
        return [self._map_tender_row(row) for row in rows]

    def count_tenders(self) -> int:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS count FROM tenders").fetchone()
        return int(row["count"]) if row else 0

    def incremental_crawl_state(self) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            summary = conn.execute(
                """
                SELECT
                    COUNT(*) AS stored_rows,
                    MAX(published_at) AS latest_published_at
                FROM tenders
                """
            ).fetchone()
            uid_rows = conn.execute("SELECT tender_uid FROM tenders").fetchall()
        return {
            "stored_rows": int(summary["stored_rows"] or 0) if summary else 0,
            "latest_published_at": summary["latest_published_at"] if summary else None,
            "known_tender_uids": {row["tender_uid"] for row in uid_rows if row["tender_uid"]},
        }

    def get_tender(self, tender_id: int) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT *
                FROM tenders
                WHERE id = ?
                """,
                (tender_id,),
            ).fetchone()
            if row is None:
                return None

            documents = conn.execute(
                """
                SELECT *
                FROM documents
                WHERE tender_id = ?
                ORDER BY id ASC
                """,
                (tender_id,),
            ).fetchall()

        tender = self._map_tender_row(row)
        tender["documents"] = [
            {
                **dict(doc),
                "metadata": json_load(doc["metadata_json"], {}),
            }
            for doc in documents
        ]
        return tender

    def refresh_tender_details(self, tender_id: int, tender: dict[str, Any]) -> dict[str, Any] | None:
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                """
                SELECT id
                FROM tenders
                WHERE id = ?
                """,
                (tender_id,),
            ).fetchone()
            if existing is None:
                return None

            conn.execute(
                """
                UPDATE tenders
                SET source_portal = ?, listing_page = ?, listing_url = ?, detail_url = ?,
                    document_page_url = ?, primary_document_url = ?, primary_document_path = ?,
                    primary_document_name = ?, document_status = ?, summary_status = ?,
                    corrigendum_status = ?, published_at = ?, closing_at = ?, opening_at = ?,
                    document_start_at = ?, document_end_at = ?, bid_start_at = ?, bid_end_at = ?,
                    title = ?, tender_ref_no = ?, tender_external_id = ?, organization = ?,
                    organization_type = ?, tender_type = ?, tender_category = ?, product_category = ?,
                    product_sub_category = ?, location = ?, tender_fee = ?, emd_amount = ?,
                    tender_value = ?, currency = ?, work_description = ?, contact_name = ?,
                    contact_address = ?, submission_mode = ?, relevance_score = ?,
                    relevance_reasons_json = ?, priority = ?, risk_flags_json = ?, tags_json = ?,
                    matched_watchlists_json = ?, summary_short = ?, summary_business = ?,
                    scope_summary = ?, eligibility_summary = ?, pdf_summary = ?,
                    recommended_action = ?, structured_dates_json = ?, metadata_json = ?,
                    last_scraped_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    tender.get("source_portal", "CPPP"),
                    tender.get("listing_page"),
                    tender.get("listing_url"),
                    tender.get("detail_url"),
                    tender.get("document_page_url"),
                    tender.get("primary_document_url"),
                    tender.get("primary_document_path"),
                    tender.get("primary_document_name"),
                    tender.get("document_status", "pending"),
                    tender.get("summary_status", "pending"),
                    tender.get("corrigendum_status"),
                    tender.get("published_at"),
                    tender.get("closing_at"),
                    tender.get("opening_at"),
                    tender.get("document_start_at"),
                    tender.get("document_end_at"),
                    tender.get("bid_start_at"),
                    tender.get("bid_end_at"),
                    tender.get("title"),
                    tender.get("tender_ref_no"),
                    tender.get("tender_external_id"),
                    tender.get("organization"),
                    tender.get("organization_type"),
                    tender.get("tender_type"),
                    tender.get("tender_category"),
                    tender.get("product_category"),
                    tender.get("product_sub_category"),
                    tender.get("location"),
                    tender.get("tender_fee"),
                    tender.get("emd_amount"),
                    tender.get("tender_value"),
                    tender.get("currency"),
                    tender.get("work_description"),
                    tender.get("contact_name"),
                    tender.get("contact_address"),
                    tender.get("submission_mode"),
                    int(tender.get("relevance_score", 0)),
                    json_dump(tender.get("relevance_reasons", [])),
                    tender.get("priority", "Low"),
                    json_dump(tender.get("risk_flags", [])),
                    json_dump(tender.get("tags", [])),
                    json_dump(tender.get("matched_watchlists", [])),
                    tender.get("summary_short"),
                    tender.get("summary_business"),
                    tender.get("scope_summary"),
                    tender.get("eligibility_summary"),
                    tender.get("pdf_summary"),
                    tender.get("recommended_action"),
                    json_dump(tender.get("structured_dates", {})),
                    json_dump(tender.get("metadata", {})),
                    now,
                    now,
                    tender_id,
                ),
            )
            conn.commit()
        return self.get_tender(tender_id)

    def upsert_tender(self, tender: dict[str, Any], documents: list[dict[str, Any]]) -> dict[str, Any]:
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                """
                SELECT id, source_hash, first_seen_at, status, notes
                FROM tenders
                WHERE tender_uid = ?
                """,
                (tender["tender_uid"],),
            ).fetchone()

            created = existing is None
            is_updated = False
            first_seen_at = now if created else existing["first_seen_at"]
            current_status = "New" if created else existing["status"]
            current_notes = None if created else existing["notes"]
            if existing is not None and existing["source_hash"] != tender["source_hash"]:
                is_updated = True

            record = (
                tender["tender_uid"],
                tender.get("source_portal", "CPPP"),
                tender.get("listing_page"),
                tender.get("listing_url"),
                tender.get("detail_url"),
                tender.get("document_page_url"),
                tender.get("primary_document_url"),
                tender.get("primary_document_path"),
                tender.get("primary_document_name"),
                tender.get("document_status", "pending"),
                tender.get("summary_status", "pending"),
                tender.get("corrigendum_status"),
                tender.get("published_at"),
                tender.get("closing_at"),
                tender.get("opening_at"),
                tender.get("document_start_at"),
                tender.get("document_end_at"),
                tender.get("bid_start_at"),
                tender.get("bid_end_at"),
                tender.get("title"),
                tender.get("tender_ref_no"),
                tender.get("tender_external_id"),
                tender.get("organization"),
                tender.get("organization_type"),
                tender.get("tender_type"),
                tender.get("tender_category"),
                tender.get("product_category"),
                tender.get("product_sub_category"),
                tender.get("location"),
                tender.get("tender_fee"),
                tender.get("emd_amount"),
                tender.get("tender_value"),
                tender.get("currency"),
                tender.get("work_description"),
                tender.get("contact_name"),
                tender.get("contact_address"),
                tender.get("submission_mode"),
                int(tender.get("relevance_score", 0)),
                json_dump(tender.get("relevance_reasons", [])),
                tender.get("priority", "Low"),
                json_dump(tender.get("risk_flags", [])),
                json_dump(tender.get("tags", [])),
                json_dump(tender.get("matched_watchlists", [])),
                tender.get("status", current_status),
                tender.get("notes", current_notes),
                tender.get("summary_short"),
                tender.get("summary_business"),
                tender.get("scope_summary"),
                tender.get("eligibility_summary"),
                tender.get("pdf_summary"),
                tender.get("recommended_action"),
                json_dump(tender.get("structured_dates", {})),
                json_dump(tender.get("metadata", {})),
                tender["source_hash"],
                int(is_updated),
                first_seen_at,
                now,
                now,
                now,
            )

            if created:
                cursor = conn.execute(
                    """
                    INSERT INTO tenders (
                        tender_uid, source_portal, listing_page, listing_url, detail_url,
                        document_page_url, primary_document_url, primary_document_path, primary_document_name,
                        document_status, summary_status, corrigendum_status, published_at, closing_at,
                        opening_at, document_start_at, document_end_at, bid_start_at, bid_end_at,
                        title, tender_ref_no, tender_external_id, organization, organization_type,
                        tender_type, tender_category, product_category, product_sub_category, location,
                        tender_fee, emd_amount, tender_value, currency, work_description, contact_name,
                        contact_address, submission_mode, relevance_score, relevance_reasons_json,
                        priority, risk_flags_json, tags_json, matched_watchlists_json, status, notes,
                        summary_short, summary_business, scope_summary, eligibility_summary, pdf_summary,
                        recommended_action, structured_dates_json, metadata_json, source_hash, is_updated,
                        first_seen_at, last_seen_at, last_scraped_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    record,
                )
                tender_id = int(cursor.lastrowid)
            else:
                conn.execute(
                    """
                    UPDATE tenders
                    SET source_portal = ?, listing_page = ?, listing_url = ?, detail_url = ?,
                        document_page_url = ?, primary_document_url = ?, primary_document_path = ?,
                        primary_document_name = ?, document_status = ?, summary_status = ?,
                        corrigendum_status = ?, published_at = ?, closing_at = ?, opening_at = ?,
                        document_start_at = ?, document_end_at = ?, bid_start_at = ?, bid_end_at = ?,
                        title = ?, tender_ref_no = ?, tender_external_id = ?, organization = ?,
                        organization_type = ?, tender_type = ?, tender_category = ?, product_category = ?,
                        product_sub_category = ?, location = ?, tender_fee = ?, emd_amount = ?,
                        tender_value = ?, currency = ?, work_description = ?, contact_name = ?,
                        contact_address = ?, submission_mode = ?, relevance_score = ?,
                        relevance_reasons_json = ?, priority = ?, risk_flags_json = ?, tags_json = ?,
                        matched_watchlists_json = ?, summary_short = ?, summary_business = ?,
                        scope_summary = ?, eligibility_summary = ?, pdf_summary = ?,
                        recommended_action = ?, structured_dates_json = ?, metadata_json = ?,
                        source_hash = ?, is_updated = ?, last_seen_at = ?, last_scraped_at = ?,
                        updated_at = ?
                    WHERE tender_uid = ?
                    """,
                    (
                        tender.get("source_portal", "CPPP"),
                        tender.get("listing_page"),
                        tender.get("listing_url"),
                        tender.get("detail_url"),
                        tender.get("document_page_url"),
                        tender.get("primary_document_url"),
                        tender.get("primary_document_path"),
                        tender.get("primary_document_name"),
                        tender.get("document_status", "pending"),
                        tender.get("summary_status", "pending"),
                        tender.get("corrigendum_status"),
                        tender.get("published_at"),
                        tender.get("closing_at"),
                        tender.get("opening_at"),
                        tender.get("document_start_at"),
                        tender.get("document_end_at"),
                        tender.get("bid_start_at"),
                        tender.get("bid_end_at"),
                        tender.get("title"),
                        tender.get("tender_ref_no"),
                        tender.get("tender_external_id"),
                        tender.get("organization"),
                        tender.get("organization_type"),
                        tender.get("tender_type"),
                        tender.get("tender_category"),
                        tender.get("product_category"),
                        tender.get("product_sub_category"),
                        tender.get("location"),
                        tender.get("tender_fee"),
                        tender.get("emd_amount"),
                        tender.get("tender_value"),
                        tender.get("currency"),
                        tender.get("work_description"),
                        tender.get("contact_name"),
                        tender.get("contact_address"),
                        tender.get("submission_mode"),
                        int(tender.get("relevance_score", 0)),
                        json_dump(tender.get("relevance_reasons", [])),
                        tender.get("priority", "Low"),
                        json_dump(tender.get("risk_flags", [])),
                        json_dump(tender.get("tags", [])),
                        json_dump(tender.get("matched_watchlists", [])),
                        tender.get("summary_short"),
                        tender.get("summary_business"),
                        tender.get("scope_summary"),
                        tender.get("eligibility_summary"),
                        tender.get("pdf_summary"),
                        tender.get("recommended_action"),
                        json_dump(tender.get("structured_dates", {})),
                        json_dump(tender.get("metadata", {})),
                        tender["source_hash"],
                        int(is_updated),
                        now,
                        now,
                        now,
                        tender["tender_uid"],
                    ),
                )
                tender_id = int(existing["id"])

            conn.execute("DELETE FROM documents WHERE tender_id = ?", (tender_id,))
            for document in documents:
                conn.execute(
                    """
                    INSERT INTO documents (
                        tender_id, name, document_type, source_url, download_url,
                        local_path, content_type, file_extension, file_size_bytes,
                        parse_status, extracted_text, summary, metadata_json,
                        created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        tender_id,
                        document.get("name", "Document"),
                        document.get("document_type"),
                        document.get("source_url"),
                        document.get("download_url"),
                        document.get("local_path"),
                        document.get("content_type"),
                        document.get("file_extension"),
                        document.get("file_size_bytes"),
                        document.get("parse_status", "pending"),
                        document.get("extracted_text"),
                        document.get("summary"),
                        json_dump(document.get("metadata", {})),
                        now,
                        now,
                    ),
                )
            conn.commit()

        return {
            "id": tender_id,
            "created": created,
            "updated": is_updated,
            "document_count": len(documents),
            "parsed_document_count": sum(1 for item in documents if item.get("parse_status") == "parsed"),
        }

    def update_tender_workflow(self, tender_id: int, *, status: str | None, notes: str | None) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT status, notes FROM tenders WHERE id = ?", (tender_id,)).fetchone()
            if row is None:
                return None
            conn.execute(
                """
                UPDATE tenders
                SET status = ?, notes = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    status if status is not None else row["status"],
                    notes if notes is not None else row["notes"],
                    utc_now_iso(),
                    tender_id,
                ),
            )
            conn.commit()
        return self.get_tender(tender_id)

    def mark_tenders_dispatched(self, dispatches: list[dict[str, Any]]) -> None:
        if not dispatches:
            return
        with self._lock, self._connect() as conn:
            for item in dispatches:
                conn.execute(
                    """
                    UPDATE tenders
                    SET last_dispatched_at = ?, last_digest_hash = ?, dispatch_count = COALESCE(dispatch_count, 0) + 1
                    WHERE id = ?
                    """,
                    (
                        item["sent_at"],
                        item["digest_hash"],
                        int(item["tender_id"]),
                    ),
                )
            conn.commit()

    def get_document(self, document_id: int) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT *
                FROM documents
                WHERE id = ?
                """,
                (document_id,),
            ).fetchone()
        if row is None:
            return None
        return {**dict(row), "metadata": json_load(row["metadata_json"], {})}
