from __future__ import annotations

import html
import mimetypes
import os
import smtplib
from datetime import datetime
from email.message import EmailMessage
from io import BytesIO
from pathlib import Path
from typing import Any

import config
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from scraper import clean_text, translate_text_to_english


class EmailConfigurationError(RuntimeError):
    pass


ASK_PATTERNS = [
    ("Consultant appointment", ("appointment of consultant", "engagement of consultant")),
    ("Bidder selection", ("selection of bidder", "selection of agency", "selection of service provider", "selection of cert-in empaneled bidder")),
    ("Insurance cover", ("insurance policy", "indemnity insurance", "all risk", "terrorism insurance")),
    ("Empanelment", ("empanelment",)),
    ("EOI response", ("expression of interest", "eoi")),
    ("Security audit", ("cyber security audit", "information security audit", "security audit")),
    ("Audit / assessment", ("assessment", "evaluation", "audit")),
    ("Policy implementation", ("implementation of guidelines", "expected credit loss", "policy section")),
    ("RFP response", ("request for proposal", "rfp")),
    ("Tender response", ("tender",)),
]


def _ensure_email_configuration(settings: dict[str, Any]) -> tuple[str, int, str, str, str]:
    host = str(settings.get("smtp_host") or config.SMTP_HOST).strip()
    port = int(settings.get("smtp_port") or config.SMTP_PORT)
    sender = str(settings.get("sender_email") or config.SMTP_FROM or config.SMTP_USERNAME).strip()
    username = config.SMTP_USERNAME.strip()
    password = config.SMTP_PASSWORD.strip()

    if not sender:
        raise EmailConfigurationError("Configure `EPROC_SMTP_FROM` or `sender_email` before sending email.")
    if not username:
        raise EmailConfigurationError("Configure `EPROC_SMTP_USERNAME` in backend/.env before sending email.")
    if not password:
        raise EmailConfigurationError("Configure `EPROC_SMTP_PASSWORD` in backend/.env before sending email.")
    return host, port, sender, username, password


def _safe_filename(name: str) -> str:
    return "".join(ch if ch.isalnum() or ch in {" ", ".", "_", "-"} else "_" for ch in name).strip() or "document"


def _priority_weight(value: str | None) -> int:
    if value == "High":
        return 3
    if value == "Medium":
        return 2
    return 1


def _build_subject(tenders: list[dict[str, Any]]) -> str:
    high_priority = sum(1 for item in tenders if item.get("priority") == "High")
    banks = {(_bank_name(item)) for item in tenders if _bank_name(item) != "Unmapped"}
    return (
        f"Tender Digest | {datetime.now().strftime('%d %b %Y')} | "
        f"{len(tenders)} tenders | {high_priority} high priority | {len(banks)} banks"
    )


def _bank_name(tender: dict[str, Any]) -> str:
    return str(tender.get("metadata", {}).get("bank_name") or tender.get("organization") or "Unmapped")


def _days_left(deadline_value: Any) -> int | None:
    raw = str(deadline_value or "").strip()
    if not raw:
        return None
    try:
        deadline = datetime.fromisoformat(raw.replace("Z", ""))
    except ValueError:
        return None
    return (deadline.date() - datetime.now().date()).days


def _why_matched(tender: dict[str, Any]) -> str:
    value = str(tender.get("why_matched") or "").strip()
    if value:
        return translate_text_to_english(value)

    parts: list[str] = []
    reasons = tender.get("relevance_reasons") or []
    if reasons:
        parts.append(", ".join(str(reason) for reason in reasons[:4]))
    watchlists = tender.get("matched_watchlists") or []
    if watchlists:
        parts.append(f"Watchlists: {', '.join(str(name) for name in watchlists[:3])}")
    review_reasons = tender.get("review_reasons") or []
    if review_reasons:
        parts.append(f"Queue: {', '.join(str(label) for label in review_reasons[:3])}")
    return "; ".join(parts) or "Matched bank relevance scoring and active review queue criteria."


def _document_link(tender: dict[str, Any]) -> str:
    return (
        str(tender.get("primary_document_url") or "").strip()
        or str(tender.get("document_page_url") or "").strip()
        or str((tender.get("metadata", {}) or {}).get("issuer_portal_url") or "").strip()
    )


def _source_link(tender: dict[str, Any]) -> str:
    return str(tender.get("detail_url") or tender.get("listing_url") or "").strip()


def _recommendation(tender: dict[str, Any]) -> str:
    return translate_text_to_english(tender.get("recommended_action") or "Review and qualify for fit.")


def _link_html(url: str, label: str) -> str:
    safe_url = html.escape(url)
    safe_label = html.escape(label)
    if not safe_url:
        return "N/A"
    return f'<a href="{safe_url}" style="color:#0F4C81;text-decoration:none;font-weight:600;">{safe_label}</a>'


def _grouped_tenders(tenders: list[dict[str, Any]]) -> list[tuple[str, list[tuple[str, list[dict[str, Any]]]]]]:
    grouped: dict[str, dict[str, list[dict[str, Any]]]] = {}
    ordered = sorted(
        tenders,
        key=lambda item: (
            -_priority_weight(item.get("priority")),
            _days_left(item.get("closing_at")) if _days_left(item.get("closing_at")) is not None else 9999,
            _bank_name(item),
            item.get("title") or "",
        ),
    )
    for tender in ordered:
        priority = str(tender.get("priority") or "Low")
        bank_name = _bank_name(tender)
        grouped.setdefault(priority, {}).setdefault(bank_name, []).append(tender)

    ordered_groups: list[tuple[str, list[tuple[str, list[dict[str, Any]]]]]] = []
    for priority in ("High", "Medium", "Low"):
        banks = grouped.get(priority, {})
        if not banks:
            continue
        ordered_groups.append((priority, sorted(banks.items(), key=lambda item: item[0])))
    return ordered_groups


def _key_date_pairs(tender: dict[str, Any]) -> list[tuple[str, str]]:
    pairs = [
        ("Published", _format_datetime(tender.get("published_at"))),
        ("Document Start", _format_datetime(tender.get("document_start_at"))),
        ("Document End", _format_datetime(tender.get("document_end_at"))),
        ("Bid Start", _format_datetime(tender.get("bid_start_at"))),
        ("Deadline", _format_datetime(tender.get("closing_at"))),
        ("Bid Opening", _format_datetime(tender.get("opening_at"))),
    ]
    return [(label, value) for label, value in pairs if value != "N/A"]


def _project_type(tender: dict[str, Any]) -> str:
    return (
        tender.get("metadata", {}).get("opportunity_type")
        or tender.get("product_category")
        or tender.get("tender_category")
        or "Unclassified"
    )


def _tender_ask(tender: dict[str, Any]) -> str:
    title = str(tender.get("title") or "").strip().lower()
    for label, patterns in ASK_PATTERNS:
        if any(pattern in title for pattern in patterns):
            return label
    recommended_action = str(tender.get("recommended_action") or "").strip()
    if recommended_action:
        return recommended_action
    return _project_type(tender)


def _format_datetime(value: Any) -> str:
    raw = str(value or "").strip()
    if not raw:
        return "N/A"
    try:
        return datetime.fromisoformat(raw.replace("Z", "")).strftime("%d %b %Y, %I:%M %p")
    except ValueError:
        return raw


def _format_amount(value: Any) -> str:
    if value in (None, "", "N/A"):
        return "N/A"
    try:
        return f"{float(value):,.0f}"
    except (TypeError, ValueError):
        return str(value)


def _deadline_status(deadline_value: Any) -> dict[str, str]:
    raw = str(deadline_value or "").strip()
    if not raw:
        return {"label": "No deadline", "text": "#6B7280", "background": "#F3F4F6", "border": "#E5E7EB"}
    try:
        deadline = datetime.fromisoformat(raw.replace("Z", ""))
    except ValueError:
        return {"label": raw, "text": "#2D2D2D", "background": "#F7F7F7", "border": "#E5E5E5"}

    days_left = (deadline.date() - datetime.now().date()).days
    if days_left < 0:
        return {"label": f"Overdue by {abs(days_left)}d", "text": "#B42318", "background": "#FEECEC", "border": "#F7C9C6"}
    if days_left == 0:
        return {"label": "Due today", "text": "#B42318", "background": "#FEECEC", "border": "#F7C9C6"}
    if days_left <= 2:
        return {"label": f"{days_left}d left", "text": "#B42318", "background": "#FEECEC", "border": "#F7C9C6"}
    if days_left <= 5:
        return {"label": f"{days_left}d left", "text": "#9A6700", "background": "#FFF4D6", "border": "#F8D98F"}
    return {"label": f"{days_left}d left", "text": "#1F6D48", "background": "#E8F4ED", "border": "#BFE0CC"}


def _best_summary(tender: dict[str, Any]) -> str:
    summary = tender.get("pdf_summary") or tender.get("summary_business") or tender.get("summary_short") or "No summary generated."
    return translate_text_to_english(summary)


def _best_eligibility(tender: dict[str, Any]) -> str:
    return translate_text_to_english(tender.get("eligibility_summary") or "Not extracted.")


def _best_scope(tender: dict[str, Any]) -> str:
    return translate_text_to_english(tender.get("scope_summary") or "Not extracted.")


def _has_attachable_pdf(tender: dict[str, Any]) -> bool:
    for document in tender.get("documents", []):
        local_path = document.get("local_path") or ""
        if not local_path or not os.path.exists(local_path):
            continue
        if document.get("parse_status") in {"failed", "unavailable"}:
            continue
        if Path(local_path).suffix.lower() == ".pdf":
            return True
    return False


def _digest_workbook_filename() -> str:
    return f"tender_notification_register_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"


def digest_workbook_filename() -> str:
    return _digest_workbook_filename()


def _digest_rows(tenders: list[dict[str, Any]]) -> list[list[str]]:
    rows: list[list[str]] = []
    ordered = sorted(
        tenders,
        key=lambda item: (
            -_priority_weight(item.get("priority")),
            _days_left(item.get("closing_at")) if _days_left(item.get("closing_at")) is not None else 9999,
            _bank_name(item),
            item.get("title") or "",
        ),
    )
    for tender in ordered:
        deadline_state = _deadline_status(tender.get("closing_at"))
        key_dates = " | ".join(f"{label}: {value}" for label, value in _key_date_pairs(tender))
        rows.append(
            [
                str(tender.get("title") or ""),
                str(_bank_name(tender)),
                str(_project_type(tender)),
                str(_tender_ask(tender)),
                str(_format_datetime(tender.get("bid_start_at") or tender.get("document_start_at") or tender.get("published_at"))),
                str(_format_datetime(tender.get("closing_at"))),
                str(deadline_state["label"]),
                str(tender.get("priority") or ""),
                str(_days_left(tender.get("closing_at")) if _days_left(tender.get("closing_at")) is not None else "N/A"),
                str(tender.get("tender_ref_no") or tender.get("tender_external_id") or ""),
                str(tender.get("relevance_score") or ""),
                str(_why_matched(tender)),
                str(_best_summary(tender)),
                str(_best_eligibility(tender)),
                str(_best_scope(tender)),
                str(key_dates),
                str(_document_link(tender) or "N/A"),
                str(_source_link(tender) or "N/A"),
                str(_recommendation(tender)),
                str(tender.get("status") or ""),
            ]
        )
    return rows


def build_digest_workbook(tenders: list[dict[str, Any]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Tender Register"

    headers = [
        "Tender",
        "Bank",
        "Project Type",
        "Tender Ask",
        "Start / Publish",
        "Deadline",
        "Deadline Status",
        "Priority",
        "Days Left",
        "Reference",
        "Relevance Score",
        "Why Matched",
        "Summary",
        "Eligibility",
        "Scope",
        "Key Dates",
        "Document Link",
        "Source Link",
        "Recommendation",
        "Workflow Status",
    ]
    sheet.append(headers)
    for row in _digest_rows(tenders):
        sheet.append(row)

    header_fill = PatternFill(fill_type="solid", fgColor="D04A02")
    header_font = Font(color="FFFFFF", bold=True)
    wrap_alignment = Alignment(vertical="top", wrap_text=True)

    for cell in sheet[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = wrap_alignment

    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = wrap_alignment

    column_widths = {
        1: 42,
        2: 24,
        3: 24,
        4: 22,
        5: 20,
        6: 20,
        7: 18,
        8: 12,
        9: 12,
        10: 22,
        11: 16,
        12: 36,
        13: 48,
        14: 34,
        15: 34,
        16: 40,
        17: 34,
        18: 34,
        19: 30,
        20: 18,
    }
    for index, width in column_widths.items():
        sheet.column_dimensions[get_column_letter(index)].width = width

    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions

    meta_sheet = workbook.create_sheet("Digest Info")
    meta_sheet.append(["Generated At", datetime.now().strftime("%d %b %Y %I:%M %p")])
    meta_sheet.append(["Tender Count", len(tenders)])
    meta_sheet.append(["High Priority", sum(1 for item in tenders if item.get("priority") == "High")])
    meta_sheet.append(["PDF Ready", sum(1 for item in tenders if item.get("parsed_document_count"))])
    for row in meta_sheet.iter_rows():
        for cell in row:
            cell.alignment = wrap_alignment
    meta_sheet.column_dimensions["A"].width = 20
    meta_sheet.column_dimensions["B"].width = 32

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _build_plain_text(tenders: list[dict[str, Any]]) -> str:
    lines = [
        "PwC E-Procurement Digest",
        f"Generated: {datetime.now().strftime('%d %b %Y %I:%M %p')}",
        "Included: Excel tender register when enabled, plus selected PDFs within configured limits.",
        "",
    ]
    if not tenders:
        lines.append("No tenders matched the current shortlist.")
        return "\n".join(lines)

    for priority, bank_groups in _grouped_tenders(tenders):
        lines.append(f"{priority} Priority")
        lines.append("-" * len(f"{priority} Priority"))
        for bank_name, bank_tenders in bank_groups:
            lines.append(f"Bank: {bank_name}")
            for index, tender in enumerate(bank_tenders, start=1):
                deadline_state = _deadline_status(tender.get("closing_at"))
                days_left = _days_left(tender.get("closing_at"))
                key_dates = "; ".join(f"{label}: {value}" for label, value in _key_date_pairs(tender))
                lines.extend(
                    [
                        f"  {index}. {tender.get('title')}",
                        f"     Project Type: {_project_type(tender)}",
                        f"     Tender Ask: {_tender_ask(tender)}",
                        f"     Reference: {tender.get('tender_ref_no') or tender.get('tender_external_id') or 'N/A'}",
                        f"     Deadline: {_format_datetime(tender.get('closing_at'))} ({deadline_state['label']}, days left: {days_left if days_left is not None else 'N/A'})",
                        f"     Why Matched: {_why_matched(tender)}",
                        f"     Business Summary: {_best_summary(tender)}",
                        f"     Scope Summary: {_best_scope(tender)}",
                        f"     Eligibility Summary: {_best_eligibility(tender)}",
                        f"     Key Dates: {key_dates or 'N/A'}",
                        f"     Document Link: {_document_link(tender) or 'N/A'}",
                        f"     Source Link: {_source_link(tender) or 'N/A'}",
                        f"     Recommendation: {_recommendation(tender)}",
                        *_plain_text_detail_sections(tender),
                        "",
                    ]
                )
            lines.append("")
    return "\n".join(lines)


def _chunk_pairs(pairs: list[dict[str, str]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for index in range(0, len(pairs), 2):
        rows.append({"pairs": pairs[index : index + 2]})
    return rows


def _fallback_detail_sections(tender: list[dict[str, Any]] | dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(tender, dict):
        return []
    metadata = tender.get("metadata", {}) or {}
    raw_fields = metadata.get("raw_fields", {}) or {}

    def raw_or_value(label: str, value: Any, *, formatter=None) -> str:
        raw_value = raw_fields.get(label)
        if raw_value not in (None, ""):
            return str(raw_value)
        if value in (None, ""):
            return ""
        return formatter(value) if formatter else str(value)

    sections: list[dict[str, Any]] = []
    organisation_pairs = [
        {"label": "Organisation Name", "value": raw_or_value("Organisation Name", tender.get("organization"))},
        {"label": "Organisation Type", "value": raw_or_value("Organisation Type", tender.get("organization_type"))},
    ]
    organisation_pairs = [pair for pair in organisation_pairs if pair["value"]]
    if organisation_pairs:
        sections.append({"title": "Organisation Details", "rows": _chunk_pairs(organisation_pairs)})

    tender_pairs = [
        {"label": "Tender Title", "value": raw_or_value("Tender Title", tender.get("title"))},
        {"label": "Tender Reference Number", "value": raw_or_value("Tender Reference Number", tender.get("tender_ref_no") or tender.get("tender_external_id"))},
        {"label": "Tender Type", "value": raw_or_value("Tender Type", tender.get("tender_type"))},
        {"label": "Tender Category", "value": raw_or_value("Tender Category", tender.get("tender_category"))},
        {"label": "Product Category", "value": raw_or_value("Product Category", tender.get("product_category"))},
        {"label": "Product Sub-Category", "value": raw_or_value("Product Sub-Category", tender.get("product_sub_category"))},
        {"label": "Tender Fee", "value": raw_or_value("Tender Fee", tender.get("tender_fee"), formatter=_format_amount)},
        {"label": "EMD", "value": raw_or_value("EMD", tender.get("emd_amount"), formatter=_format_amount)},
        {"label": "Location", "value": raw_or_value("Location", tender.get("location"))},
    ]
    tender_pairs = [pair for pair in tender_pairs if pair["value"]]
    if tender_pairs:
        sections.append({"title": "Tender Details", "rows": _chunk_pairs(tender_pairs)})

    critical_pairs = [
        {"label": "ePublished Date", "value": raw_or_value("ePublished Date", tender.get("published_at"), formatter=_format_datetime)},
        {"label": "Bid Opening Date", "value": raw_or_value("Bid Opening Date", tender.get("opening_at"), formatter=_format_datetime)},
        {"label": "Document Download Start Date", "value": raw_or_value("Document Download Start Date", tender.get("document_start_at"), formatter=_format_datetime)},
        {"label": "Document Download End Date", "value": raw_or_value("Document Download End Date", tender.get("document_end_at"), formatter=_format_datetime)},
        {"label": "Bid Submission Start Date", "value": raw_or_value("Bid Submission Start Date", tender.get("bid_start_at"), formatter=_format_datetime)},
        {"label": "Bid Submission End Date", "value": raw_or_value("Bid Submission End Date", tender.get("closing_at"), formatter=_format_datetime)},
    ]
    critical_pairs = [pair for pair in critical_pairs if pair["value"]]
    if critical_pairs:
        sections.append({"title": "Critical Dates", "rows": _chunk_pairs(critical_pairs)})

    work_rows: list[dict[str, Any]] = []
    work_description = raw_or_value("Work Description", tender.get("work_description"))
    if work_description:
        work_rows.append({"pairs": [{"label": "Work Description", "value": work_description}]})
    tender_document = raw_or_value("Tender Document", metadata.get("issuer_portal_url") or metadata.get("tender_document_url"))
    if tender_document:
        work_rows.append({"pairs": [{"label": "Tender Document", "value": tender_document}]})
    if work_rows:
        sections.append({"title": "Work Details", "rows": work_rows})

    authority_pairs = [
        {"label": "Name", "value": raw_or_value("Name", tender.get("contact_name"))},
        {"label": "Address", "value": raw_or_value("Address", tender.get("contact_address"))},
    ]
    authority_pairs = [pair for pair in authority_pairs if pair["value"]]
    if authority_pairs:
        sections.append({"title": "Tender Inviting Authority Details", "rows": _chunk_pairs(authority_pairs)})
    return sections


def _detail_sections(tender: dict[str, Any]) -> list[dict[str, Any]]:
    metadata = tender.get("metadata", {}) or {}
    sections = metadata.get("detail_sections") or []
    return sections if sections else _fallback_detail_sections(tender)


def _detail_value_html(pair: dict[str, Any], esc) -> str:
    translated_value = translate_text_to_english(pair.get("value") or "")
    href = str(pair.get("href") or "").strip()
    if not href and translated_value.startswith(("http://", "https://")):
        href = translated_value
    if href:
        return _link_html(href, translated_value or "open")
    return esc(translated_value)


def _render_detail_sections(tender: dict[str, Any], esc) -> str:
    sections = _detail_sections(tender)
    if not sections:
        return ""

    blocks: list[str] = []
    for section in sections:
        rows_html: list[str] = []
        for row in section.get("rows", []):
            note = row.get("note")
            if note:
                rows_html.append(
                    f"""
                    <tr>
                      <td colspan="4" style="padding:10px 12px;border-bottom:1px solid #E9EAEC;color:#6B7280;font-size:12px;line-height:1.55;background:#FFFDFB;">
                        {esc(note)}
                      </td>
                    </tr>
                    """
                )
                continue

            pairs = list(row.get("pairs", []))[:2]
            while len(pairs) < 2:
                pairs.append({"label": "", "value": ""})
            rows_html.append(
                f"""
                <tr>
                  <td style="width:22%;padding:10px 12px;border-bottom:1px solid #E9EAEC;background:#FFF7F2;color:#7A3713;font-weight:700;font-size:12px;">{esc(pairs[0].get('label'))}</td>
                  <td style="width:28%;padding:10px 12px;border-bottom:1px solid #E9EAEC;color:#2D2D2D;font-size:12px;line-height:1.55;">{_detail_value_html(pairs[0], esc)}</td>
                  <td style="width:22%;padding:10px 12px;border-bottom:1px solid #E9EAEC;background:#FFF7F2;color:#7A3713;font-weight:700;font-size:12px;">{esc(pairs[1].get('label'))}</td>
                  <td style="width:28%;padding:10px 12px;border-bottom:1px solid #E9EAEC;color:#2D2D2D;font-size:12px;line-height:1.55;">{_detail_value_html(pairs[1], esc)}</td>
                </tr>
                """
            )

        blocks.append(
            f"""
            <div style="margin-top:14px;border:1px solid #E5E5E5;background:#FFFFFF;">
              <div style="padding:10px 14px;background:#D04A02;color:#FFFFFF;font-size:13px;font-weight:700;letter-spacing:0.02em;">{esc(section.get('title'))}</div>
              <table style="width:100%;border-collapse:collapse;">
                <tbody>{''.join(rows_html)}</tbody>
              </table>
            </div>
            """
        )
    return "".join(blocks)


def _plain_text_detail_sections(tender: dict[str, Any]) -> list[str]:
    sections = _detail_sections(tender)
    if not sections:
        return []

    lines = ["     Tender Detail Extract:"]
    for section in sections:
        title = str(section.get("title") or "").strip()
        if title:
            lines.append(f"       [{title}]")
        for row in section.get("rows", []):
            note = clean_text(row.get("note"))
            if note:
                lines.append(f"       {translate_text_to_english(note)}")
                continue
            for pair in row.get("pairs", []):
                label = clean_text(pair.get("label"))
                value = translate_text_to_english(pair.get("value") or "")
                if not label or not value:
                    continue
                lines.append(f"       {label}: {value}")
    return lines


def _pdf_status_label(tender: dict[str, Any], *, include_attachments: bool) -> str:
    has_usable_pdf = any(
        str(document.get("local_path") or "").lower().endswith(".pdf")
        and document.get("parse_status") not in {"failed", "unavailable"}
        for document in tender.get("documents", [])
    )
    if include_attachments and has_usable_pdf:
        return "Attached if within limits"
    return "Link + summary"


def _build_html(tenders: list[dict[str, Any]], settings: dict[str, Any], *, include_attachments: bool) -> str:
    def esc(value: Any) -> str:
        return html.escape(str(value or ""))

    summary_cards = [
        ("Total", str(len(tenders))),
        ("High Priority", str(sum(1 for item in tenders if item.get("priority") == "High"))),
        ("PDF Ready", str(sum(1 for item in tenders if item.get("parsed_document_count")))),
    ]
    summary_html = "".join(
        f"""
        <div style="flex:1;min-width:160px;border:1px solid #D4D7DC;background:#FFFFFF;padding:16px 18px;">
          <div style="font-size:11px;text-transform:uppercase;letter-spacing:0.12em;color:#6B7280;">{label}</div>
          <div style="margin-top:10px;font-size:26px;font-weight:700;color:#D04A02;">{value}</div>
        </div>
        """
        for label, value in summary_cards
    )

    dashboard_url = str(settings.get("dashboard_url") or "").strip()
    ordered = sorted(
        tenders,
        key=lambda item: (
            -_priority_weight(item.get("priority")),
            _days_left(item.get("closing_at")) if _days_left(item.get("closing_at")) is not None else 9999,
            _bank_name(item),
            item.get("title") or "",
        ),
    )
    rows_html = "".join(
        f"""
        <tr>
          <td style="padding:16px 12px;border-bottom:1px solid #E5E7EB;vertical-align:top;color:#10263F;line-height:1.55;font-weight:600;">{esc(tender.get('title'))}</td>
          <td style="padding:16px 12px;border-bottom:1px solid #E5E7EB;vertical-align:top;color:#2D2D2D;line-height:1.55;">{esc(_bank_name(tender))}</td>
          <td style="padding:16px 12px;border-bottom:1px solid #E5E7EB;vertical-align:top;color:#2D2D2D;line-height:1.55;">{esc(_project_type(tender))}</td>
          <td style="padding:16px 12px;border-bottom:1px solid #E5E7EB;vertical-align:top;color:#2D2D2D;line-height:1.55;">{esc(_format_datetime(tender.get('bid_start_at') or tender.get('document_start_at') or tender.get('published_at')))}</td>
          <td style="padding:16px 12px;border-bottom:1px solid #E5E7EB;vertical-align:top;">
            <div style="color:{_deadline_status(tender.get('closing_at'))['text']};font-weight:700;line-height:1.5;">{esc(_format_datetime(tender.get('closing_at')))}</div>
            <div style="display:inline-block;margin-top:6px;padding:4px 10px;border-radius:999px;border:1px solid {_deadline_status(tender.get('closing_at'))['border']};background:{_deadline_status(tender.get('closing_at'))['background']};color:{_deadline_status(tender.get('closing_at'))['text']};font-size:12px;">{esc(_deadline_status(tender.get('closing_at'))['label'])}</div>
          </td>
          <td style="padding:16px 12px;border-bottom:1px solid #E5E7EB;vertical-align:top;color:#2D2D2D;line-height:1.55;">{esc(tender.get('priority') or 'Low')}</td>
          <td style="padding:16px 12px;border-bottom:1px solid #E5E7EB;vertical-align:top;color:#2D2D2D;line-height:1.55;">{esc(_pdf_status_label(tender, include_attachments=include_attachments))}</td>
        </tr>
        """
        for tender in ordered
    )

    def render_tender_block(tender: dict[str, Any]) -> str:
        detail_sections_html = _render_detail_sections(tender, esc)
        return f"""
        <div style="margin-top:16px;padding-top:16px;border-top:1px solid #E5E7EB;">
          <div style="font-size:15px;font-weight:700;color:#10263F;">{esc(tender.get('title'))}</div>
          <div style="margin-top:6px;color:#5B6573;font-size:13px;">{esc(_bank_name(tender))} | {esc(_tender_ask(tender))}</div>
          <div style="margin-top:8px;color:#2D2D2D;font-size:13px;line-height:1.65;"><strong>Why matched:</strong> {esc(_why_matched(tender))}</div>
          <div style="margin-top:6px;color:#2D2D2D;font-size:13px;line-height:1.65;"><strong>Summary:</strong> {esc(_best_summary(tender))}</div>
          <div style="margin-top:6px;color:#2D2D2D;font-size:13px;line-height:1.65;">
            <strong>Links:</strong> Document {_link_html(_document_link(tender), 'open')} | Source {_link_html(_source_link(tender), 'open')}
          </div>
          {f'<div style="margin-top:14px;"><div style="font-size:14px;font-weight:700;color:#142434;">Tender Detail Extract</div>{detail_sections_html}</div>' if detail_sections_html else ''}
        </div>
        """

    highlight_blocks = "".join(render_tender_block(tender) for tender in ordered)

    return f"""
    <html>
      <body style="margin:0;padding:14px;background:#F2F2F2;font-family:Aptos,Segoe UI,Arial,sans-serif;color:#2D2D2D;">
        <div style="max-width:1200px;margin:0 auto;background:#FFFFFF;border:1px solid #D4D4D4;">
          <div style="padding:26px 28px 22px;">
            <div style="font-size:12px;letter-spacing:0.16em;text-transform:uppercase;color:#5B6573;">PwC E-Procurement</div>
            <div style="margin-top:14px;font-size:32px;font-weight:700;color:#142434;">Tender Notifications Digest</div>
            <div style="margin-top:12px;color:#5B6573;font-size:14px;">Generated on {datetime.now().strftime('%d %B %Y %I:%M %p')}</div>
          </div>
          <div style="height:4px;background:#D04A02;"></div>

          <div style="padding:24px 28px 30px;">
            <div style="display:flex;gap:0;flex-wrap:wrap;max-width:550px;">{summary_html}</div>
            {f'<div style="margin-top:22px;color:#44515F;font-size:14px;">Open dashboard: <a href="{html.escape(dashboard_url)}" style="color:#D04A02;text-decoration:none;">{html.escape(dashboard_url)}</a></div>' if dashboard_url else ''}
            <div style="margin-top:18px;border:1px solid #E5E7EB;background:#FFFFFF;">
              <table style="width:100%;border-collapse:collapse;">
                <thead>
                  <tr style="background:#F4E9DF;">
                    <th style="padding:12px;border-bottom:1px solid #E5E7EB;text-align:left;font-size:13px;color:#142434;">Tender</th>
                    <th style="padding:12px;border-bottom:1px solid #E5E7EB;text-align:left;font-size:13px;color:#142434;">Bank</th>
                    <th style="padding:12px;border-bottom:1px solid #E5E7EB;text-align:left;font-size:13px;color:#142434;">Project Type</th>
                    <th style="padding:12px;border-bottom:1px solid #E5E7EB;text-align:left;font-size:13px;color:#142434;">Start / Publish</th>
                    <th style="padding:12px;border-bottom:1px solid #E5E7EB;text-align:left;font-size:13px;color:#142434;">Deadline</th>
                    <th style="padding:12px;border-bottom:1px solid #E5E7EB;text-align:left;font-size:13px;color:#142434;">Priority</th>
                    <th style="padding:12px;border-bottom:1px solid #E5E7EB;text-align:left;font-size:13px;color:#142434;">PDF</th>
                  </tr>
                </thead>
                <tbody>{rows_html or '<tr><td colspan="7" style="padding:18px;color:#5B6573;">No tenders matched the current shortlist.</td></tr>'}</tbody>
              </table>
            </div>

            {f'<div style="margin-top:20px;padding:18px 20px;border:1px solid #E5E7EB;background:#FFFFFF;"><div style="font-size:16px;font-weight:700;color:#142434;">Tender Notes And Detail Extract</div>{highlight_blocks}</div>' if highlight_blocks else ''}
          </div>
        </div>
      </body>
    </html>
    """


def _collect_attachments(
    tenders: list[dict[str, Any]],
    *,
    include_attachments: bool,
    max_attachments: int,
    max_total_bytes: int,
    max_single_bytes: int | None,
) -> list[Path]:
    if not include_attachments:
        return []

    picked: list[Path] = []
    used_paths: set[str] = set()
    total_bytes = 0
    ordered = sorted(tenders, key=lambda item: (_priority_weight(item.get("priority")), item.get("relevance_score", 0)), reverse=True)
    for tender in ordered:
        for document in tender.get("documents", []):
            local_path = document.get("local_path")
            if not local_path or not os.path.exists(local_path):
                continue
            if document.get("parse_status") in {"failed", "unavailable"}:
                continue
            path = Path(local_path)
            if path.suffix.lower() != ".pdf":
                continue
            path_key = str(path.resolve())
            if path_key in used_paths:
                continue
            size = path.stat().st_size
            if max_single_bytes is not None and size > max_single_bytes:
                continue
            if len(picked) >= max_attachments:
                return picked
            # Skip oversize files and continue searching so smaller PDFs still attach.
            if total_bytes + size > max_total_bytes:
                continue
            picked.append(path)
            used_paths.add(path_key)
            total_bytes += size
    return picked


def build_digest_email_package(
    *,
    settings: dict[str, Any],
    recipients: list[str],
    tenders: list[dict[str, Any]],
    include_attachments: bool,
    include_excel_attachment: bool,
    materialize_workbook: bool = True,
) -> dict[str, Any]:
    # Package assembly is split out so dry runs and scheduled previews use the same subject,
    # HTML, workbook, and attachment-count logic as a real send.
    pdf_attachments = _collect_attachments(
        tenders,
        include_attachments=include_attachments,
        max_attachments=int(settings.get("max_email_attachments", 4)),
        max_total_bytes=int(float(settings.get("max_email_attachment_mb", 18)) * 1024 * 1024),
        max_single_bytes=int(float(settings.get("max_single_email_attachment_mb", 8)) * 1024 * 1024),
    )
    workbook_bytes = build_digest_workbook(tenders) if include_excel_attachment and materialize_workbook else None
    return {
        "subject": _build_subject(tenders),
        "recipients": recipients,
        "plain_text": _build_plain_text(tenders),
        "html_body": _build_html(tenders, settings, include_attachments=include_attachments),
        "pdf_attachments": pdf_attachments,
        "workbook_bytes": workbook_bytes,
        "attachment_count": len(pdf_attachments) + (1 if include_excel_attachment else 0),
    }


def send_digest_email(
    *,
    settings: dict[str, Any],
    recipients: list[str],
    tenders: list[dict[str, Any]],
    include_attachments: bool,
    include_excel_attachment: bool,
) -> dict[str, Any]:
    if not recipients:
        raise EmailConfigurationError("Add at least one active recipient before sending a digest.")

    host, port, sender, username, password = _ensure_email_configuration(settings)
    package = build_digest_email_package(
        settings=settings,
        recipients=recipients,
        tenders=tenders,
        include_attachments=include_attachments,
        include_excel_attachment=include_excel_attachment,
    )

    message = EmailMessage()
    message["Subject"] = package["subject"]
    message["From"] = sender
    message["To"] = ", ".join(recipients)
    message.set_content(package["plain_text"])
    message.add_alternative(package["html_body"], subtype="html")

    if package["workbook_bytes"] is not None:
        message.add_attachment(
            package["workbook_bytes"],
            maintype="application",
            subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename=_digest_workbook_filename(),
        )

    for path in package["pdf_attachments"]:
        mime_type, _ = mimetypes.guess_type(path.name)
        maintype, subtype = (mime_type or "application/octet-stream").split("/", 1)
        with path.open("rb") as file_obj:
            message.add_attachment(
                file_obj.read(),
                maintype=maintype,
                subtype=subtype,
                filename=_safe_filename(path.name),
            )

    try:
        with smtplib.SMTP(host, port, timeout=30) as server:
            if config.SMTP_USE_TLS:
                server.starttls()
            server.login(username, password)
            server.send_message(message)
    except smtplib.SMTPAuthenticationError as exc:
        provider = str(settings.get("mail_provider") or config.SMTP_PROVIDER).strip().lower()
        if provider == "outlook":
            raise EmailConfigurationError(
                "SMTP login failed. Microsoft 365 / Exchange Online must allow authenticated SMTP for this mailbox. "
                "Conditional Access, MFA, or tenant-level SMTP AUTH disablement can block delivery. "
                "Use a permitted relay or service account if your company blocks direct SMTP auth."
            ) from exc
        raise EmailConfigurationError(
            "SMTP login failed. Gmail usually requires a valid App Password and 2-Step Verification. "
            "Check EPROC_SMTP_USERNAME / EPROC_SMTP_PASSWORD in backend/.env and restart the backend."
        ) from exc
    except smtplib.SMTPException as exc:
        raise EmailConfigurationError(f"SMTP delivery failed: {exc}") from exc
    except OSError as exc:
        raise EmailConfigurationError(f"SMTP connection failed: {exc}") from exc

    return {
        "subject": package["subject"],
        "recipients": recipients,
        "attachment_count": package["attachment_count"],
    }
