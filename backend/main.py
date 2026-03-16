from __future__ import annotations

import os
import re
import sys
import threading
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Any

import requests
import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse

sys.path.insert(0, os.path.dirname(__file__))

import config
import central_crawler
import scraper
from database import Database, utc_now_iso
from email_service import EmailConfigurationError, build_digest_workbook, digest_workbook_filename
from schemas import (
    DigestRequest,
    RecipientPayload,
    ScrapeRequest,
    ScheduleUpdate,
    SettingsUpdate,
    TenderWorkflowUpdate,
    WatchlistPayload,
)
from workflow_service import (
    RECENT_TENDER_BUCKETS,
    WorkflowConfigurationError,
    build_review_queue as build_review_queue_payload,
    build_dispatch_preview,
    decorate_tender_lifecycle,
    dispatch_digest,
    execute_scrape_run,
    gather_digest_tenders,
    list_recent_tender_bucket,
)

db = Database(config.DB_PATH)
db.initialize()

scrape_lock = threading.Lock()
scrape_state = {
    "running": False,
    "run_id": None,
    "mode": None,
    "started_at": None,
    "error": None,
    "current_page": None,
    "total_pages": None,
    "total_tenders": None,
    "preview_updated_at": None,
    "step": None,
}
scheduler_stop = threading.Event()
scheduler_thread: threading.Thread | None = None


def log_event(source: str, message: str, metadata: dict[str, Any] | None = None, level: str = "INFO") -> None:
    db.log(source, message, level=level, metadata=metadata)


def normalize_string_list(values: list[str] | None) -> list[str]:
    if not values:
        return []
    cleaned = [item.strip() for item in values if item and item.strip()]
    return list(dict.fromkeys(cleaned))


def normalize_custom_bank_catalog(entries: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for item in entries or []:
        if not isinstance(item, dict):
            continue
        entry = config.normalize_bank_catalog_entry(item)
        if entry is None:
            continue
        normalized.append(entry)
    return normalized


def ensure_schedule_time(value: str) -> None:
    if not re.fullmatch(r"\d{2}:\d{2}", value or ""):
        raise HTTPException(status_code=400, detail="Schedule time must use HH:MM format.")
    hour, minute = [int(item) for item in value.split(":")]
    if hour > 23 or minute > 59:
        raise HTTPException(status_code=400, detail="Schedule time is invalid.")


def ensure_schedule_frequency(value: str) -> None:
    if value not in config.SCHEDULE_FREQUENCIES:
        raise HTTPException(status_code=400, detail=f"Schedule frequency must be one of: {', '.join(config.SCHEDULE_FREQUENCIES)}.")


def ensure_schedule_mode(value: str) -> None:
    if value not in config.SCHEDULE_MODES:
        raise HTTPException(status_code=400, detail=f"Schedule mode must be one of: {', '.join(config.SCHEDULE_MODES)}.")


def digest_selected_uid_set(settings: dict[str, Any] | None = None) -> set[str]:
    active_settings = settings or db.get_settings()
    return set(normalize_string_list(active_settings.get("digest_selected_uids")))


def annotate_digest_selection(item: dict[str, Any] | None, settings: dict[str, Any] | None = None) -> dict[str, Any] | None:
    if item is None:
        return None
    payload = dict(item)
    payload["digest_selected"] = payload.get("tender_uid") in digest_selected_uid_set(settings)
    return payload


def annotate_digest_selection_list(items: list[dict[str, Any]], settings: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    selected = digest_selected_uid_set(settings)
    return [{**item, "digest_selected": item.get("tender_uid") in selected} for item in items]


def tender_identity_key(tender: dict[str, Any]) -> str:
    organization = scraper.normalize_match_text(tender.get("organization"))
    reference = scraper.normalize_match_text(tender.get("tender_ref_no") or tender.get("tender_external_id"))
    if reference:
        return f"{organization}|{reference}"
    title = scraper.normalize_match_text(tender.get("title"))
    closing = tender.get("closing_at") or ""
    return f"{organization}|{title}|{closing[:10]}"


def tender_quality_score(tender: dict[str, Any]) -> int:
    score = int(tender.get("relevance_score", 0))
    if tender.get("source_portal") == "ePublishing":
        score += 120
    if tender.get("parsed_document_count"):
        score += 50 + int(tender.get("parsed_document_count", 0)) * 4
    elif tender.get("document_count"):
        score += 25
    if tender.get("metadata", {}).get("discovery_only"):
        score -= 20
    if tender.get("metadata", {}).get("bank_name"):
        score += 10
    return score


def dedupe_review_tenders(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    winners: dict[str, dict[str, Any]] = {}
    for item in items:
        key = tender_identity_key(item)
        current = winners.get(key)
        if current is None or tender_quality_score(item) > tender_quality_score(current):
            winners[key] = item
    results = list(winners.values())
    results.sort(
        key=lambda item: (
            item.get("priority") != "High",
            item.get("closing_at") or "9999-12-31T00:00:00",
            item.get("title") or "",
        )
    )
    return results


def visible_tenders(limit: int = 500) -> list[dict[str, Any]]:
    settings = db.get_settings()
    selected_uids = digest_selected_uid_set(settings)
    items = db.list_bank_tenders(limit=min(5000, max(limit * 20, 1000)))
    filtered = [
        item
        for item in items
        if item.get("metadata", {}).get("bank_name") and scraper.tender_matches_focus(item, settings)
    ]
    annotated = annotate_digest_selection_list(dedupe_review_tenders(filtered)[:limit], settings)
    return [decorate_tender_lifecycle(item, selected_uids=selected_uids) for item in annotated]


def database_tenders(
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
) -> dict[str, Any]:
    settings = db.get_settings()
    selected_uids = digest_selected_uid_set(settings)
    result = db.query_database_tenders(
        page=page,
        page_size=page_size,
        search=search,
        source=source,
        scope=scope,
        bank_name=bank_name,
        priority=priority,
        status=status,
        document_state=document_state,
        opportunity_type=opportunity_type,
        keyword=keyword,
        digest_selected_uids=sorted(digest_selected_uid_set(settings)),
    )
    annotated = annotate_digest_selection_list(result["items"], settings)
    return {**result, "items": [decorate_tender_lifecycle(item, selected_uids=selected_uids) for item in annotated]}


def tender_needs_detail_enrichment(tender: dict[str, Any]) -> bool:
    if not tender or tender.get("source_portal") != "CPPP Central Listing":
        return False
    metadata = tender.get("metadata", {}) or {}
    return not metadata.get("detail_sections")


def enrich_tender_detail_if_needed(
    tender: dict[str, Any] | None,
    *,
    settings: dict[str, Any] | None = None,
    watchlists: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    if tender is None or not tender_needs_detail_enrichment(tender):
        return tender

    active_settings = settings or db.get_settings()
    active_watchlists = watchlists or db.list_watchlists()
    session = requests.Session()
    session.headers.update(config.REQUEST_HEADERS)
    try:
        detail_data, _, detail_text = scraper.fetch_central_tender_detail(session, tender, log_event)
    except Exception as exc:  # noqa: BLE001
        log_event(
            "scraper",
            "Central tender detail enrichment failed",
            {"tender_id": tender.get("id"), "detail_url": tender.get("detail_url"), "error": str(exc)},
            level="WARNING",
        )
        return tender
    finally:
        session.close()

    merged = dict(tender)
    for key, value in detail_data.items():
        if key == "metadata":
            continue
        merged[key] = value

    merged_metadata = {**(tender.get("metadata", {}) or {}), **(detail_data.get("metadata", {}) or {})}
    merged_metadata["discovery_only"] = False
    merged_metadata["detail_enriched"] = True
    merged_metadata["detail_enriched_at"] = utc_now_iso()
    merged["metadata"] = merged_metadata

    supporting_parts = [tender.get("_supporting_text", ""), detail_text, merged.get("work_description", ""), merged.get("organization", "")]
    merged["_supporting_text"] = scraper.clean_text(" ".join(part for part in supporting_parts if part))
    if merged_metadata.get("issuer_portal_url") and not merged.get("primary_document_url"):
        merged["primary_document_url"] = merged_metadata["issuer_portal_url"]
        merged["primary_document_name"] = merged.get("primary_document_name") or "Issuer portal"
    if merged.get("document_status") == "pending" and merged_metadata.get("issuer_portal_url"):
        merged["document_status"] = "linked"
    merged["summary_status"] = "detail-ready"
    merged["structured_dates"] = {
        key: merged.get(key)
        for key in (
            "published_at",
            "opening_at",
            "document_start_at",
            "document_end_at",
            "bid_start_at",
            "closing_at",
        )
        if merged.get(key)
    }
    derived_tags = scraper.derive_tags(
        scraper.clean_text(" ".join([merged.get("title", ""), merged.get("organization", ""), detail_text])),
        list(active_settings.get("strategic_keywords", [])),
    )
    merged["tags"] = sorted(set((merged.get("tags") or []) + derived_tags))
    if merged.get("metadata", {}).get("bank_name"):
        merged["matched_watchlists"] = scraper.match_watchlists(merged, active_watchlists)
    merged["priority"] = scraper.determine_priority(merged)
    scraper.summarize_tender(merged, settings=active_settings, log=log_event)
    if "Central listing discovery only" in (merged.get("risk_flags") or []):
        merged["risk_flags"] = [flag for flag in merged["risk_flags"] if flag != "Central listing discovery only"]

    persisted = db.refresh_tender_details(int(merged["id"]), merged)
    return persisted or merged


def enrich_tenders_for_email(limit: int = 50, selected_bank_names: list[str] | None = None) -> list[dict[str, Any]]:
    selected_lookup = {item.lower() for item in normalize_string_list(selected_bank_names)}
    tenders = []
    settings = db.get_settings()
    selected_digest_uids = digest_selected_uid_set(settings)
    watchlists = db.list_watchlists()
    base_items = visible_tenders(limit=max(limit * 4, 400))
    if selected_digest_uids:
        base_items = [item for item in base_items if item.get("tender_uid") in selected_digest_uids]
    for tender in base_items:
        detail = db.get_tender(tender["id"])
        if not detail or detail["status"] == "Archived":
            continue
        detail = enrich_tender_detail_if_needed(detail, settings=settings, watchlists=watchlists)
        mapped_bank_name = (detail.get("metadata", {}).get("bank_name") or "").strip()
        if not mapped_bank_name:
            continue
        bank_name = mapped_bank_name.lower()
        if selected_lookup and bank_name not in selected_lookup:
            continue
        tenders.append(annotate_digest_selection(detail, settings))
    return tenders[:limit]


def active_recipient_emails(recipient_ids: list[int] | None = None) -> list[str]:
    recipients = db.list_recipients()
    if recipient_ids:
        recipients = [item for item in recipients if item["id"] in recipient_ids]
    return [item["email"] for item in recipients if item["active"]]


def mail_environment_status(settings: dict[str, Any] | None = None) -> dict[str, Any]:
    active_settings = settings or db.get_settings()
    sender = str(active_settings.get("sender_email") or config.SMTP_FROM or config.SMTP_USERNAME).strip()
    provider = str(active_settings.get("mail_provider") or config.SMTP_PROVIDER).strip().lower()
    smtp_host = str(active_settings.get("smtp_host") or config.SMTP_HOST).strip()
    smtp_port = int(active_settings.get("smtp_port") or config.SMTP_PORT)
    return {
        "env_file_present": config.ENV_PATH.exists(),
        "env_path": str(config.ENV_PATH),
        "smtp_provider": provider,
        "smtp_host": smtp_host,
        "smtp_port": smtp_port,
        "smtp_username_present": bool(config.SMTP_USERNAME.strip()),
        "smtp_password_present": bool(config.SMTP_PASSWORD.strip()),
        "smtp_from_present": bool(config.SMTP_FROM.strip()),
        "sender_email_effective": sender,
        "mail_ready": bool(sender and config.SMTP_USERNAME.strip() and config.SMTP_PASSWORD.strip()),
    }


def send_digest(
    recipient_ids: list[int] | None = None,
    include_attachments: bool | None = None,
    selected_bank_names: list[str] | None = None,
    skip_unchanged: bool = False,
) -> dict[str, Any]:
    try:
        return dispatch_digest(
            db,
            log_event,
            recipient_ids=recipient_ids,
            include_attachments=include_attachments,
            selected_bank_names=normalize_string_list(selected_bank_names) or None,
            auto_send=True,
            skip_unchanged_tenders=skip_unchanged,
        )
    except (EmailConfigurationError, WorkflowConfigurationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


def _set_scrape_state(
    *,
    running: bool,
    run_id: int | None = None,
    error: str | None = None,
    mode: str | None = None,
    step: str | None = None,
) -> None:
    scrape_state["running"] = running
    scrape_state["run_id"] = run_id
    scrape_state["error"] = error
    if mode is not None:
        scrape_state["mode"] = mode
    if step is not None:
        scrape_state["step"] = step
    if running:
        scrape_state["started_at"] = utc_now_iso()
    else:
        scrape_state["started_at"] = None
        scrape_state["current_page"] = None
        scrape_state["step"] = None


def _update_scrape_progress(progress: dict[str, Any]) -> None:
    scrape_state.update(progress)


def persist_tenders(tenders: list[dict[str, Any]]) -> dict[str, int]:
    created_count = 0
    updated_count = 0
    total_documents = 0
    parsed_documents = 0
    for tender in tenders:
        payload = dict(tender)
        documents = payload.pop("documents", [])
        payload.pop("_supporting_text", None)
        payload.pop("_primary_document_summary", None)
        saved = db.upsert_tender(payload, documents)
        created_count += int(saved["created"])
        updated_count += int(saved["updated"])
        total_documents += saved["document_count"]
        parsed_documents += saved["parsed_document_count"]
    return {
        "created_count": created_count,
        "updated_count": updated_count,
        "total_documents": total_documents,
        "parsed_documents": parsed_documents,
    }


def run_scrape_job(
    trigger_type: str,
    *,
    mode: str,
    send_email_after: bool,
    include_attachments: bool | None,
    selected_bank_names: list[str] | None,
    reset_checkpoint: bool = False,
    browser_visible: bool | None = None,
) -> None:
    with scrape_lock:
        if scrape_state["running"]:
            return
        _set_scrape_state(running=True, run_id=None, error=None, mode=mode, step="Starting")

    final_error = None
    try:
        result = execute_scrape_run(
            db,
            log_event,
            trigger_type=trigger_type,
            mode=mode,
            send_email_after=send_email_after,
            include_attachments=include_attachments,
            include_excel_attachment=db.get_settings().get("attach_excel_to_email", True),
            selected_bank_names=selected_bank_names,
            reset_checkpoint=reset_checkpoint,
            browser_visible=browser_visible,
            progress_callback=_update_scrape_progress,
        )
        scrape_state["run_id"] = result["run_id"]
    except Exception as exc:  # noqa: BLE001
        final_error = str(exc)
    finally:
        _set_scrape_state(running=False, run_id=None, error=final_error, mode=mode)


def start_background_scrape(
    trigger_type: str,
    *,
    mode: str,
    send_email_after: bool,
    include_attachments: bool | None = None,
    selected_bank_names: list[str] | None = None,
    reset_checkpoint: bool = False,
    browser_visible: bool | None = None,
) -> bool:
    with scrape_lock:
        if scrape_state["running"]:
            return False
    thread = threading.Thread(
        target=run_scrape_job,
        kwargs={
            "trigger_type": trigger_type,
            "mode": mode,
            "send_email_after": send_email_after,
            "include_attachments": include_attachments,
            "selected_bank_names": selected_bank_names,
            "reset_checkpoint": reset_checkpoint,
            "browser_visible": browser_visible,
        },
        daemon=True,
    )
    thread.start()
    return True


def scheduler_loop() -> None:
    while not scheduler_stop.wait(30):
        schedule = db.get_schedule()
        if not schedule.get("enabled") or scrape_state["running"]:
            continue

        now = datetime.now()
        run_time = schedule.get("run_time", "08:30")
        hour, minute = [int(item) for item in run_time.split(":")]
        frequency = str(schedule.get("frequency") or "daily").lower()
        mode = str(schedule.get("mode") or "central-full").lower()
        last_run_at = schedule.get("last_run_at")
        last_run = None
        if last_run_at:
            try:
                last_run = datetime.fromisoformat(last_run_at.replace("Z", ""))
            except ValueError:
                last_run = None

        if frequency == "hourly":
            if now.minute < minute:
                continue
            if last_run and last_run.year == now.year and last_run.month == now.month and last_run.day == now.day and last_run.hour == now.hour:
                continue
        elif frequency == "fortnightly":
            if (now.hour, now.minute) < (hour, minute):
                continue
            if last_run and now < (last_run + timedelta(days=14)):
                continue
        else:
            if last_run and last_run.date() == now.date():
                continue
            if (now.hour, now.minute) < (hour, minute):
                continue

        if mode not in config.SCHEDULE_MODES:
            continue

        start_background_scrape(
            "scheduled",
            mode=mode,
            send_email_after=bool(schedule.get("auto_send")),
            include_attachments=bool(schedule.get("attach_documents")),
            selected_bank_names=normalize_string_list(db.get_settings().get("selected_bank_names")),
        )


def compute_overview() -> dict[str, Any]:
    tenders = visible_tenders(limit=250)
    latest_run = db.get_latest_scrape_run() or {}
    email_logs = db.list_email_logs(limit=10)

    active_tenders = [
        item
        for item in tenders
        if item["status"] != "Archived" and item.get("metadata", {}).get("bank_name")
    ]
    top_orgs = Counter(
        (item.get("metadata", {}).get("bank_name") or item.get("organization"))
        for item in active_tenders
        if item.get("metadata", {}).get("bank_name") or item.get("organization")
    )
    category_counter = Counter(
        item.get("product_category") or item.get("tender_category") or "Unclassified"
        for item in active_tenders
    )

    expiring_soon = 0
    high_priority = 0
    parsed_documents = 0
    for tender in active_tenders:
        if tender.get("priority") == "High":
            high_priority += 1
        days_left = None
        if tender.get("closing_at"):
            days_left = (datetime.fromisoformat(tender["closing_at"]) - datetime.now()).days
        if days_left is not None and days_left <= 3:
            expiring_soon += 1
        parsed_documents += int(tender.get("parsed_document_count", 0))

    return {
        "cards": {
            "total_tenders": len(active_tenders),
            "new_since_last_run": latest_run.get("new_tender_count", 0),
            "high_priority": high_priority,
            "expiring_soon": expiring_soon,
            "pdfs_processed": parsed_documents,
            "emails_sent": sum(1 for item in email_logs if item["status"] == "sent"),
        },
        "top_organizations": [{"name": name, "count": count} for name, count in top_orgs.most_common(6)],
        "category_distribution": [{"name": name, "count": count} for name, count in category_counter.most_common(6)],
        "updated_count": sum(1 for item in active_tenders if item.get("is_updated")),
        "recent_tenders": active_tenders[:8],
    }


def build_run_status() -> dict[str, Any]:
    latest_run = db.get_latest_scrape_run() or {}
    email_logs = db.list_email_logs(limit=10)
    latest_email = email_logs[0] if email_logs else None
    settings = db.get_settings()
    mail_status = mail_environment_status(settings)
    banners: list[dict[str, str]] = []

    if scrape_state.get("running"):
        banners.append({"level": "info", "source": "scrape", "message": f"Scrape is running: {scrape_state.get('step') or 'working'}"})
    if latest_run.get("status") == "failed":
        banners.append({"level": "error", "source": "scrape", "message": str(latest_run.get("notes") or "Latest scrape failed.")})
    elif latest_run.get("status") == "partial_success":
        banners.append({"level": "warning", "source": "scrape", "message": str(latest_run.get("notes") or "Latest scrape completed with partial failures.")})

    if latest_email:
        if latest_email.get("status") == "failed":
            banners.append({"level": "error", "source": "email", "message": str(latest_email.get("error_message") or "Latest digest send failed.")})
        elif latest_email.get("status") == "skipped":
            banners.append({"level": "info", "source": "email", "message": str(latest_email.get("error_message") or "Latest digest was skipped.")})

    if not mail_status.get("mail_ready"):
        banners.append({"level": "warning", "source": "config", "message": "SMTP is not ready. Scheduled dispatch can prepare digests but cannot deliver mail."})

    return {
        "latest_run": latest_run,
        "latest_email": latest_email,
        "recent_runs": db.list_recent_scrape_runs(limit=10),
        "recent_email_logs": email_logs,
        "scrape_state": dict(scrape_state),
        "mail_status": mail_status,
        "banners": banners,
    }


def bootstrap_payload() -> dict[str, Any]:
    settings = db.get_settings()
    database_overview = db.database_overview(sorted(digest_selected_uid_set(settings)))
    return {
        "overview": compute_overview(),
        "settings": settings,
        "bank_catalog": config.bank_catalog_from_settings(settings),
        "schedule": db.get_schedule(),
        "recipients": db.list_recipients(),
        "watchlists": db.list_watchlists(),
        "latest_run": db.get_latest_scrape_run(),
        "recent_runs": db.list_recent_scrape_runs(limit=10),
        "logs": db.list_logs(limit=50),
        "email_logs": db.list_email_logs(limit=20),
        "database_overview": {
            **database_overview,
            "central_next_page": settings.get("central_next_page", 1),
            "central_total_pages": settings.get("central_total_pages", 0),
            "central_total_tenders": settings.get("central_total_tenders", 0),
        },
        "mail_status": mail_environment_status(settings),
        "scrape_state": dict(scrape_state),
        "run_status": build_run_status(),
    }


@asynccontextmanager
async def lifespan(_: FastAPI):
    global scheduler_thread
    if scheduler_thread is None or not scheduler_thread.is_alive():
        scheduler_stop.clear()
        scheduler_thread = threading.Thread(target=scheduler_loop, daemon=True)
        scheduler_thread.start()
    try:
        yield
    finally:
        scheduler_stop.set()


app = FastAPI(title="Tender Notifications API", version="3.1", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/bootstrap")
def get_bootstrap():
    return bootstrap_payload()


@app.get("/api/tenders")
def get_tenders(limit: int = Query(default=500, ge=1, le=2000)):
    return {"items": visible_tenders(limit=limit)}


@app.get("/api/tenders/recent")
def get_recent_tenders(
    kind: str = Query(default="new_24h"),
    limit: int = Query(default=100, ge=1, le=500),
):
    if kind not in RECENT_TENDER_BUCKETS:
        raise HTTPException(status_code=400, detail=f"Recent tender kind must be one of: {', '.join(RECENT_TENDER_BUCKETS)}.")
    return {
        "kind": kind,
        "items": list_recent_tender_bucket(db, kind=kind, limit=limit),
    }


@app.get("/api/tenders/recent-buckets")
def get_recent_tender_buckets(limit: int = Query(default=100, ge=1, le=500)):
    return {
        "definition": "Operational recent tender buckets used by the review queue.",
        "buckets": {
            bucket: list_recent_tender_bucket(db, kind=bucket, limit=limit)
            for bucket in RECENT_TENDER_BUCKETS
        },
    }


@app.get("/api/review-queue")
def get_review_queue(limit: int = Query(default=250, ge=1, le=1000)):
    return build_review_queue_payload(db, limit=limit)


@app.get("/api/dispatch/preview")
def get_dispatch_preview(
    selected_bank_names: list[str] | None = Query(default=None),
    skip_unchanged: bool = Query(default=False),
):
    settings = db.get_settings()
    bank_scope = normalize_string_list(selected_bank_names) or normalize_string_list(settings.get("selected_bank_names"))
    return build_dispatch_preview(
        db,
        log_event,
        include_attachments=settings.get("attach_documents_to_email", True),
        include_excel_attachment=settings.get("attach_excel_to_email", True),
        selected_bank_names=bank_scope or None,
        skip_unchanged_tenders=skip_unchanged,
    )


@app.get("/api/delivery-logs")
def get_delivery_logs(limit: int = Query(default=50, ge=1, le=200)):
    return {"items": db.list_email_logs(limit=limit)}


@app.get("/api/run-status")
def get_run_status():
    return build_run_status()


@app.get("/api/tenders/database")
def get_database_tenders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=75, ge=25, le=200),
    search: str = Query(default=""),
    source: str = Query(default="All"),
    scope: str = Query(default="All"),
    bank_name: str = Query(default=""),
    priority: str = Query(default="All"),
    status: str = Query(default="All"),
    document_state: str = Query(default="All"),
    opportunity_type: str = Query(default="All"),
    keyword: str = Query(default=""),
):
    return database_tenders(
        page=page,
        page_size=page_size,
        search=search,
        source=source,
        scope=scope,
        bank_name=bank_name or None,
        priority=priority,
        status=status,
        document_state=document_state,
        opportunity_type=opportunity_type,
        keyword=keyword,
    )


@app.get("/api/tenders/{tender_id}")
def get_tender(tender_id: int):
    tender = db.get_tender(tender_id)
    if tender is None:
        raise HTTPException(status_code=404, detail="Tender not found.")
    enriched = annotate_digest_selection(enrich_tender_detail_if_needed(tender), db.get_settings())
    return decorate_tender_lifecycle(enriched, selected_uids=digest_selected_uid_set(db.get_settings()))


@app.patch("/api/tenders/{tender_id}")
def update_tender_workflow(tender_id: int, payload: TenderWorkflowUpdate):
    if payload.status is not None and payload.status not in config.APP_STATUSES:
        raise HTTPException(status_code=400, detail="Unknown tender status.")
    tender = db.update_tender_workflow(tender_id, status=payload.status, notes=payload.notes)
    if tender is None:
        raise HTTPException(status_code=404, detail="Tender not found.")
    if payload.digest_selected is not None:
        settings = db.get_settings()
        selected_uids = digest_selected_uid_set(settings)
        tender_uid = tender.get("tender_uid")
        if payload.digest_selected:
            selected_uids.add(tender_uid)
        else:
            selected_uids.discard(tender_uid)
        db.save_settings({"digest_selected_uids": sorted(selected_uids)})
    updated = annotate_digest_selection(db.get_tender(tender_id), db.get_settings())
    return decorate_tender_lifecycle(updated, selected_uids=digest_selected_uid_set(db.get_settings()))


@app.post("/api/scrape/run")
def trigger_scrape(payload: ScrapeRequest | None = None):
    selected_bank_names = normalize_string_list(payload.selected_bank_names if payload else None)
    send_email_after = bool(payload.send_email_after) if payload else False
    mode = (payload.mode if payload and payload.mode else "central-batch").strip().lower()
    if mode not in config.SCHEDULE_MODES:
        raise HTTPException(status_code=400, detail="Unknown scrape mode.")
    reset_checkpoint = bool(payload.reset_checkpoint) if payload else False
    browser_visible = payload.browser_visible if payload else None
    started = start_background_scrape(
        "manual",
        mode=mode,
        send_email_after=send_email_after,
        selected_bank_names=selected_bank_names or None,
        reset_checkpoint=reset_checkpoint,
        browser_visible=browser_visible,
    )
    if not started:
        return {"status": "already-running"}
    return {"status": "started"}


@app.post("/api/email/digest")
def send_email_digest(payload: DigestRequest):
    return send_digest(
        payload.recipient_ids,
        payload.include_attachments,
        normalize_string_list(payload.selected_bank_names),
        bool(payload.skip_unchanged),
    )


@app.get("/api/email/digest/export")
def export_digest_register(selected_bank_names: list[str] | None = Query(default=None)):
    settings = db.get_settings()
    bank_scope = normalize_string_list(selected_bank_names) or normalize_string_list(settings.get("selected_bank_names"))
    digest_payload = gather_digest_tenders(
        db,
        log_event,
        limit=80,
        settings=settings,
        selected_bank_names=bank_scope or None,
    )
    workbook_bytes = build_digest_workbook(digest_payload["items"])
    return StreamingResponse(
        BytesIO(workbook_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{digest_workbook_filename()}"'},
    )


@app.get("/api/settings")
def get_settings():
    return db.get_settings()


@app.put("/api/settings")
def update_settings(payload: SettingsUpdate):
    updates = payload.model_dump(exclude_none=True)
    for key in (
        "bank_keywords",
        "bank_org_keywords",
        "strategic_keywords",
        "consulting_include_keywords",
        "consulting_exclude_keywords",
        "selected_bank_names",
        "digest_selected_uids",
    ):
        if key in updates:
            updates[key] = normalize_string_list(updates[key])
    if "custom_bank_catalog" in updates:
        updates["custom_bank_catalog"] = normalize_custom_bank_catalog(updates["custom_bank_catalog"])
    return db.save_settings(updates)


@app.get("/api/schedule")
def get_schedule():
    return db.get_schedule()


@app.put("/api/schedule")
def update_schedule(payload: ScheduleUpdate):
    updates = payload.model_dump(exclude_none=True)
    if "run_time" in updates:
        ensure_schedule_time(updates["run_time"])
    if "frequency" in updates:
        updates["frequency"] = str(updates["frequency"]).lower()
        ensure_schedule_frequency(updates["frequency"])
    if "mode" in updates:
        updates["mode"] = str(updates["mode"]).lower()
        ensure_schedule_mode(updates["mode"])
    return db.save_schedule(updates)


@app.get("/api/recipients")
def get_recipients():
    return {"items": db.list_recipients()}


@app.post("/api/recipients")
def save_recipient(payload: RecipientPayload):
    return db.save_recipient(payload.model_dump())


@app.delete("/api/recipients/{recipient_id}")
def delete_recipient(recipient_id: int):
    db.delete_recipient(recipient_id)
    return {"status": "deleted"}


@app.get("/api/watchlists")
def get_watchlists():
    return {"items": db.list_watchlists()}


@app.post("/api/watchlists")
def save_watchlist(payload: WatchlistPayload):
    data = payload.model_dump()
    data["keywords"] = normalize_string_list(data["keywords"])
    data["org_keywords"] = normalize_string_list(data["org_keywords"])
    data["strategic_keywords"] = normalize_string_list(data["strategic_keywords"])
    data["recipient_emails"] = normalize_string_list(data["recipient_emails"])
    return db.save_watchlist(data)


@app.delete("/api/watchlists/{watchlist_id}")
def delete_watchlist(watchlist_id: int):
    db.delete_watchlist(watchlist_id)
    return {"status": "deleted"}


@app.get("/api/logs")
def get_logs(limit: int = Query(default=200, ge=1, le=500)):
    return {"items": db.list_logs(limit=limit)}


@app.get("/api/scrape/preview")
def get_scrape_preview():
    if not config.AUTOMATION_PREVIEW_PATH.exists():
        raise HTTPException(status_code=404, detail="No automation preview is available yet.")
    return FileResponse(config.AUTOMATION_PREVIEW_PATH, media_type="image/png", filename="central-preview.png")


@app.get("/api/documents/{document_id}/download")
def download_document(document_id: int):
    document = db.get_document(document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    local_path = document.get("local_path")
    if local_path and os.path.exists(local_path):
        return FileResponse(local_path, filename=Path(local_path).name)
    external = document.get("download_url") or document.get("source_url")
    if external:
        return RedirectResponse(external)
    raise HTTPException(status_code=404, detail="Document file is not available.")


@app.get("/api/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
