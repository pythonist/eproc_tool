from __future__ import annotations

import base64
import hashlib
import io
import os
import re
import time
import zipfile
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urljoin, urlparse

import numpy as np
import requests
from bs4 import BeautifulSoup
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader
try:
    from deep_translator import GoogleTranslator
except ImportError:  # pragma: no cover - optional runtime dependency
    GoogleTranslator = None

import config


CPPP_BASE_URL = "https://eprocure.gov.in"
CENTRAL_LISTING_URL = f"{CPPP_BASE_URL}/cppp/latestactivetendersnew/cpppdata"
EPUBLISH_HOME = f"{CPPP_BASE_URL}/epublish/app"
EPUBLISH_ORGANISATION_URL = f"{EPUBLISH_HOME}?page=FrontEndTendersByOrganisation&service=page"
EPUBLISH_DIRECTORY_ROW_SELECTOR = "tr[id^='informal_']"
WEAK_BANK_TERMS = {"financial", "finance", "audit"}
WORKS_EXCLUDE_TERMS = {
    "architect",
    "electrical",
    "civil",
    "furnishing",
    "interior",
    "premises",
    "lease",
    "plumbing",
    "carpentry",
    "ac work",
    "air conditioning",
    "furniture",
    "cabling",
}
TECH_EXCLUDE_TERMS = {
    "desktop",
    "printer",
    "scanner",
    "passbook",
    "server",
    "storage",
    "network",
    "switch",
    "gpu",
    "hardware",
    "supply",
    "installation",
    "sitc",
    "containerization",
}
HIGH_SIGNAL_CONSULTING_TERMS = {
    "consultant",
    "consultancy",
    "advisory",
    "advisor",
    "assessment",
    "audit",
    "due diligence",
    "evaluation",
    "strategy",
    "transformation",
    "pmu",
    "program management",
    "professional service",
    "compliance",
    "risk management",
    "expected credit loss",
    "cert-in",
    "implementation of guidelines",
    "governance",
}
STRONG_CONSULTING_OVERRIDE_TERMS = {
    "consultant",
    "consultancy",
    "advisory",
    "advisor",
    "assessment",
    "due diligence",
    "evaluation",
    "strategy",
    "transformation",
    "pmu",
    "program management",
    "professional service",
    "risk management",
    "expected credit loss",
    "insurance policy",
    "cyber security services",
    "cert-in",
    "implementation of guidelines",
}
DATE_FIELDS = {
    "published_at",
    "opening_at",
    "document_start_at",
    "document_end_at",
    "bid_start_at",
    "closing_at",
    "clarification_start_at",
    "clarification_end_at",
}
AMOUNT_FIELDS = {
    "tender_fee",
    "emd_amount",
    "tender_value",
}
DETAIL_MAP = {
    "Organisation Name": "organization",
    "Organization Name": "organization",
    "Organisation Type": "organization_type",
    "Organization Type": "organization_type",
    "Organisation Chain": "organization_chain",
    "Organization Chain": "organization_chain",
    "Tender Title": "title",
    "Tender Reference Number": "tender_ref_no",
    "Tender ID": "tender_external_id",
    "Tender Type": "tender_type",
    "Tender Category": "tender_category",
    "Product Category": "product_category",
    "Product Sub-Category": "product_sub_category",
    "Location": "location",
    "ePublished Date": "published_at",
    "Published Date": "published_at",
    "Document Download Start Date": "document_start_at",
    "Document Download / Sale Start Date": "document_start_at",
    "Document Download End Date": "document_end_at",
    "Document Download / Sale End Date": "document_end_at",
    "Bid Submission Start Date": "bid_start_at",
    "Bid Submission End Date": "closing_at",
    "Bid Opening Date": "opening_at",
    "Clarification Start Date": "clarification_start_at",
    "Clarification End Date": "clarification_end_at",
    "Tender Fee": "tender_fee",
    "Tender Fee in Rs.": "tender_fee",
    "Tender Fee in Rs": "tender_fee",
    "EMD": "emd_amount",
    "EMD Amount in Rs.": "emd_amount",
    "EMD Amount in Rs": "emd_amount",
    "Tender Value in Rs.": "tender_value",
    "Tender Value in Rs": "tender_value",
    "Work Description": "work_description",
    "Name": "contact_name",
    "Address": "contact_address",
    "Payment Mode": "submission_mode",
}
CAPTCHA_FONT_FILES = (
    "tahoma.ttf",
    "arialbd.ttf",
    "arial.ttf",
    "verdanab.ttf",
    "verdana.ttf",
    "calibrib.ttf",
)
CAPTCHA_CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
DEVANAGARI_PATTERN = re.compile(r"[\u0900-\u097F]")
SUMMARY_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "has",
    "have",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "their",
    "this",
    "to",
    "was",
    "were",
    "will",
    "with",
}
SUMMARY_PRIORITY_TERMS = {
    "audit",
    "bank",
    "banking",
    "bidder",
    "compliance",
    "consultancy",
    "consultant",
    "eligibility",
    "experience",
    "implementation",
    "insurance",
    "policy",
    "proposal",
    "qualification",
    "risk",
    "scope",
    "service",
    "services",
    "solution",
    "support",
    "system",
    "turnover",
}
OLLAMA_SUMMARY_PROMPT = (
    "You are preparing an internal procurement note from tender text. "
    "Write a concise plain-English summary in at most 120 words. "
    "Cover the requested scope first, then bidder eligibility or experience cues if explicit, "
    "then commercial or date signals only if they are clearly stated. "
    "Do not invent missing values and do not use markdown or bullets."
)


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", value.replace("\xa0", " ")).strip()


@lru_cache(maxsize=1024)
def translate_text_to_english(value: str) -> str:
    text = clean_text(value)
    if not text or not DEVANAGARI_PATTERN.search(text):
        return text
    if GoogleTranslator is None:
        return text
    try:
        translated = GoogleTranslator(source="auto", target="en").translate(text[:4000]) or text
        return clean_text(translated)
    except Exception:  # noqa: BLE001
        return text


def normalize_match_text(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", clean_text(value).lower()).strip()


def parse_datetime_value(raw_value: str | None) -> str | None:
    candidate = clean_text(raw_value)
    if not candidate or candidate in {"--", "NA", "N/A"}:
        return None
    formats = (
        "%d-%b-%Y %I:%M %p",
        "%d-%b-%Y",
        "%d-%m-%Y %I:%M %p",
        "%d-%m-%Y",
        "%d/%m/%Y %I:%M %p",
        "%d/%m/%Y",
    )
    for fmt in formats:
        try:
            return datetime.strptime(candidate, fmt).replace(microsecond=0).isoformat()
        except ValueError:
            continue
    return None


def parse_amount(raw_value: str | None) -> float | None:
    candidate = clean_text(raw_value)
    if not candidate or candidate in {"--", "NA", "N/A"}:
        return None
    match = re.search(r"[-+]?\d[\d,]*\.?\d*", candidate)
    if not match:
        return None
    try:
        return float(match.group(0).replace(",", ""))
    except ValueError:
        return None


def days_until(deadline_iso: str | None) -> int | None:
    if not deadline_iso:
        return None
    try:
        target = datetime.fromisoformat(deadline_iso)
    except ValueError:
        return None
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return (target - today).days


def stable_hash(payload: dict[str, Any]) -> str:
    parts = []
    for key in sorted(payload.keys()):
        parts.append(f"{key}={payload[key]}")
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()


def _decode_base64_token(token: str) -> str:
    padded = token + ("=" * (-len(token) % 4))
    try:
        return base64.b64decode(padded).decode("utf-8", errors="ignore")
    except Exception:  # noqa: BLE001
        return ""


def extract_central_identifiers(detail_url: str | None) -> tuple[str, str]:
    if not detail_url:
        return "", ""
    path = urlparse(detail_url).path
    if "/cppp/tendersfullview/" not in path:
        return "", ""

    encoded_parts = [part for part in Path(path).name.split("A13h1") if part]
    decoded_parts: list[str] = []
    for part in encoded_parts:
        decoded = _decode_base64_token(part)
        cleaned = clean_text(decoded)
        if cleaned:
            decoded_parts.append(cleaned)

    if len(decoded_parts) < 2:
        return "", ""
    return decoded_parts[-2], decoded_parts[-1]


def _resolve_central_redirect_url(href: str | None, fallback_text: str = "") -> str | None:
    if not href:
        return clean_text(fallback_text) or None
    absolute_url = urljoin(CPPP_BASE_URL, href)
    if "/cppp/tenderredirect/by/" in absolute_url:
        encoded_token = absolute_url.rsplit("/by/", 1)[-1]
        decoded_url = clean_text(_decode_base64_token(encoded_token))
        if decoded_url.startswith("http"):
            return decoded_url
    fallback = clean_text(fallback_text)
    if fallback.startswith("http"):
        return fallback
    return absolute_url


def _is_strong_identifier(value: str) -> bool:
    cleaned = clean_text(value).lower()
    if not cleaned:
        return False
    has_alpha = any(char.isalpha() for char in cleaned)
    has_digit = any(char.isdigit() for char in cleaned)
    has_separator = any(char in cleaned for char in "/_-")
    return (has_alpha and has_digit) or (has_digit and has_separator) or (has_alpha and has_separator and len(cleaned) >= 8)


def build_tender_uid(
    organization: str,
    tender_ref_no: str,
    external_id: str,
    detail_url: str,
    *,
    title: str = "",
    published_at: str = "",
    closing_at: str = "",
) -> str:
    normalized_org = clean_text(organization).lower()
    normalized_ref = clean_text(tender_ref_no).lower()
    normalized_external = clean_text(external_id).lower()

    identity_parts = [normalized_org]
    if normalized_ref and normalized_external and (_is_strong_identifier(normalized_ref) or _is_strong_identifier(normalized_external)):
        identity_parts.extend([normalized_ref, normalized_external])
    elif normalized_ref and _is_strong_identifier(normalized_ref):
        identity_parts.append(normalized_ref)
    elif normalized_external and _is_strong_identifier(normalized_external):
        identity_parts.append(normalized_external)
    else:
        identity_parts.extend(
            [
                clean_text(title).lower(),
                clean_text(published_at).lower(),
                clean_text(closing_at).lower(),
            ]
        )
        if not any(identity_parts[1:]):
            stable_detail = Path(urlparse(detail_url).path).name or detail_url
            identity_parts.append(clean_text(stable_detail).lower())

    source = "|".join(identity_parts)
    return hashlib.sha1(source.encode("utf-8")).hexdigest()


def safe_request(
    session: requests.Session,
    method: str,
    url: str,
    *,
    log: Callable[[str, str, dict[str, Any] | None], None] | None = None,
    retries: int = 3,
    **kwargs: Any,
) -> requests.Response:
    headers = dict(config.REQUEST_HEADERS)
    headers.update(kwargs.pop("headers", {}))
    for attempt in range(1, retries + 1):
        try:
            response = session.request(
                method,
                url,
                headers=headers,
                timeout=config.REQUEST_TIMEOUT_SECONDS,
                **kwargs,
            )
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            if log is not None:
                log(
                    "scraper",
                    f"{method.upper()} failed for {url}",
                    {"attempt": attempt, "error": str(exc)},
                )
            if attempt >= retries:
                raise
            time.sleep(min(attempt * 0.75, 3))
    raise RuntimeError(f"Unable to fetch {url}")


def _match_keywords(text: str, keywords: list[str]) -> list[str]:
    haystack = f" {text.lower()} "
    matches = []
    for keyword in keywords:
        item = clean_text(keyword).lower()
        if not item:
            continue
        if f" {item} " in haystack or item in haystack:
            matches.append(keyword)
    return matches


def score_bank_relevance(
    title: str,
    organization: str,
    *,
    bank_keywords: list[str],
    bank_org_keywords: list[str],
    supporting_text: str = "",
) -> tuple[int, list[str]]:
    title_text = clean_text(title).lower()
    org_text = clean_text(organization).lower()
    supporting = clean_text(supporting_text).lower()

    reasons: list[str] = []
    score = 0

    org_matches = _match_keywords(org_text, bank_org_keywords)
    if org_matches:
        score += 70
        reasons.extend([f"Organisation match: {item}" for item in org_matches[:3]])

    title_matches = _match_keywords(title_text, bank_keywords)
    strong_title_matches = [item for item in title_matches if item.lower() not in WEAK_BANK_TERMS]
    weak_title_matches = [item for item in title_matches if item.lower() in WEAK_BANK_TERMS]
    if strong_title_matches:
        score += min(30, len(strong_title_matches) * 12)
        reasons.extend([f"Title match: {item}" for item in strong_title_matches[:3]])
    if weak_title_matches:
        score += min(8, len(weak_title_matches) * 3)
        reasons.extend([f"Weak title match: {item}" for item in weak_title_matches[:2]])

    if supporting:
        supporting_matches = _match_keywords(supporting, bank_keywords)
        strong_supporting = [item for item in supporting_matches if item.lower() not in WEAK_BANK_TERMS]
        if strong_supporting:
            score += min(18, len(strong_supporting) * 6)
            reasons.extend([f"Document/details match: {item}" for item in strong_supporting[:3]])

    if " bank " in f" {org_text} " and not org_matches:
        score += 18
        reasons.append("Generic bank keyword found in organisation")
    if " bank " in f" {title_text} " and not strong_title_matches:
        score += 12
        reasons.append("Generic bank keyword found in title")

    if not org_matches and not strong_title_matches:
        score = min(score, 40)

    return min(score, 100), reasons


def assess_opportunity_focus(
    title: str,
    organization: str,
    supporting_text: str,
    *,
    focus_mode: str,
    consulting_include_keywords: list[str],
    consulting_exclude_keywords: list[str],
) -> tuple[bool, dict[str, Any]]:
    normalized_focus = clean_text(focus_mode).lower() or "consulting"
    title_text = clean_text(title).lower()
    context_text = clean_text(" ".join([title, supporting_text[:700]])).lower()
    include_matches = list(
        dict.fromkeys(
            _match_keywords(title_text, consulting_include_keywords)
            + [
                item
                for item in _match_keywords(context_text, consulting_include_keywords)
                if item.lower() in HIGH_SIGNAL_CONSULTING_TERMS
            ]
        )
    )
    exclude_matches = list(dict.fromkeys(_match_keywords(context_text, consulting_exclude_keywords)))

    works_hits = [item for item in exclude_matches if item.lower() in WORKS_EXCLUDE_TERMS]
    tech_hits = [item for item in exclude_matches if item.lower() in TECH_EXCLUDE_TERMS]
    override_hits = [item for item in include_matches if item.lower() in STRONG_CONSULTING_OVERRIDE_TERMS]

    positive_score = sum(18 if item.lower() in HIGH_SIGNAL_CONSULTING_TERMS else 10 for item in include_matches)
    negative_score = sum(
        18
        if item.lower() in {"architect", "electrical", "civil", "furnishing", "interior", "premises", "lease"}
        else 10
        for item in exclude_matches
    )

    hard_reject = bool(works_hits or tech_hits or "security guard" in {item.lower() for item in exclude_matches})

    if hard_reject and not override_hits:
        opportunity_type = "Branch / Works / Premises" if works_hits else "Hardware / Technology Procurement"
        focus_match = False
    elif include_matches and positive_score >= max(18, negative_score + 8):
        opportunity_type = "Consulting / Professional Services"
        focus_match = True
    elif works_hits:
        opportunity_type = "Branch / Works / Premises"
        focus_match = False
    elif tech_hits:
        opportunity_type = "Hardware / Technology Procurement"
        focus_match = False
    else:
        opportunity_type = "General Banking Tender"
        focus_match = False

    if normalized_focus in {"all", "bank", "banking"}:
        focus_match = True

    reasons: list[str] = []
    reasons.extend([f"Consulting signal: {item}" for item in include_matches[:4]])
    reasons.extend([f"Excluded by keyword: {item}" for item in exclude_matches[:4]])

    return focus_match, {
        "focus_profile": normalized_focus,
        "focus_match": focus_match,
        "focus_score": max(0, positive_score - negative_score),
        "opportunity_type": opportunity_type,
        "focus_reasons": reasons,
    }


def tender_matches_focus(tender: dict[str, Any], settings: dict[str, Any]) -> bool:
    focus_mode = clean_text(settings.get("opportunity_focus") or "consulting").lower()
    if focus_mode in {"all", "bank", "banking"}:
        return True

    metadata = tender.get("metadata", {}) or {}
    if metadata.get("focus_profile") == focus_mode and metadata.get("focus_match") is not None:
        return bool(metadata.get("focus_match"))

    supporting_text = " ".join(
        [
            tender.get("work_description") or "",
            tender.get("summary_business") or "",
            tender.get("scope_summary") or "",
            tender.get("eligibility_summary") or "",
            " ".join(tender.get("tags", [])),
        ]
    )
    focus_match, _ = assess_opportunity_focus(
        tender.get("title", ""),
        tender.get("organization", ""),
        supporting_text,
        focus_mode=focus_mode,
        consulting_include_keywords=list(settings.get("consulting_include_keywords", [])),
        consulting_exclude_keywords=list(settings.get("consulting_exclude_keywords", [])),
    )
    return focus_match


def _extract_pdf_text(file_path: Path) -> str:
    with file_path.open("rb") as file_obj:
        reader = PdfReader(io.BytesIO(file_obj.read()))
    pages = []
    for page in reader.pages[:20]:
        pages.append(clean_text(page.extract_text() or ""))
    return "\n".join(item for item in pages if item)


def _looks_like_pdf(file_path: Path) -> bool:
    try:
        with file_path.open("rb") as file_obj:
            return file_obj.read(5) == b"%PDF-"
    except OSError:
        return False


def _download_to_path(
    session: requests.Session,
    url: str,
    destination: Path,
    *,
    referer: str | None,
    log: Callable[[str, str, dict[str, Any] | None], None],
) -> dict[str, Any]:
    if destination.exists() and destination.is_dir():
        fallback_suffix = destination.suffix or (".zip" if "zip" in destination.name.lower() else ".bin")
        destination = destination.parent / f"{destination.name}{fallback_suffix}"
    response = safe_request(
        session,
        "GET",
        url,
        log=log,
        stream=True,
        headers={"Referer": referer or url},
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as file_obj:
        for chunk in response.iter_content(chunk_size=65536):
            if chunk:
                file_obj.write(chunk)
    return {
        "local_path": str(destination),
        "content_type": response.headers.get("content-type", ""),
        "file_extension": destination.suffix.lower(),
        "file_size_bytes": destination.stat().st_size,
    }


def _extract_zip_documents(file_path: Path, base_metadata: dict[str, Any]) -> list[dict[str, Any]]:
    extracted: list[dict[str, Any]] = []
    extract_dir = file_path.with_suffix("")
    extract_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(file_path) as archive:
        for member in archive.infolist():
            if member.is_dir():
                continue
            suffix = Path(member.filename).suffix.lower()
            if suffix not in {".pdf", ".txt", ".html", ".htm"}:
                continue
            target = extract_dir / Path(member.filename).name
            with archive.open(member) as source, target.open("wb") as destination:
                destination.write(source.read())

            text = ""
            parse_status = "stored"
            if suffix == ".pdf":
                try:
                    text = _extract_pdf_text(target)
                    parse_status = "parsed" if text else "empty"
                except Exception:
                    parse_status = "failed"
            elif suffix in {".txt", ".html", ".htm"}:
                text = clean_text(target.read_text(encoding="utf-8", errors="ignore"))
                parse_status = "parsed" if text else "empty"

            extracted.append(
                {
                    "name": target.name,
                    "document_type": "zip-extracted",
                    "source_url": base_metadata.get("source_url"),
                    "download_url": base_metadata.get("download_url"),
                    "local_path": str(target),
                    "content_type": "",
                    "file_extension": suffix,
                    "file_size_bytes": target.stat().st_size,
                    "parse_status": parse_status,
                    "extracted_text": text,
                    "summary": "",
                    "metadata": {"from_zip": file_path.name},
                }
            )
    return extracted


def _section_excerpt(text: str, headings: list[str], fallback: str = "") -> str:
    if not text:
        return translate_text_to_english(fallback)
    lines = [clean_text(line) for line in text.splitlines() if clean_text(line)]
    if not lines:
        return translate_text_to_english(fallback)
    lowered = [line.lower() for line in lines]
    for index, line in enumerate(lowered):
        if any(heading in line for heading in headings):
            chunk = lines[index : index + 8]
            return translate_text_to_english(" ".join(chunk))[:900]
    excerpt = " ".join(lines[:6])[:900] if not fallback else fallback
    return translate_text_to_english(excerpt)


def _sentence_tokens(sentence: str) -> list[str]:
    return [
        token
        for token in re.findall(r"[a-zA-Z][a-zA-Z0-9-]{2,}", sentence.lower())
        if token not in SUMMARY_STOPWORDS
    ]


def _extractive_summary(text: str, *, max_sentences: int = 3) -> str:
    sentences = [
        item.strip()
        for item in re.split(r"(?<=[.!?])\s+", clean_text(text))
        if len(item.strip()) >= 40
    ]
    if not sentences:
        return ""

    term_weights: dict[str, float] = {}
    for sentence in sentences[:18]:
        for token in _sentence_tokens(sentence):
            term_weights[token] = term_weights.get(token, 0.0) + (2.4 if token in SUMMARY_PRIORITY_TERMS else 1.0)

    scored: list[tuple[int, float, str]] = []
    for index, sentence in enumerate(sentences[:12]):
        tokens = _sentence_tokens(sentence)
        if not tokens:
            continue
        unique_tokens = set(tokens)
        density = sum(term_weights.get(token, 0.0) for token in unique_tokens) / max(len(unique_tokens), 1)
        heading_bonus = 0.0
        if any(term in sentence.lower() for term in SUMMARY_PRIORITY_TERMS):
            heading_bonus += 1.4
        if index < 3:
            heading_bonus += 0.6
        if re.search(r"\b(scope|eligibility|experience|deliverables|objective|services?)\b", sentence, flags=re.IGNORECASE):
            heading_bonus += 1.2
        if re.search(r"\b(page|annexure|section|clause)\b", sentence, flags=re.IGNORECASE):
            heading_bonus -= 0.8
        scored.append((index, density + heading_bonus, sentence))

    if not scored:
        return ""

    top_sentences = sorted(sorted(scored, key=lambda item: item[1], reverse=True)[:max_sentences], key=lambda item: item[0])
    return " ".join(item[2] for item in top_sentences)


def _summarize_document_text(text: str) -> str:
    if not text:
        return ""
    extractive = _extractive_summary(text, max_sentences=3)
    if extractive:
        return translate_text_to_english(extractive)[:900]

    sentences = re.split(r"(?<=[.!?])\s+", clean_text(text))
    sentences = [item.strip() for item in sentences if len(item.strip()) > 25]
    if sentences:
        return translate_text_to_english(" ".join(sentences[:3]))[:900]

    lines = [clean_text(line) for line in re.split(r"[\r\n]+", text) if clean_text(line)]
    filtered_lines = [
        line
        for line in lines
        if not re.search(r"\bpage\s+\d+\s+of\s+\d+\b", line, flags=re.IGNORECASE)
        and "........" not in line
    ]
    return translate_text_to_english(" ".join(filtered_lines[:4]))[:900]


def _summary_provider_settings(settings: dict[str, Any] | None = None) -> tuple[str, str, str]:
    active_settings = settings or {}
    provider = clean_text(str(active_settings.get("summary_provider") or config.SUMMARY_PROVIDER)).lower() or "extractive"
    base_url = str(active_settings.get("ollama_base_url") or config.OLLAMA_BASE_URL).strip().rstrip("/")
    model = str(active_settings.get("ollama_model") or config.OLLAMA_MODEL).strip()
    return provider, base_url, model


def _summary_source_hash(provider: str, model: str, source_text: str) -> str:
    payload = f"{provider}|{model}|{clean_text(source_text)}"
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def _should_use_ollama_summary(source_text: str, settings: dict[str, Any] | None = None) -> bool:
    provider, base_url, model = _summary_provider_settings(settings)
    return provider == "ollama" and bool(base_url and model and len(clean_text(source_text)) >= 800)


def _summarize_with_ollama(tender: dict[str, Any], source_text: str, settings: dict[str, Any] | None = None) -> str:
    _, base_url, model = _summary_provider_settings(settings)
    prompt = "\n".join(
        [
            OLLAMA_SUMMARY_PROMPT,
            f"Tender title: {clean_text(tender.get('title')) or 'N/A'}",
            f"Organisation: {clean_text(tender.get('organization')) or 'N/A'}",
            "Tender text:",
            clean_text(source_text)[:12000],
        ]
    )
    response = requests.post(
        f"{base_url}/api/generate",
        json={
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.1,
            },
        },
        timeout=config.OLLAMA_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    payload = response.json()
    result = clean_text(payload.get("response") or "")
    result = re.sub(r"^summary\s*:\s*", "", result, flags=re.IGNORECASE)
    if not result:
        raise RuntimeError("Ollama returned an empty summary.")
    return translate_text_to_english(result)[:900]


def _safe_document_name(link_text: str, url: str) -> str:
    parsed = Path(urlparse(url).path).name
    candidate = clean_text(link_text) or parsed or "document"
    if candidate.lower() == "download as zip file":
        candidate = "tender_packet.zip"
    sanitized = "".join(ch if ch.isalnum() or ch in {" ", ".", "_", "-"} else "_" for ch in candidate).strip()
    lowered = sanitized.lower()
    if "." not in sanitized:
        if "zip" in lowered:
            sanitized += ".zip"
        elif "pdf" in lowered:
            sanitized += ".pdf"
        elif "xls" in lowered:
            sanitized += ".xls"
    if "." not in sanitized and "." in parsed:
        sanitized += Path(parsed).suffix
    return sanitized or "document"


def _apply_detail_value(target: dict[str, Any], raw_fields: dict[str, str], label: str, value: str) -> None:
    normalized_label = clean_text(label).strip(":")
    normalized_value = clean_text(value)
    if not normalized_label or not normalized_value:
        return
    raw_fields[normalized_label] = normalized_value

    field_name = DETAIL_MAP.get(normalized_label)
    if not field_name:
        return
    if field_name in DATE_FIELDS:
        parsed_value = parse_datetime_value(normalized_value)
    elif field_name in AMOUNT_FIELDS:
        parsed_value = parse_amount(normalized_value)
    else:
        parsed_value = normalized_value

    if parsed_value in (None, ""):
        return
    if target.get(field_name) not in (None, ""):
        return
    target[field_name] = parsed_value


def _iter_detail_pairs(soup: BeautifulSoup) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for row in soup.select("table tr"):
        cells = row.find_all("td")
        if len(cells) not in {2, 3, 4, 6}:
            continue
        texts = [clean_text(cell.get_text(" ", strip=True)) for cell in cells]
        classes = [" ".join(cell.get("class", [])) for cell in cells]
        if len(cells) == 2:
            if "td_caption" in classes[0] or texts[0] in DETAIL_MAP:
                pairs.append((texts[0], texts[1]))
            continue
        if len(cells) in {3, 6}:
            for index in range(0, len(texts), 3):
                if index + 2 >= len(texts):
                    continue
                label = texts[index]
                value = texts[index + 2]
                if label in DETAIL_MAP:
                    pairs.append((label, value))
            continue
        for index in (0, 2):
            if index + 1 >= len(texts):
                continue
            if "td_caption" in classes[index] or texts[index] in DETAIL_MAP:
                pairs.append((texts[index], texts[index + 1]))
    return pairs


def _section_title_from_table(table: Any) -> str:
    header = table.find("th")
    if header is None:
        return ""
    return clean_text(header.get_text(" ", strip=True)).strip(":")


def _cell_display_value(cell: Any) -> tuple[str, str | None]:
    anchor = cell.find("a", href=True)
    text = clean_text(cell.get_text(" ", strip=True))
    if anchor is None:
        return text, None
    link_text = clean_text(anchor.get_text(" ", strip=True))
    link_url = _resolve_central_redirect_url(anchor.get("href"), fallback_text=link_text or text)
    return link_text or text, link_url


def _parse_section_row(row: Any) -> dict[str, Any] | None:
    cells = row.find_all("td")
    if not cells:
        return None
    if len(cells) == 1:
        note = clean_text(cells[0].get_text(" ", strip=True))
        return {"note": note} if note else None

    pairs: list[dict[str, Any]] = []
    if len(cells) in {3, 6}:
        indices = range(0, len(cells), 3)
        value_offset = 2
    elif len(cells) in {2, 4}:
        indices = range(0, len(cells), 2)
        value_offset = 1
    else:
        note = clean_text(row.get_text(" ", strip=True))
        return {"note": note} if note else None

    for index in indices:
        if index + value_offset >= len(cells):
            continue
        label = clean_text(cells[index].get_text(" ", strip=True)).strip(":")
        value, href = _cell_display_value(cells[index + value_offset])
        if not label or not value:
            continue
        pair = {"label": label, "value": value}
        if href:
            pair["href"] = href
        pairs.append(pair)

    if pairs:
        return {"pairs": pairs}

    note = clean_text(row.get_text(" ", strip=True))
    return {"note": note} if note else None


def _parse_sectioned_detail_tables(soup: BeautifulSoup) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, str]]:
    sections: list[dict[str, Any]] = []
    parsed: dict[str, Any] = {}
    raw_fields: dict[str, str] = {}

    tables = soup.select("table")
    for index, table in enumerate(tables[:-1]):
        title = _section_title_from_table(table)
        if not title:
            continue
        section_rows: list[dict[str, Any]] = []
        data_table = tables[index + 1]
        for row in data_table.select("tr"):
            parsed_row = _parse_section_row(row)
            if not parsed_row:
                continue
            section_rows.append(parsed_row)
            for pair in parsed_row.get("pairs", []):
                _apply_detail_value(parsed, raw_fields, pair["label"], pair["value"])
        if section_rows:
            sections.append({"title": title, "rows": section_rows})
    return sections, parsed, raw_fields


def _parse_cover_details(soup: BeautifulSoup) -> list[dict[str, str]]:
    table = soup.select_one("#packetTableView")
    if table is None:
        return []
    rows: list[dict[str, str]] = []
    for row in table.select("tr"):
        cells = row.find_all("td")
        if len(cells) < 4:
            continue
        texts = [clean_text(cell.get_text(" ", strip=True)) for cell in cells[:4]]
        if texts[0].lower() == "cover no":
            continue
        rows.append(
            {
                "cover_no": texts[0],
                "cover_type": texts[1],
                "description": texts[2],
                "document_type": texts[3],
            }
        )
    return rows


def _font_paths() -> list[Path]:
    windows_dir = Path(os.environ.get("WINDIR", "C:/Windows"))
    fonts_dir = windows_dir / "Fonts"
    return [fonts_dir / item for item in CAPTCHA_FONT_FILES if (fonts_dir / item).exists()]


@lru_cache(maxsize=1)
def _captcha_templates() -> list[tuple[str, np.ndarray]]:
    templates: list[tuple[str, np.ndarray]] = []
    for font_path in _font_paths():
        for size in range(18, 38):
            font = ImageFont.truetype(str(font_path), size=size)
            for char in CAPTCHA_CHARSET:
                bbox = font.getbbox(char)
                width = bbox[2] - bbox[0]
                height = bbox[3] - bbox[1]
                image = Image.new("L", (width + 10, height + 10), 255)
                draw = ImageDraw.Draw(image)
                draw.text((5 - bbox[0], 5 - bbox[1]), char, fill=0, font=font)
                binary = (np.array(image) < 180).astype(np.uint8)
                rows, cols = np.where(binary)
                if len(cols) == 0:
                    continue
                templates.append((char, binary[rows.min() : rows.max() + 1, cols.min() : cols.max() + 1]))
    if not templates:
        raise RuntimeError("No system fonts were available for the ePublish CAPTCHA solver.")
    return templates


def _captcha_binary(raw_bytes: bytes) -> np.ndarray:
    image = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
    white_background = Image.new("RGBA", image.size, "WHITE")
    grayscale = Image.alpha_composite(white_background, image).convert("L")
    binary = (np.array(grayscale) < 180).astype(np.uint8)
    row_mask = binary.sum(axis=1) > 0
    if row_mask.any():
        binary = binary[row_mask]
    return binary


def _captcha_segments(binary: np.ndarray) -> list[np.ndarray]:
    if binary.size == 0:
        return []
    column_counts = binary.sum(axis=0)
    groups: list[tuple[int, int]] = []
    start = None
    for index, count in enumerate(column_counts):
        if count > 0 and start is None:
            start = index
        elif count == 0 and start is not None:
            groups.append((start, index - 1))
            start = None
    if start is not None:
        groups.append((start, len(column_counts) - 1))

    segments: list[np.ndarray] = []
    for start, end in groups:
        crop = binary[:, start : end + 1]
        row_mask = crop.sum(axis=1) > 0
        if row_mask.any():
            crop = crop[row_mask]
        if crop.sum() < 90 or crop.shape[1] < 6 or crop.shape[0] < 12:
            continue
        segments.append(crop.astype(np.uint8))
    return segments


def _template_score(segment: np.ndarray, template: np.ndarray) -> float:
    resized = np.array(
        Image.fromarray((template * 255).astype("uint8")).resize(
            (segment.shape[1], segment.shape[0]),
            Image.Resampling.NEAREST,
        )
    ) > 127
    resized_uint = resized.astype(np.uint8)
    intersection = np.logical_and(segment, resized_uint).sum()
    union = np.logical_or(segment, resized_uint).sum()
    iou = intersection / union if union else 0.0
    equality = np.mean(segment == resized_uint)
    return (iou * 0.7) + (equality * 0.3)


def solve_epublish_captcha(raw_bytes: bytes) -> str:
    binary = _captcha_binary(raw_bytes)
    segments = _captcha_segments(binary)
    if not segments:
        return ""

    templates = _captcha_templates()
    solved = []
    for segment in segments:
        best_score = -1.0
        best_char = ""
        for char, template in templates:
            score = _template_score(segment, template)
            if score > best_score:
                best_score = score
                best_char = char
        if best_char:
            solved.append(best_char)
    return "".join(solved)


def _scope_banks(settings: dict[str, Any], selected_bank_names: list[str] | None) -> list[dict[str, Any]]:
    active_names = selected_bank_names if selected_bank_names is not None else list(settings.get("selected_bank_names", []))
    bank_catalog = config.bank_catalog_from_settings(settings)
    if not active_names:
        return list(bank_catalog)
    selected_lookup = {clean_text(item).lower() for item in active_names}
    return [bank for bank in bank_catalog if clean_text(bank["name"]).lower() in selected_lookup]


def _entry_match_score(entry_name: str, bank: dict[str, Any]) -> int:
    normalized_entry = normalize_match_text(entry_name)
    best_score = 0
    for alias in bank["aliases"]:
        normalized_alias = normalize_match_text(alias)
        if not normalized_alias:
            continue
        token_count = len(normalized_alias.split())
        if normalized_entry == normalized_alias:
            best_score = max(best_score, 1_000 + token_count)
            continue
        if normalized_entry.startswith(f"{normalized_alias} "):
            best_score = max(best_score, 800 + token_count)
            continue
        if normalized_entry.endswith(f" {normalized_alias}"):
            best_score = max(best_score, 750 + token_count)
            continue
        if f" {normalized_alias} " in f" {normalized_entry} ":
            best_score = max(best_score, 500 + token_count)
    return best_score


def fetch_epublish_bank_directory(
    session: requests.Session,
    log: Callable[[str, str, dict[str, Any] | None], None],
) -> list[dict[str, Any]]:
    response = safe_request(session, "GET", EPUBLISH_ORGANISATION_URL, log=log)
    soup = BeautifulSoup(response.text, "html.parser")
    entries: list[dict[str, Any]] = []
    for row in soup.select(EPUBLISH_DIRECTORY_ROW_SELECTOR):
        cells = row.find_all("td")
        if len(cells) < 3:
            continue
        organisation_name = clean_text(cells[1].get_text(" ", strip=True))
        count_text = clean_text(cells[2].get_text(" ", strip=True))
        anchor = cells[2].find("a", href=True)
        entries.append(
            {
                "organisation_name": organisation_name,
                "organisation_name_normalized": normalize_match_text(organisation_name),
                "active_tender_count": int(count_text) if count_text.isdigit() else 0,
                "listing_url": urljoin(CPPP_BASE_URL, anchor.get("href", "")) if anchor else None,
            }
        )
    return entries


def select_bank_entries(directory: list[dict[str, Any]], banks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    for entry in directory:
        if not entry.get("listing_url"):
            continue
        matches = [(bank, _entry_match_score(entry["organisation_name"], bank)) for bank in banks]
        matches = [item for item in matches if item[1] > 0]
        if not matches:
            continue
        bank, _ = max(matches, key=lambda item: item[1])
        selected.append({**entry, "bank_name": bank["name"], "bank_group": bank["group"]})
    return selected


def _document_priority(document: dict[str, Any]) -> int:
    name = clean_text(document.get("name")).lower()
    text = clean_text(document.get("extracted_text"))
    suffix = Path(document.get("local_path") or name).suffix.lower()
    score = 0
    if document.get("parse_status") == "parsed":
        score += 120
    elif document.get("local_path"):
        score += 50
    if suffix == ".pdf":
        score += 30
    elif suffix in {".html", ".htm", ".txt"}:
        score += 12
    if any(token in name for token in ("rfp", "request for proposal", "bid document", "tender document", "scope", "specification")):
        score += 40
    if "tendernotice" in name:
        score -= 12
    score += min(35, len(text) // 1500)
    return score


def _document_text_bundle(documents: list[dict[str, Any]], detail_text: str) -> tuple[str, str]:
    ranked_documents = sorted(documents, key=_document_priority, reverse=True)
    parsed_texts = [clean_text(document.get("extracted_text")) for document in ranked_documents if clean_text(document.get("extracted_text"))]
    ordered_parts = parsed_texts[:3]
    if detail_text:
        ordered_parts.append(clean_text(detail_text))
    supporting_text = clean_text(" ".join(part for part in ordered_parts if part))
    primary_summary = ""
    for document in ranked_documents:
        extracted_text = clean_text(document.get("extracted_text"))
        if not extracted_text:
            continue
        primary_summary = _summarize_document_text(extracted_text) or clean_text(document.get("summary"))
        if primary_summary:
            break
    return supporting_text, primary_summary


def _select_primary_document(documents: list[dict[str, Any]]) -> dict[str, Any] | None:
    ranked_documents = sorted(documents, key=_document_priority, reverse=True)
    return ranked_documents[0] if ranked_documents else None


def parse_epublish_listing_row(row: Any, bank_entry: dict[str, Any]) -> dict[str, Any] | None:
    cells = row.find_all("td")
    if len(cells) < 6:
        return None

    title_cell = cells[4]
    title_link = title_cell.find("a", href=True)
    bracketed_parts = re.findall(r"\[([^\]]+)\]", title_cell.get_text(" ", strip=True))
    title = clean_text(bracketed_parts[0]) if bracketed_parts else clean_text(title_link.get_text(" ", strip=True) if title_link else "")
    tender_ref_no = clean_text(bracketed_parts[1]) if len(bracketed_parts) > 1 else ""
    tender_external_id = clean_text(bracketed_parts[2]) if len(bracketed_parts) > 2 else ""
    organisation_chain = clean_text(cells[5].get_text(" ", strip=True))
    organisation = clean_text(organisation_chain.split("||")[0]) if organisation_chain else bank_entry["organisation_name"]

    return {
        "source_portal": "ePublishing",
        "listing_url": bank_entry["listing_url"],
        "listing_page": 1,
        "published_at": parse_datetime_value(cells[1].get_text(" ", strip=True)),
        "closing_at": parse_datetime_value(cells[2].get_text(" ", strip=True)),
        "opening_at": parse_datetime_value(cells[3].get_text(" ", strip=True)),
        "title": title,
        "tender_ref_no": tender_ref_no,
        "tender_external_id": tender_external_id,
        "organization": organisation,
        "organization_chain": organisation_chain,
        "detail_url": urljoin(CPPP_BASE_URL, title_link["href"]) if title_link else None,
        "document_page_url": urljoin(CPPP_BASE_URL, title_link["href"]) if title_link else None,
    }


def fetch_epublish_tender_list(
    session: requests.Session,
    bank_entry: dict[str, Any],
    log: Callable[[str, str, dict[str, Any] | None], None],
) -> list[dict[str, Any]]:
    listing_url = bank_entry.get("listing_url")
    if not listing_url:
        return []
    response = safe_request(
        session,
        "GET",
        listing_url,
        log=log,
        headers={"Referer": EPUBLISH_ORGANISATION_URL},
    )
    soup = BeautifulSoup(response.text, "html.parser")
    listings: list[dict[str, Any]] = []
    for row in soup.select(EPUBLISH_DIRECTORY_ROW_SELECTOR):
        listing = parse_epublish_listing_row(row, bank_entry)
        if listing:
            listings.append(listing)
    return listings


def fetch_epublish_print_details(
    session: requests.Session,
    detail_soup: BeautifulSoup,
    detail_url: str,
    log: Callable[[str, str, dict[str, Any] | None], None],
) -> tuple[dict[str, Any], dict[str, str], str | None]:
    popup_link = None
    for anchor in detail_soup.select("a[href]"):
        anchor_text = clean_text(anchor.get_text(" ", strip=True))
        if "View More Details" in anchor_text:
            popup_link = urljoin(CPPP_BASE_URL, anchor["href"])
            break

    if not popup_link:
        return {}, {}, None

    response = safe_request(session, "GET", popup_link, log=log, headers={"Referer": detail_url})
    soup = BeautifulSoup(response.text, "html.parser")
    parsed: dict[str, Any] = {}
    raw_fields: dict[str, str] = {}
    for label, value in _iter_detail_pairs(soup):
        _apply_detail_value(parsed, raw_fields, label, value)
    return parsed, raw_fields, popup_link


def fetch_epublish_tender_detail(
    session: requests.Session,
    listing: dict[str, Any],
    log: Callable[[str, str, dict[str, Any] | None], None],
) -> tuple[dict[str, Any], BeautifulSoup, str]:
    detail_url = listing.get("detail_url")
    if not detail_url:
        raise RuntimeError("Tender listing did not expose a detail URL.")

    response = safe_request(
        session,
        "GET",
        detail_url,
        log=log,
        headers={"Referer": listing.get("listing_url") or EPUBLISH_ORGANISATION_URL},
    )
    soup = BeautifulSoup(response.text, "html.parser")

    parsed: dict[str, Any] = {}
    raw_fields: dict[str, str] = {}
    for label, value in _iter_detail_pairs(soup):
        _apply_detail_value(parsed, raw_fields, label, value)

    parsed["cover_details"] = _parse_cover_details(soup)
    print_fields, print_raw_fields, printable_url = fetch_epublish_print_details(session, soup, detail_url, log)
    for key, value in print_fields.items():
        parsed.setdefault(key, value)
    raw_fields.update({key: value for key, value in print_raw_fields.items() if key not in raw_fields})

    detail_text = clean_text(" ".join(list(raw_fields.values())[:120]))
    parsed["metadata"] = {
        "raw_fields": raw_fields,
        "cover_details": parsed.get("cover_details", []),
        "printable_detail_url": printable_url,
    }
    return parsed, soup, detail_text


def _is_central_captcha_page(soup: BeautifulSoup) -> bool:
    return soup.select_one('form img[title="Image CAPTCHA"]') is not None


def _solve_central_captcha(
    session: requests.Session,
    soup: BeautifulSoup,
    referer_url: str,
    log: Callable[[str, str, dict[str, Any] | None], None],
) -> str:
    image = soup.select_one('form img[title="Image CAPTCHA"]')
    if image is None:
        return ""
    alt_guess = clean_text(image.get("alt"))
    if alt_guess:
        return alt_guess

    image_src = image.get("src")
    if not image_src:
        return ""
    try:
        response = safe_request(session, "GET", urljoin(CPPP_BASE_URL, image_src), log=log, headers={"Referer": referer_url})
    except Exception:  # noqa: BLE001
        return ""
    return solve_epublish_captcha(response.content)


def _parse_central_tender_detail_page(soup: BeautifulSoup) -> tuple[dict[str, Any], dict[str, Any], str]:
    sections, parsed, raw_fields = _parse_sectioned_detail_tables(soup)
    text = soup.get_text("\n", strip=True)
    detail_text = clean_text(" ".join(list(raw_fields.values())[:120]))

    corrigendum_match = re.search(r"This work item has\s+(\d+)\s+corrigendum", text, flags=re.IGNORECASE)
    metadata: dict[str, Any] = {
        "raw_fields": raw_fields,
        "detail_sections": sections,
        "detail_layout": "sectioned-table",
        "detail_source": "central-cppp",
    }
    if corrigendum_match:
        metadata["corrigendum_count"] = int(corrigendum_match.group(1))
        parsed["corrigendum_status"] = f"{corrigendum_match.group(1)} corrigendum(s)"

    for section in sections:
        for row in section.get("rows", []):
            for pair in row.get("pairs", []):
                if pair.get("label") == "Tender Document" and pair.get("href"):
                    metadata["issuer_portal_url"] = pair["href"]
                if pair.get("label") == "Tender Document" and not metadata.get("issuer_portal_url"):
                    metadata["issuer_portal_url"] = pair.get("value")
    return parsed, metadata, detail_text


def fetch_central_tender_detail(
    session: requests.Session,
    listing: dict[str, Any],
    log: Callable[[str, str, dict[str, Any] | None], None],
) -> tuple[dict[str, Any], BeautifulSoup, str]:
    detail_url = listing.get("detail_url")
    listing_url = listing.get("listing_url") or CENTRAL_LISTING_URL
    if not detail_url:
        raise RuntimeError("Central tender listing did not expose a detail URL.")

    # The portal validates the tenderfullview request against an active listing session.
    safe_request(session, "GET", listing_url, log=log)
    response = safe_request(session, "GET", detail_url, log=log, headers={"Referer": listing_url})
    soup = BeautifulSoup(response.text, "html.parser")
    current_url = response.url

    if _is_central_captcha_page(soup):
        form = soup.find("form")
        if form is None:
            raise RuntimeError("Central tender CAPTCHA form was not present.")
        captcha_guess = _solve_central_captcha(session, soup, current_url, log)
        if not captcha_guess:
            raise RuntimeError("Unable to solve the central tender CAPTCHA.")

        payload: dict[str, str] = {}
        for input_tag in form.select("input[name]"):
            input_type = (input_tag.get("type") or "").lower()
            if input_type == "reset":
                continue
            payload[input_tag["name"]] = input_tag.get("value", "")
        payload["captcha_response"] = captcha_guess

        post = safe_request(
            session,
            "POST",
            urljoin(CPPP_BASE_URL, form.get("action") or detail_url),
            data=payload,
            log=log,
            headers={"Referer": current_url},
        )
        soup = BeautifulSoup(post.text, "html.parser")

    page_text = soup.get_text("\n", strip=True)
    if "Invalid Url.Please Check" in page_text or "Invalid parameter" in page_text:
        raise RuntimeError("Central portal rejected the tender detail URL.")

    parsed, metadata, detail_text = _parse_central_tender_detail_page(soup)
    if not metadata.get("detail_sections"):
        raise RuntimeError("Central tender detail sections were not found in the response.")
    parsed["metadata"] = metadata
    return parsed, soup, detail_text


def _extract_success_download_links(soup: BeautifulSoup) -> list[dict[str, str]]:
    links: list[dict[str, str]] = []
    for anchor in soup.select("a[href]"):
        href = anchor.get("href", "")
        text = clean_text(anchor.get_text(" ", strip=True))
        if not href:
            continue
        if "component=docDownoad" in href:
            continue
        if text.lower().endswith((".pdf", ".zip", ".xls", ".xlsx")) or "Download as zip file" in text:
            if "component=%24DirectLink_" in href and "sp=" not in href:
                continue
            links.append({"name": text, "url": urljoin(CPPP_BASE_URL, href)})
            continue
        if "component=%24DirectLink_" in href and "sp=" in href and ("Tendernotice" in text or "zip" in text.lower()):
            links.append({"name": text or Path(urlparse(href).path).name, "url": urljoin(CPPP_BASE_URL, href)})
    deduped: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for item in links:
        if item["url"] in seen_urls:
            continue
        seen_urls.add(item["url"])
        deduped.append(item)
    return deduped


def _is_doc_captcha_page(html_text: str) -> bool:
    return "Page: DocDownCaptcha" in html_text or 'form id="frmCaptcha"' in html_text


def _solve_doc_captcha_page(soup: BeautifulSoup) -> str:
    image = soup.select_one('form#frmCaptcha img[src^="data:image/png;base64,"]')
    if image is None:
        return ""
    raw_bytes = base64.b64decode(image["src"].split(",", 1)[1])
    return solve_epublish_captcha(raw_bytes)


def unlock_epublish_download_links(
    session: requests.Session,
    detail_soup: BeautifulSoup,
    detail_url: str,
    log: Callable[[str, str, dict[str, Any] | None], None],
) -> tuple[list[dict[str, str]], str]:
    ready_links = _extract_success_download_links(detail_soup)
    if ready_links:
        return ready_links, detail_url

    challenge_anchor = detail_soup.select_one('a[href*="component=docDownoad"]')
    if challenge_anchor is None:
        return [], detail_url

    current_response = safe_request(
        session,
        "GET",
        urljoin(CPPP_BASE_URL, challenge_anchor["href"]),
        log=log,
        headers={"Referer": detail_url},
    )

    if not _is_doc_captcha_page(current_response.text):
        return _extract_success_download_links(BeautifulSoup(current_response.text, "html.parser")), current_response.url

    for attempt in range(1, config.DOCUMENT_CAPTCHA_RETRIES + 1):
        soup = BeautifulSoup(current_response.text, "html.parser")
        guess = _solve_doc_captcha_page(soup)
        form = soup.select_one("form#frmCaptcha")
        if not guess or form is None:
            break

        payload: dict[str, str] = {}
        for input_tag in form.select("input[name]"):
            input_type = (input_tag.get("type") or "").lower()
            if input_type == "reset":
                continue
            payload[input_tag["name"]] = input_tag.get("value", "")
        payload["captchaText"] = guess

        post = safe_request(
            session,
            "POST",
            urljoin(CPPP_BASE_URL, form.get("action") or "/epublish/app"),
            data=payload,
            log=log,
            headers={"Referer": current_response.url},
        )
        if _is_doc_captcha_page(post.text):
            current_response = post
            log("scraper", "ePublish document CAPTCHA retry", {"attempt": attempt, "guess": guess})
            continue
        return _extract_success_download_links(BeautifulSoup(post.text, "html.parser")), post.url

    log("scraper", "Unable to unlock ePublish document downloads", {"detail_url": detail_url}, level="WARNING")
    return [], detail_url


def resolve_epublish_documents(
    session: requests.Session,
    tender: dict[str, Any],
    detail_soup: BeautifulSoup,
    detail_text: str,
    log: Callable[[str, str, dict[str, Any] | None], None],
) -> list[dict[str, Any]]:
    detail_url = tender.get("detail_url") or tender.get("document_page_url")
    if not detail_url:
        return []

    links, download_referer = unlock_epublish_download_links(session, detail_soup, detail_url, log)
    if not links:
        return [
            {
                "name": "Tender detail page",
                "document_type": "external-page",
                "source_url": detail_url,
                "download_url": detail_url,
                "local_path": None,
                "content_type": "text/html",
                "file_extension": ".html",
                "file_size_bytes": None,
                "parse_status": "linked",
                "extracted_text": detail_text,
                "summary": _summarize_document_text(detail_text),
                "metadata": {"note": "Document captcha or direct link could not be resolved"},
            }
        ]

    documents: list[dict[str, Any]] = []
    tender_dir = config.DOWNLOADS_DIR / tender["tender_uid"]
    for link in links:
        file_name = _safe_document_name(link["name"], link["url"])
        target_path = tender_dir / file_name
        metadata = _download_to_path(session, link["url"], target_path, referer=download_referer, log=log)
        suffix = Path(metadata["local_path"]).suffix.lower()
        text = ""
        parse_status = "stored"
        if suffix == ".pdf":
            if _looks_like_pdf(Path(metadata["local_path"])):
                try:
                    text = _extract_pdf_text(Path(metadata["local_path"]))
                    parse_status = "parsed" if text else "empty"
                except Exception as exc:  # noqa: BLE001
                    parse_status = "failed"
                    log("scraper", "PDF extraction failed", {"path": metadata["local_path"], "error": str(exc)})
            else:
                parse_status = "unavailable"
        elif suffix in {".txt", ".html", ".htm"}:
            text = clean_text(Path(metadata["local_path"]).read_text(encoding="utf-8", errors="ignore"))
            parse_status = "parsed" if text else "empty"
        elif suffix == ".zip":
            parse_status = "stored"

        documents.append(
            {
                "name": file_name,
                "document_type": "nit" if suffix == ".pdf" else "packet-zip" if suffix == ".zip" else "supporting-document",
                "source_url": detail_url,
                "download_url": link["url"],
                "local_path": metadata["local_path"],
                "content_type": metadata["content_type"],
                "file_extension": metadata["file_extension"],
                "file_size_bytes": metadata["file_size_bytes"],
                "parse_status": parse_status,
                "extracted_text": text,
                "summary": _summarize_document_text(text),
                "metadata": {"origin": "epublish", "link_name": link["name"]},
            }
        )

        if suffix == ".zip":
            try:
                documents.extend(_extract_zip_documents(Path(metadata["local_path"]), {"source_url": detail_url, "download_url": link["url"]}))
            except zipfile.BadZipFile as exc:
                log("scraper", "ZIP extraction failed", {"path": metadata["local_path"], "error": str(exc)}, level="WARNING")
    return documents


def derive_tags(text: str, strategic_keywords: list[str]) -> list[str]:
    matches = []
    lowered = text.lower()
    for keyword in strategic_keywords:
        item = clean_text(keyword).lower()
        if item and item in lowered:
            matches.append(keyword)
    return sorted(set(matches))


def determine_priority(tender: dict[str, Any]) -> str:
    score = 0
    if tender.get("relevance_score", 0) >= 85:
        score += 25
    elif tender.get("relevance_score", 0) >= 70:
        score += 15

    deadline_days = days_until(tender.get("closing_at"))
    if deadline_days is not None:
        if deadline_days <= 3:
            score += 30
        elif deadline_days <= 7:
            score += 18
        elif deadline_days <= 14:
            score += 8

    score += min(30, len(tender.get("tags", [])) * 8)

    tender_value = tender.get("tender_value")
    if tender_value:
        if tender_value >= 1_000_000:
            score += 15
        elif tender_value >= 100_000:
            score += 8

    if tender.get("emd_amount"):
        score += 4

    if score >= 55:
        return "High"
    if score >= 28:
        return "Medium"
    return "Low"


def match_watchlists(tender: dict[str, Any], watchlists: list[dict[str, Any]]) -> list[str]:
    matched = []
    title_text = clean_text(tender.get("title")).lower()
    org_text = clean_text(tender.get("organization")).lower()
    body_text = clean_text(
        " ".join(
            [
                tender.get("work_description") or "",
                tender.get("summary_business") or "",
                tender.get("_supporting_text") or "",
            ]
        )
    ).lower()
    for watchlist in watchlists:
        if not watchlist.get("active"):
            continue
        if tender.get("relevance_score", 0) < int(watchlist.get("min_score", 60)):
            continue
        hits = False
        if _match_keywords(title_text, watchlist.get("keywords", [])):
            hits = True
        if _match_keywords(org_text, watchlist.get("org_keywords", [])):
            hits = True
        if _match_keywords(body_text, watchlist.get("strategic_keywords", [])):
            hits = True
        if hits:
            matched.append(watchlist["name"])
    return matched


def summarize_tender(
    tender: dict[str, Any],
    settings: dict[str, Any] | None = None,
    *,
    log: Callable[[str, str, dict[str, Any] | None], None] | None = None,
) -> None:
    supporting_text = clean_text(tender.get("_supporting_text"))
    primary_document_summary = translate_text_to_english(clean_text(tender.get("_primary_document_summary")))
    work_description = translate_text_to_english(clean_text(tender.get("work_description")))
    title = translate_text_to_english(clean_text(tender.get("title")))
    organization = clean_text(tender.get("organization"))
    deadline = tender.get("closing_at")
    metadata = tender.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
        tender["metadata"] = metadata
    summary_engine = metadata.get("summary_engine")
    if not isinstance(summary_engine, dict):
        summary_engine = {}
        metadata["summary_engine"] = summary_engine

    scope_summary = work_description or _section_excerpt(supporting_text, ["scope", "work description", "objective", "services"])
    eligibility_summary = _section_excerpt(
        supporting_text,
        ["eligibility", "pre qualification", "pre-qualification", "turnover", "experience", "bidder"],
        fallback="Eligibility terms were not clearly extracted from the available document.",
    )
    pdf_summary_source = clean_text(" ".join(part for part in [supporting_text, work_description] if part))
    requested_provider, _, requested_model = _summary_provider_settings(settings)
    requested_hash = _summary_source_hash(requested_provider, requested_model, pdf_summary_source) if pdf_summary_source else ""
    existing_pdf_summary = translate_text_to_english(clean_text(tender.get("pdf_summary")))
    pdf_summary = ""

    if (
        requested_provider == "ollama"
        and requested_hash
        and summary_engine.get("provider") == "ollama"
        and summary_engine.get("pdf_summary_source_hash") == requested_hash
        and existing_pdf_summary
    ):
        pdf_summary = existing_pdf_summary
    elif _should_use_ollama_summary(pdf_summary_source, settings=settings):
        try:
            pdf_summary = _summarize_with_ollama(tender, pdf_summary_source, settings=settings)
            summary_engine.update(
                {
                    "provider": "ollama",
                    "model": requested_model,
                    "pdf_summary_source_hash": requested_hash,
                    "generated_at": datetime.now().replace(microsecond=0).isoformat(),
                    "requested_provider": requested_provider,
                }
            )
        except Exception as exc:  # noqa: BLE001
            summary_engine.update(
                {
                    "provider": "extractive",
                    "model": "",
                    "requested_provider": requested_provider,
                    "last_error": clean_text(str(exc))[:240],
                }
            )
            if log is not None:
                log(
                    "summary",
                    "Ollama summary failed; using extractive fallback",
                    {"title": tender.get("title"), "model": requested_model, "error": str(exc)},
                )

    if not pdf_summary:
        pdf_summary = primary_document_summary or _summarize_document_text(supporting_text)
        summary_engine.update(
            {
                "provider": "extractive",
                "model": "",
                "pdf_summary_source_hash": requested_hash,
                "generated_at": datetime.now().replace(microsecond=0).isoformat(),
                "requested_provider": requested_provider,
            }
        )

    short_line = f"{organization} issued a {tender.get('tender_category') or 'tender'} for {title.lower()}."
    if deadline:
        short_line += f" Submission closes on {deadline}."
    business_summary = short_line
    if scope_summary:
        business_summary += f" Scope: {scope_summary[:280]}"

    risk_flags = []
    deadline_days = days_until(deadline)
    if deadline_days is not None and deadline_days <= 3:
        risk_flags.append("Deadline within 3 days")
    if tender.get("emd_amount"):
        risk_flags.append(f"EMD required ({tender.get('emd_amount'):.0f})")
    if tender.get("tender_type") and "limited" in clean_text(tender["tender_type"]).lower():
        risk_flags.append("Limited tender type")
    if not tender.get("primary_document_path") and not tender.get("primary_document_name"):
        risk_flags.append("Primary document not stored locally")
    if not supporting_text:
        risk_flags.append("No extracted document text")

    recommendation = "Review immediately and assign an owner." if tender.get("priority") == "High" else "Review and qualify for fit."
    if tender.get("priority") == "Low":
        recommendation = "Keep on watchlist and review only if strategically aligned."

    tender["summary_short"] = short_line
    tender["summary_business"] = business_summary[:900]
    tender["scope_summary"] = scope_summary[:900]
    tender["eligibility_summary"] = eligibility_summary[:900]
    tender["pdf_summary"] = pdf_summary[:900]
    tender["risk_flags"] = sorted(set(risk_flags + tender.get("risk_flags", [])))
    tender["recommended_action"] = recommendation


def collect_bank_tenders(
    settings: dict[str, Any],
    watchlists: list[dict[str, Any]],
    log: Callable[[str, str, dict[str, Any] | None], None],
    *,
    selected_bank_names: list[str] | None = None,
) -> dict[str, Any]:
    session = requests.Session()
    session.headers.update(config.REQUEST_HEADERS)

    lookback_days = int(settings.get("lookback_days", 14))
    minimum_relevance = int(settings.get("minimum_relevance_score", 60))
    pre_filter_score = int(settings.get("pre_filter_score", 28))
    opportunity_focus = str(settings.get("opportunity_focus") or "consulting")
    bank_keywords = list(settings.get("bank_keywords", []))
    bank_org_keywords = config.bank_org_keywords_from_settings(settings)
    strategic_keywords = list(settings.get("strategic_keywords", []))
    consulting_include_keywords = list(settings.get("consulting_include_keywords", []))
    consulting_exclude_keywords = list(settings.get("consulting_exclude_keywords", []))

    lookback_threshold = datetime.now() - timedelta(days=lookback_days)
    tender_map: dict[str, dict[str, Any]] = {}
    stats = {
        "pages_scanned": 0,
        "rows_scanned": 0,
        "candidate_count": 0,
        "total_bank_related": 0,
        "total_documents": 0,
        "parsed_documents": 0,
        "total_failed": 0,
    }

    bank_scope = _scope_banks(settings, selected_bank_names)
    directory = fetch_epublish_bank_directory(session, log)
    targets = select_bank_entries(directory, bank_scope)
    stats["pages_scanned"] = 1 + len(targets)

    for bank_entry in targets:
        listings = fetch_epublish_tender_list(session, bank_entry, log)
        for listing in listings:
            stats["rows_scanned"] += 1
            published_at = listing.get("published_at")
            closing_at = listing.get("closing_at")
            try:
                if closing_at and datetime.fromisoformat(closing_at) < datetime.now():
                    continue
            except ValueError:
                pass
            if published_at:
                try:
                    if datetime.fromisoformat(published_at) < lookback_threshold and not closing_at:
                        continue
                except ValueError:
                    pass

            pre_score, pre_reasons = score_bank_relevance(
                listing.get("title", ""),
                listing.get("organization", ""),
                bank_keywords=bank_keywords,
                bank_org_keywords=bank_org_keywords,
                supporting_text=" ".join(
                    [
                        listing.get("organization_chain", ""),
                        bank_entry["bank_name"],
                        bank_entry["organisation_name"],
                    ]
                ),
            )
            if pre_score < pre_filter_score:
                continue

            listing_focus_match, _ = assess_opportunity_focus(
                listing.get("title", ""),
                listing.get("organization", ""),
                listing.get("organization_chain", ""),
                focus_mode=opportunity_focus,
                consulting_include_keywords=consulting_include_keywords,
                consulting_exclude_keywords=consulting_exclude_keywords,
            )
            if not listing_focus_match:
                continue

            stats["candidate_count"] += 1
            try:
                detail_data, detail_soup, detail_text = fetch_epublish_tender_detail(session, listing, log)
            except Exception as exc:  # noqa: BLE001
                stats["total_failed"] += 1
                log("scraper", "Failed to fetch ePublish tender detail", {"url": listing.get("detail_url"), "error": str(exc)})
                continue

            tender = {**listing, **{key: value for key, value in detail_data.items() if key != "metadata"}}
            tender["tender_uid"] = build_tender_uid(
                tender.get("organization", ""),
                tender.get("tender_ref_no", ""),
                tender.get("tender_external_id", ""),
                tender.get("detail_url", ""),
                title=tender.get("title", ""),
                published_at=tender.get("published_at", ""),
                closing_at=tender.get("closing_at", ""),
            )

            try:
                documents = resolve_epublish_documents(session, tender, detail_soup, detail_text, log)
            except Exception as exc:  # noqa: BLE001
                stats["total_failed"] += 1
                log("scraper", "Failed to resolve tender documents", {"url": tender.get("detail_url"), "error": str(exc)})
                documents = [
                    {
                        "name": "Tender detail page",
                        "document_type": "external-page",
                        "source_url": tender.get("detail_url"),
                        "download_url": tender.get("detail_url"),
                        "local_path": None,
                        "content_type": "text/html",
                        "file_extension": ".html",
                        "file_size_bytes": None,
                        "parse_status": "linked",
                        "extracted_text": detail_text,
                        "summary": _summarize_document_text(detail_text),
                        "metadata": {"note": str(exc)},
                    }
                ]

            supporting_text, primary_document_summary = _document_text_bundle(documents, detail_text)

            final_score, final_reasons = score_bank_relevance(
                tender.get("title", ""),
                tender.get("organization", ""),
                bank_keywords=bank_keywords,
                bank_org_keywords=bank_org_keywords,
                supporting_text=" ".join([tender.get("work_description") or "", supporting_text, bank_entry["bank_name"]]),
            )
            if final_score < minimum_relevance:
                continue

            focus_match, focus_details = assess_opportunity_focus(
                tender.get("title", ""),
                tender.get("organization", ""),
                " ".join([tender.get("work_description") or "", detail_text]),
                focus_mode=opportunity_focus,
                consulting_include_keywords=consulting_include_keywords,
                consulting_exclude_keywords=consulting_exclude_keywords,
            )
            if not focus_match:
                continue

            metadata = detail_data.get("metadata", {})
            metadata.update(
                {
                    "bank_name": bank_entry["bank_name"],
                    "bank_group": bank_entry["bank_group"],
                    "directory_organisation_name": bank_entry["organisation_name"],
                    "organisation_chain": listing.get("organization_chain"),
                    **focus_details,
                }
            )

            tender["_supporting_text"] = supporting_text
            tender["_primary_document_summary"] = primary_document_summary
            tender["relevance_score"] = final_score
            tender["relevance_reasons"] = list(
                dict.fromkeys([f"Bank directory match: {bank_entry['bank_name']}"] + pre_reasons + final_reasons + focus_details["focus_reasons"])
            )
            tender["tags"] = derive_tags(
                " ".join([tender.get("title") or "", tender.get("work_description") or "", supporting_text]),
                strategic_keywords,
            )
            tender["priority"] = "Low"
            tender["matched_watchlists"] = []
            tender["structured_dates"] = {
                "published_at": tender.get("published_at"),
                "closing_at": tender.get("closing_at"),
                "opening_at": tender.get("opening_at"),
                "document_start_at": tender.get("document_start_at"),
                "document_end_at": tender.get("document_end_at"),
                "bid_start_at": tender.get("bid_start_at"),
                "clarification_start_at": tender.get("clarification_start_at"),
                "clarification_end_at": tender.get("clarification_end_at"),
            }
            tender["submission_mode"] = tender.get("submission_mode") or "Online through ePublishing"
            tender["document_status"] = "downloaded" if any(item.get("local_path") for item in documents) else "linked"
            tender["summary_status"] = "ready" if supporting_text or tender.get("work_description") else "metadata-only"
            primary_document = _select_primary_document(documents)
            tender["primary_document_url"] = (
                (primary_document or {}).get("download_url")
                or (primary_document or {}).get("source_url")
                or tender.get("detail_url")
            )
            tender["primary_document_path"] = (primary_document or {}).get("local_path")
            tender["primary_document_name"] = (primary_document or {}).get("name")
            tender["metadata"] = metadata
            tender["priority"] = determine_priority(tender)
            summarize_tender(tender, settings=settings, log=log)
            tender["matched_watchlists"] = match_watchlists(tender, watchlists)
            tender["source_hash"] = stable_hash(
                {
                    "title": tender.get("title"),
                    "ref": tender.get("tender_ref_no"),
                    "external_id": tender.get("tender_external_id"),
                    "org": tender.get("organization"),
                    "bank_name": bank_entry["bank_name"],
                    "closing_at": tender.get("closing_at"),
                    "work_description": tender.get("work_description"),
                    "summary_business": tender.get("summary_business"),
                    "emd_amount": tender.get("emd_amount"),
                    "tender_fee": tender.get("tender_fee"),
                    "priority": tender.get("priority"),
                }
            )
            tender["documents"] = documents
            tender_map[tender["tender_uid"]] = tender

            stats["total_bank_related"] += 1
            stats["total_documents"] += len(documents)
            stats["parsed_documents"] += sum(1 for item in documents if item.get("parse_status") == "parsed")
            time.sleep(config.REQUEST_DELAY_SECONDS)

    results = list(tender_map.values())
    results.sort(key=lambda item: (item.get("priority") != "High", item.get("closing_at") or "9999", item.get("title") or ""))
    return {"tenders": results, **stats}
