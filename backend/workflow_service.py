from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

import requests

import central_crawler
import config
import scraper
from database import Database, utc_now_iso
from email_service import EmailConfigurationError, build_digest_email_package, send_digest_email


RECENT_TENDER_BUCKETS = ("new_24h", "updated_since_last_success", "due_next_7d")

REVIEW_REASON_LABELS = {
    "new_24h": "New in last 24 hours",
    "updated_since_last_success": "Updated since last successful run",
    "due_next_7d": "Due in next 7 days",
    "manual_shortlist": "Explicitly shortlisted",
    "workflow_reviewed": "Already reviewed",
    "workflow_interested": "Marked interested",
    "workflow_submitted": "Marked submitted",
    "high_priority": "High priority",
}

REVIEW_QUEUE_DEFINITION = {
    "rule": (
        "Review Queue contains bank-matched tenders that are not archived or closed and satisfy at least one of: "
        "new in last 24 hours, updated since the last successful run, due in next 7 days, explicitly shortlisted, "
        "marked Interested/Submitted, or currently High priority."
    ),
    "shortlist_rule": (
        "Notification Digest uses the explicit shortlist when one exists. Otherwise it uses Interested/Submitted items, "
        "recent buckets, and High priority items, then suppresses already-dispatched unchanged tenders during scheduled sends."
    ),
}


class WorkflowConfigurationError(RuntimeError):
    pass


def normalize_string_list(values: list[str] | None) -> list[str]:
    if not values:
        return []
    cleaned = [item.strip() for item in values if item and item.strip()]
    return list(dict.fromkeys(cleaned))


def digest_selected_uid_set(settings: dict[str, Any] | None = None) -> set[str]:
    active_settings = settings or {}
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
    if tender.get("shortlisted_for_digest"):
        score += 35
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


def visible_tenders(db: Database, *, limit: int = 500, settings: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    active_settings = settings or db.get_settings()
    selected_uids = digest_selected_uid_set(active_settings)
    items = db.list_bank_tenders(limit=min(5000, max(limit * 20, 1000)))
    filtered = [
        item
        for item in items
        if item.get("metadata", {}).get("bank_name") and scraper.tender_matches_focus(item, active_settings)
    ]
    results = dedupe_review_tenders(filtered)
    results.sort(
        key=lambda item: (
            item.get("priority") != "High",
            item.get("closing_at") or "9999-12-31T00:00:00",
            item.get("title") or "",
        )
    )
    annotated = annotate_digest_selection_list(results[:limit], active_settings)
    return [decorate_tender_lifecycle(item, selected_uids=selected_uids) for item in annotated]


def tender_needs_detail_enrichment(tender: dict[str, Any]) -> bool:
    if not tender or tender.get("source_portal") != "CPPP Central Listing":
        return False
    metadata = tender.get("metadata", {}) or {}
    return not metadata.get("detail_sections")


def enrich_tender_detail_if_needed(
    db: Database,
    log: Callable[[str, str, dict[str, Any] | None], None],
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
        detail_data, _, detail_text = scraper.fetch_central_tender_detail(session, tender, log)
    except Exception as exc:  # noqa: BLE001
        log(
            "scraper",
            "Central tender detail enrichment failed",
            {"tender_id": tender.get("id"), "detail_url": tender.get("detail_url"), "error": str(exc)},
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
    scraper.summarize_tender(merged, settings=active_settings, log=log)
    if "Central listing discovery only" in (merged.get("risk_flags") or []):
        merged["risk_flags"] = [flag for flag in merged["risk_flags"] if flag != "Central listing discovery only"]

    persisted = db.refresh_tender_details(int(merged["id"]), merged)
    return persisted or merged


def _bank_scope_lookup(selected_bank_names: list[str] | None, settings: dict[str, Any]) -> set[str]:
    scoped_names = normalize_string_list(selected_bank_names) or normalize_string_list(settings.get("selected_bank_names"))
    return {item.lower() for item in scoped_names}


def _matches_bank_scope(tender: dict[str, Any], bank_lookup: set[str]) -> bool:
    if not bank_lookup:
        return True
    bank_name = (tender.get("metadata", {}).get("bank_name") or "").strip().lower()
    return bank_name in bank_lookup


def _bucket_reason_codes(item: dict[str, Any], recent_reason_map: dict[str, set[str]], selected_uids: set[str]) -> list[str]:
    codes = list(recent_reason_map.get(item.get("tender_uid"), set()))
    status = str(item.get("status") or "New")
    if item.get("tender_uid") in selected_uids:
        codes.append("manual_shortlist")
    if status == "Reviewed":
        codes.append("workflow_reviewed")
    elif status == "Interested":
        codes.append("workflow_interested")
    elif status == "Submitted":
        codes.append("workflow_submitted")
    if item.get("priority") == "High":
        codes.append("high_priority")
    return list(dict.fromkeys(codes))


def _is_shortlisted_for_digest(item: dict[str, Any], reason_codes: list[str], selected_uids: set[str]) -> bool:
    status = str(item.get("status") or "New")
    if status in {"Archived", "Not Relevant"}:
        return False
    if selected_uids:
        # An explicit shortlist should fully control the digest when the user has curated one.
        return item.get("tender_uid") in selected_uids
    if status in {"Interested", "Submitted"}:
        return True
    recent_codes = {"new_24h", "updated_since_last_success", "due_next_7d"}
    return bool(set(reason_codes) & recent_codes or item.get("priority") == "High")


def _review_reason_labels(reason_codes: list[str]) -> list[str]:
    return [REVIEW_REASON_LABELS[code] for code in reason_codes if code in REVIEW_REASON_LABELS]


def _why_matched_line(tender: dict[str, Any], review_reasons: list[str]) -> str:
    reasons = list(tender.get("relevance_reasons") or [])
    watchlists = list(tender.get("matched_watchlists") or [])
    parts: list[str] = []
    if reasons:
        parts.append(", ".join(reasons[:4]))
    if watchlists:
        parts.append(f"Watchlists: {', '.join(watchlists[:3])}")
    if review_reasons:
        parts.append(f"Review queue: {', '.join(review_reasons[:3])}")
    return "; ".join(parts) or "Matched bank relevance rules and current review queue criteria."


def _is_closed_tender(tender: dict[str, Any]) -> bool:
    closing_at = tender.get("closing_at")
    if not closing_at:
        return False
    try:
        return datetime.fromisoformat(str(closing_at).replace("Z", "")) < datetime.now()
    except ValueError:
        return False


def workflow_stage_for_tender(tender: dict[str, Any], selected_uids: set[str] | None = None) -> str:
    selected_uids = selected_uids or set()
    status = str(tender.get("status") or "New")
    document_count = int(tender.get("document_count") or 0)
    parsed_document_count = int(tender.get("parsed_document_count") or 0)
    metadata = tender.get("metadata", {}) or {}

    # This stage model is intentionally operational rather than purely editorial.
    # It answers "where is this tender in the pipeline?" even when the manual status is unchanged.
    if status in {"Archived", "Not Relevant"}:
        return "archived"
    if _is_closed_tender(tender):
        return "closed"
    if tender.get("last_dispatched_at") and tender.get("last_digest_hash") and not tender.get("is_updated"):
        return "dispatched"
    if (
        tender.get("tender_uid") in selected_uids
        or status in {"Interested", "Submitted"}
        or tender.get("shortlisted_for_digest")
    ):
        return "shortlisted"
    if parsed_document_count > 0:
        return "docs_parsed"
    if document_count > 0 or tender.get("document_status") not in {None, "", "pending"}:
        return "docs_pending"
    if metadata.get("detail_enriched") or tender.get("source_portal") == "ePublishing" or tender.get("summary_status") == "detail-ready":
        return "enriched"
    return "discovered"


def decorate_tender_lifecycle(
    tender: dict[str, Any],
    *,
    selected_uids: set[str] | None = None,
) -> dict[str, Any]:
    payload = dict(tender)
    payload["lifecycle_stage"] = workflow_stage_for_tender(payload, selected_uids=selected_uids)
    return payload


def _dispatch_urgency_bucket(tender: dict[str, Any]) -> str:
    days_left = scraper.days_until(tender.get("closing_at"))
    if days_left is None:
        return "no_deadline"
    if days_left < 0:
        return "closed"
    if days_left == 0:
        return "due_today"
    if days_left <= 3:
        return "due_1_3"
    if days_left <= 7:
        return "due_4_7"
    return "later"


def digest_dispatch_hash(tender: dict[str, Any]) -> str:
    return scraper.stable_hash(
        {
            "tender_uid": tender.get("tender_uid"),
            "source_hash": tender.get("source_hash"),
            "priority": tender.get("priority"),
            "status": tender.get("status"),
            "urgency_bucket": _dispatch_urgency_bucket(tender),
            "summary_business": tender.get("summary_business"),
            "scope_summary": tender.get("scope_summary"),
            "eligibility_summary": tender.get("eligibility_summary"),
            "recommended_action": tender.get("recommended_action"),
            "why_matched": tender.get("why_matched"),
            "document_url": tender.get("primary_document_url"),
            "detail_url": tender.get("detail_url"),
        }
    )


def _split_dispatch_candidates(
    tenders: list[dict[str, Any]],
    *,
    skip_unchanged_tenders: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not skip_unchanged_tenders:
        return tenders, []

    dispatchable: list[dict[str, Any]] = []
    suppressed: list[dict[str, Any]] = []
    for tender in tenders:
        digest_hash = digest_dispatch_hash(tender)
        payload = {**tender, "dispatch_digest_hash": digest_hash}
        if tender.get("last_digest_hash") and tender.get("last_dispatched_at") and tender.get("last_digest_hash") == digest_hash:
            payload["dispatch_skip_reason"] = "unchanged_since_last_dispatch"
            suppressed.append(payload)
            continue
        dispatchable.append(payload)
    return dispatchable, suppressed


def _queue_sort_key(item: dict[str, Any]) -> tuple[Any, ...]:
    return (
        not item.get("shortlisted_for_digest"),
        item.get("priority") != "High",
        item.get("closing_at") or "9999-12-31T00:00:00",
        -(int(item.get("relevance_score", 0))),
        item.get("title") or "",
    )


def list_recent_tender_bucket(
    db: Database,
    *,
    kind: str,
    limit: int = 100,
    settings: dict[str, Any] | None = None,
    selected_bank_names: list[str] | None = None,
) -> list[dict[str, Any]]:
    active_settings = settings or db.get_settings()
    bank_lookup = _bank_scope_lookup(selected_bank_names, active_settings)
    items = db.list_recent_tenders(kind=kind, limit=limit)
    selected_uids = digest_selected_uid_set(active_settings)
    results: list[dict[str, Any]] = []
    for item in items:
        if not _matches_bank_scope(item, bank_lookup):
            continue
        reason_codes = [kind]
        if item.get("tender_uid") in selected_uids:
            reason_codes.append("manual_shortlist")
        payload = annotate_digest_selection(item, active_settings) or dict(item)
        payload["review_reason_codes"] = reason_codes
        payload["review_reasons"] = _review_reason_labels(reason_codes)
        payload["review_bucket"] = kind
        payload["shortlisted_for_digest"] = _is_shortlisted_for_digest(payload, reason_codes, selected_uids)
        payload["why_matched"] = _why_matched_line(payload, payload["review_reasons"])
        payload["days_left"] = scraper.days_until(payload.get("closing_at"))
        results.append(decorate_tender_lifecycle(payload, selected_uids=selected_uids))
    return results


def build_review_queue(
    db: Database,
    *,
    limit: int = 250,
    settings: dict[str, Any] | None = None,
    selected_bank_names: list[str] | None = None,
) -> dict[str, Any]:
    active_settings = settings or db.get_settings()
    bank_lookup = _bank_scope_lookup(selected_bank_names, active_settings)
    selected_uids = digest_selected_uid_set(active_settings)

    recent_reason_map: dict[str, set[str]] = {}
    bucket_items: dict[str, list[dict[str, Any]]] = {}
    for bucket in RECENT_TENDER_BUCKETS:
        items = list_recent_tender_bucket(
            db,
            kind=bucket,
            limit=max(limit, 150),
            settings=active_settings,
            selected_bank_names=selected_bank_names,
        )
        bucket_items[bucket] = dedupe_review_tenders(items)[: min(limit, 120)]
        for item in items:
            recent_reason_map.setdefault(item.get("tender_uid"), set()).add(bucket)

    queue_items: list[dict[str, Any]] = []
    for item in visible_tenders(db, limit=max(limit * 6, 900), settings=active_settings):
        if not _matches_bank_scope(item, bank_lookup):
            continue
        # The queue is intentionally narrower than the full registry: only recent, manual,
        # workflow-marked, or high-priority items should drive review and digest work.
        reason_codes = _bucket_reason_codes(item, recent_reason_map, selected_uids)
        if not reason_codes:
            continue
        payload = annotate_digest_selection(item, active_settings) or dict(item)
        payload["review_reason_codes"] = reason_codes
        payload["review_reasons"] = _review_reason_labels(reason_codes)
        payload["review_bucket"] = next((bucket for bucket in RECENT_TENDER_BUCKETS if bucket in reason_codes), "manual")
        payload["shortlisted_for_digest"] = _is_shortlisted_for_digest(payload, reason_codes, selected_uids)
        payload["why_matched"] = _why_matched_line(payload, payload["review_reasons"])
        payload["days_left"] = scraper.days_until(payload.get("closing_at"))
        queue_items.append(decorate_tender_lifecycle(payload, selected_uids=selected_uids))

    deduped_queue = dedupe_review_tenders(queue_items)
    deduped_queue.sort(key=_queue_sort_key)
    return {
        "items": deduped_queue[:limit],
        "definition": dict(REVIEW_QUEUE_DEFINITION),
        "counts": {
            "total": len(deduped_queue),
            "shortlisted": sum(1 for item in deduped_queue if item.get("shortlisted_for_digest")),
            "new_24h": len(bucket_items["new_24h"]),
            "updated_since_last_success": len(bucket_items["updated_since_last_success"]),
            "due_next_7d": len(bucket_items["due_next_7d"]),
        },
        "bucket_items": bucket_items,
        "bank_scope": normalize_string_list(selected_bank_names) or normalize_string_list(active_settings.get("selected_bank_names")),
    }


def active_recipient_emails(db: Database, recipient_ids: list[int] | None = None) -> list[str]:
    recipients = db.list_recipients()
    if recipient_ids:
        recipients = [item for item in recipients if item["id"] in recipient_ids]
    return [item["email"] for item in recipients if item["active"]]


def mail_environment_status(db: Database, settings: dict[str, Any] | None = None) -> dict[str, Any]:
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


def persist_tenders(db: Database, tenders: list[dict[str, Any]]) -> dict[str, int]:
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


def gather_digest_tenders(
    db: Database,
    log: Callable[[str, str, dict[str, Any] | None], None],
    *,
    limit: int = 80,
    settings: dict[str, Any] | None = None,
    selected_bank_names: list[str] | None = None,
) -> dict[str, Any]:
    active_settings = settings or db.get_settings()
    review_queue = build_review_queue(
        db,
        limit=max(limit * 3, 180),
        settings=active_settings,
        selected_bank_names=selected_bank_names,
    )
    watchlists = db.list_watchlists()
    shortlisted = [item for item in review_queue["items"] if item.get("shortlisted_for_digest")]
    results: list[dict[str, Any]] = []
    for queue_item in shortlisted:
        detail = db.get_tender(queue_item["id"])
        if detail is None or detail.get("status") in {"Archived", "Not Relevant"}:
            continue
        detail = enrich_tender_detail_if_needed(db, log, detail, settings=active_settings, watchlists=watchlists)
        if detail is None:
            continue
        payload = annotate_digest_selection(detail, active_settings) or dict(detail)
        payload["review_reason_codes"] = list(queue_item.get("review_reason_codes", []))
        payload["review_reasons"] = list(queue_item.get("review_reasons", []))
        payload["review_bucket"] = queue_item.get("review_bucket")
        payload["shortlisted_for_digest"] = True
        payload["why_matched"] = _why_matched_line(payload, payload["review_reasons"])
        payload["days_left"] = scraper.days_until(payload.get("closing_at"))
        results.append(decorate_tender_lifecycle(payload, selected_uids=digest_selected_uid_set(active_settings)))

    results = dedupe_review_tenders(results)
    results.sort(key=_queue_sort_key)
    return {
        "items": results[:limit],
        "review_queue": review_queue,
    }


def build_dispatch_preview(
    db: Database,
    log: Callable[[str, str, dict[str, Any] | None], None],
    *,
    recipient_ids: list[int] | None = None,
    include_attachments: bool | None = None,
    include_excel_attachment: bool | None = None,
    selected_bank_names: list[str] | None = None,
    limit: int = 80,
    skip_unchanged_tenders: bool = False,
) -> dict[str, Any]:
    settings = db.get_settings()
    digest_payload = gather_digest_tenders(
        db,
        log,
        limit=limit,
        settings=settings,
        selected_bank_names=selected_bank_names,
    )
    all_tenders = digest_payload["items"]
    dispatchable, suppressed = _split_dispatch_candidates(all_tenders, skip_unchanged_tenders=skip_unchanged_tenders)
    recipients = active_recipient_emails(db, recipient_ids)
    include_pdf_attachments = settings.get("attach_documents_to_email", True) if include_attachments is None else include_attachments
    include_excel = settings.get("attach_excel_to_email", True) if include_excel_attachment is None else include_excel_attachment
    package = build_digest_email_package(
        settings=settings,
        recipients=recipients,
        tenders=dispatchable,
        include_attachments=bool(include_pdf_attachments),
        include_excel_attachment=bool(include_excel),
        materialize_workbook=False,
    )
    return {
        "definition": dict(REVIEW_QUEUE_DEFINITION),
        "review_queue": digest_payload["review_queue"],
        "items": dispatchable,
        "suppressed_items": suppressed,
        "counts": {
            "shortlisted": len(all_tenders),
            "dispatchable": len(dispatchable),
            "suppressed_unchanged": len(suppressed),
            "attachment_count": package["attachment_count"],
        },
        "subject": package["subject"],
        "recipients": recipients,
    }


def dispatch_digest(
    db: Database,
    log: Callable[[str, str, dict[str, Any] | None], None],
    *,
    recipient_ids: list[int] | None = None,
    include_attachments: bool | None = None,
    include_excel_attachment: bool | None = None,
    selected_bank_names: list[str] | None = None,
    auto_send: bool = True,
    limit: int = 80,
    skip_unchanged_tenders: bool = False,
) -> dict[str, Any]:
    settings = db.get_settings()
    include_pdf_attachments = settings.get("attach_documents_to_email", True) if include_attachments is None else include_attachments
    include_excel = settings.get("attach_excel_to_email", True) if include_excel_attachment is None else include_excel_attachment
    preview = build_dispatch_preview(
        db,
        log,
        recipient_ids=recipient_ids,
        include_attachments=include_attachments,
        include_excel_attachment=include_excel_attachment,
        selected_bank_names=selected_bank_names,
        limit=limit,
        skip_unchanged_tenders=skip_unchanged_tenders,
    )
    tenders = preview["items"]
    recipients = preview["recipients"]
    package = None
    try:
        package = build_digest_email_package(
            settings=settings,
            recipients=recipients,
            tenders=tenders,
            include_attachments=bool(include_pdf_attachments),
            include_excel_attachment=bool(include_excel),
            materialize_workbook=False,
        )
    except Exception as exc:  # noqa: BLE001
        db.record_email_log(
            subject="Tender Digest",
            recipients=recipients,
            tender_count=len(tenders),
            attachment_count=0,
            status="failed",
            error_message=f"Digest packaging failed: {exc}",
        )
        raise

    if not tenders and not settings.get("send_empty_digest"):
        db.record_email_log(
            subject=package["subject"],
            recipients=recipients,
            tender_count=0,
            attachment_count=package["attachment_count"],
            status="skipped",
            error_message=(
                "No changed shortlisted tenders needed dispatch."
                if preview["counts"]["suppressed_unchanged"]
                else "No shortlisted tenders matched the current digest scope."
            ),
        )
        raise WorkflowConfigurationError(
            "No changed shortlisted tenders need dispatch."
            if preview["counts"]["suppressed_unchanged"]
            else "No shortlisted tenders are available for the digest yet."
        )

    if auto_send and not recipients:
        db.record_email_log(
            subject=package["subject"],
            recipients=[],
            tender_count=len(tenders),
            attachment_count=package["attachment_count"],
            status="failed",
            error_message="No active recipients are configured.",
        )
        raise WorkflowConfigurationError("Add at least one active recipient before sending email.")

    if not auto_send:
        db.record_email_log(
            subject=package["subject"],
            recipients=recipients,
            tender_count=len(tenders),
            attachment_count=package["attachment_count"],
            status="prepared",
            error_message="auto_send disabled",
        )
        log(
            "email",
            "Tender digest prepared without delivery",
            {
                "recipients": recipients,
                "tender_count": len(tenders),
                "attachment_count": package["attachment_count"],
                "suppressed_unchanged": preview["counts"]["suppressed_unchanged"],
            },
        )
        return {
            "status": "prepared",
            "subject": package["subject"],
            "recipients": recipients,
            "tender_count": len(tenders),
            "attachment_count": package["attachment_count"],
            "review_queue": preview["review_queue"],
            "suppressed_unchanged": preview["counts"]["suppressed_unchanged"],
        }

    try:
        result = send_digest_email(
            settings=settings,
            recipients=recipients,
            tenders=tenders,
            include_attachments=bool(include_pdf_attachments),
            include_excel_attachment=bool(include_excel),
        )
    except EmailConfigurationError as exc:
        db.record_email_log(
            subject=package["subject"],
            recipients=recipients,
            tender_count=len(tenders),
            attachment_count=package["attachment_count"],
            status="failed",
            error_message=str(exc),
        )
        raise
    except Exception as exc:  # noqa: BLE001
        db.record_email_log(
            subject=package["subject"],
            recipients=recipients,
            tender_count=len(tenders),
            attachment_count=package["attachment_count"],
            status="failed",
            error_message=f"Digest send failed before SMTP completion: {exc}",
        )
        raise

    db.record_email_log(
        subject=result["subject"],
        recipients=result["recipients"],
        tender_count=len(tenders),
        attachment_count=result["attachment_count"],
        status="sent",
    )
    sent_at = utc_now_iso()
    db.mark_tenders_dispatched(
        [
            {
                "tender_id": item["id"],
                "digest_hash": item.get("dispatch_digest_hash") or digest_dispatch_hash(item),
                "sent_at": sent_at,
            }
            for item in tenders
        ]
    )
    log(
        "email",
        "Tender digest sent",
        {
            "recipients": result["recipients"],
            "attachments": result["attachment_count"],
            "tender_count": len(tenders),
            "suppressed_unchanged": preview["counts"]["suppressed_unchanged"],
        },
    )
    return {
        "status": "sent",
        "tender_count": len(tenders),
        "review_queue": preview["review_queue"],
        "suppressed_unchanged": preview["counts"]["suppressed_unchanged"],
        **result,
    }


def execute_scrape_run(
    db: Database,
    log: Callable[[str, str, dict[str, Any] | None], None],
    *,
    trigger_type: str,
    mode: str,
    send_email_after: bool,
    include_attachments: bool | None,
    include_excel_attachment: bool | None,
    selected_bank_names: list[str] | None,
    reset_checkpoint: bool = False,
    browser_visible: bool | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    # Both the API and the headless scheduler call this function so scrape bookkeeping stays identical.
    if mode not in config.SCHEDULE_MODES:
        raise WorkflowConfigurationError(f"Unknown scrape mode: {mode}")

    run_id = db.create_scrape_run(trigger_type)
    log("scraper", "Tender scrape started", {"trigger": trigger_type, "run_id": run_id, "mode": mode})

    try:
        settings = db.get_settings()
        watchlists = db.list_watchlists()

        if reset_checkpoint and mode in {"central-batch", "central-full"}:
            settings = db.save_settings({"central_next_page": 1})

        if mode in {"central-batch", "central-full"}:
            crawl_mode = "full" if mode == "central-full" else "batch"
            incremental_state = db.incremental_crawl_state()
            if progress_callback is not None:
                progress_callback({"step": "Crawling central listing pages"})
            central_result = central_crawler.collect_central_tenders(
                settings,
                watchlists,
                log,
                crawl_mode=crawl_mode,
                progress_callback=progress_callback,
                browser_visible_override=browser_visible,
                known_tender_uids=incremental_state["known_tender_uids"],
                latest_published_at=incremental_state["latest_published_at"],
            )
            central_saved = persist_tenders(db, central_result["tenders"])
            settings = db.save_settings(
                {
                    "central_next_page": central_result["next_page"],
                    "central_total_pages": central_result["total_pages_available"],
                    "central_total_tenders": central_result["total_tenders_available"],
                }
            )

            if progress_callback is not None:
                progress_callback({"step": "Refreshing bank detail pages"})
            enrichment_result = scraper.collect_bank_tenders(settings, watchlists, log, selected_bank_names=selected_bank_names)
            enrichment_saved = persist_tenders(db, enrichment_result["tenders"])
            scrape_status = "partial_success" if (central_result["total_failed"] + enrichment_result["total_failed"]) > 0 else "success"

            finished_payload = {
                "finished_at": utc_now_iso(),
                "status": scrape_status,
                "pages_scanned": central_result["pages_scanned"],
                "rows_scanned": central_result["rows_scanned"],
                "candidate_count": central_result["candidate_count"],
                "total_bank_related": enrichment_result["total_bank_related"],
                "new_tender_count": central_saved["created_count"] + enrichment_saved["created_count"],
                "updated_tender_count": central_saved["updated_count"] + enrichment_saved["updated_count"],
                "total_documents": enrichment_saved["total_documents"],
                "parsed_documents": enrichment_saved["parsed_documents"],
                "total_failed": central_result["total_failed"] + enrichment_result["total_failed"],
                "notes": (
                    f"Central {'full crawl' if mode == 'central-full' else 'newest-first batch'} pages "
                    f"{central_result['batch_start_page']}-{central_result['batch_end_page']} "
                    f"of {central_result['total_pages_available']} scanned "
                    f"({central_result['rows_scanned']} rows, stop: {central_result['stop_reason']}, next page {central_result['next_page']}). "
                    f"Relevant bank enrichment refreshed {enrichment_result['total_bank_related']} consulting tenders."
                ),
            }
        else:
            if progress_callback is not None:
                progress_callback({"step": "Refreshing bank detail pages"})
            result = scraper.collect_bank_tenders(settings, watchlists, log, selected_bank_names=selected_bank_names)
            saved = persist_tenders(db, result["tenders"])
            scrape_status = "partial_success" if result["total_failed"] > 0 else "success"
            finished_payload = {
                "finished_at": utc_now_iso(),
                "status": scrape_status,
                "pages_scanned": result["pages_scanned"],
                "rows_scanned": result["rows_scanned"],
                "candidate_count": result["candidate_count"],
                "total_bank_related": result["total_bank_related"],
                "new_tender_count": saved["created_count"],
                "updated_tender_count": saved["updated_count"],
                "total_documents": saved["total_documents"],
                "parsed_documents": saved["parsed_documents"],
                "total_failed": result["total_failed"],
                "notes": f"Stored {result['total_bank_related']} consulting-fit bank tenders from the ePublishing bank pages.",
            }

        db.finish_scrape_run(run_id, finished_payload)
        db.save_schedule({"last_run_at": utc_now_iso(), "last_status": finished_payload["status"]})
        log(
            "scraper",
            "Tender scrape completed",
            {
                "run_id": run_id,
                "mode": mode,
                "new": finished_payload["new_tender_count"],
                "updated": finished_payload["updated_tender_count"],
                "documents": finished_payload["total_documents"],
            },
        )

        email_result = None
        if send_email_after:
            try:
                email_result = dispatch_digest(
                    db,
                    log,
                    include_attachments=include_attachments,
                    include_excel_attachment=include_excel_attachment,
                    selected_bank_names=selected_bank_names,
                    auto_send=True,
                    skip_unchanged_tenders=trigger_type in {"scheduled", "scheduled-task"},
                )
            except (EmailConfigurationError, WorkflowConfigurationError) as exc:
                log("email", "Notification send failed after scrape", {"detail": str(exc)}, level="ERROR")
                email_result = {"status": "failed", "error": str(exc)}

        return {
            "run_id": run_id,
            "scrape_run": finished_payload,
            "email_result": email_result,
        }
    except Exception as exc:  # noqa: BLE001
        message = str(exc)
        db.finish_scrape_run(
            run_id,
            {
                "finished_at": utc_now_iso(),
                "status": "failed",
                "pages_scanned": 0,
                "rows_scanned": 0,
                "candidate_count": 0,
                "total_bank_related": 0,
                "new_tender_count": 0,
                "updated_tender_count": 0,
                "total_documents": 0,
                "parsed_documents": 0,
                "total_failed": 1,
                "notes": message,
            },
        )
        db.save_schedule({"last_run_at": utc_now_iso(), "last_status": "failed"})
        log("scraper", "Tender scrape failed", {"run_id": run_id, "mode": mode, "error": message}, level="ERROR")
        raise
