from __future__ import annotations

import os
import re
from pathlib import Path

from dotenv import load_dotenv


APP_DIR = Path(__file__).resolve().parent
PROJECT_DIR = APP_DIR.parent
ENV_PATH = APP_DIR / ".env"
DATA_DIR = APP_DIR / "data"
DOWNLOADS_DIR = DATA_DIR / "downloads"
AUTOMATION_DIR = DATA_DIR / "automation"
AUTOMATION_PREVIEW_PATH = AUTOMATION_DIR / "central_preview.png"
REPORTS_DIR = PROJECT_DIR / "reports"
LOG_DIR = PROJECT_DIR / "logs"
DB_PATH = DATA_DIR / "eprocure.db"
LOG_FILE = LOG_DIR / "backend.log"

load_dotenv(ENV_PATH, override=False)


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def ensure_directories() -> None:
    for path in (DATA_DIR, DOWNLOADS_DIR, AUTOMATION_DIR, REPORTS_DIR, LOG_DIR):
        path.mkdir(parents=True, exist_ok=True)


SMTP_PROVIDER = os.getenv("EPROC_SMTP_PROVIDER", "gmail").strip().lower()
SMTP_HOST = os.getenv(
    "EPROC_SMTP_HOST",
    {
        "gmail": "smtp.gmail.com",
        "outlook": "smtp.office365.com",
    }.get(SMTP_PROVIDER, "smtp.gmail.com"),
)
SMTP_PORT = _env_int("EPROC_SMTP_PORT", 587)
SMTP_USE_TLS = _env_bool("EPROC_SMTP_USE_TLS", True)
SMTP_USERNAME = os.getenv("EPROC_SMTP_USERNAME", "").strip()
SMTP_PASSWORD = os.getenv("EPROC_SMTP_PASSWORD", "").strip()
SMTP_FROM = os.getenv("EPROC_SMTP_FROM", SMTP_USERNAME).strip()
DASHBOARD_URL = os.getenv("EPROC_DASHBOARD_URL", "").strip()
SUMMARY_PROVIDER = os.getenv("EPROC_SUMMARY_PROVIDER", "extractive").strip().lower()
OLLAMA_BASE_URL = os.getenv("EPROC_OLLAMA_URL", "http://127.0.0.1:11434").strip().rstrip("/")
OLLAMA_MODEL = os.getenv("EPROC_OLLAMA_MODEL", "").strip()
OLLAMA_TIMEOUT_SECONDS = _env_int("EPROC_OLLAMA_TIMEOUT_SECONDS", 90)

REQUEST_TIMEOUT_SECONDS = _env_int("EPROC_REQUEST_TIMEOUT_SECONDS", 30)
REQUEST_DELAY_SECONDS = _env_float("EPROC_REQUEST_DELAY_SECONDS", 0.35)
HTTP_USER_AGENT = os.getenv(
    "EPROC_HTTP_USER_AGENT",
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
)

APP_STATUSES = [
    "New",
    "Reviewed",
    "Interested",
    "Not Relevant",
    "Submitted",
    "Archived",
]

PRIORITY_LEVELS = ["High", "Medium", "Low"]
SCHEDULE_FREQUENCIES = ["hourly", "daily", "fortnightly"]
SCHEDULE_MODES = ["central-batch", "central-full", "bank-enrichment"]
TENDER_LIFECYCLE_STAGES = [
    "discovered",
    "enriched",
    "docs_pending",
    "docs_parsed",
    "shortlisted",
    "dispatched",
    "archived",
    "closed",
]

BANK_CATALOG = [
    {"name": "Reserve Bank of India", "group": "Regulator", "aliases": ["reserve bank of india", "rbi"]},
    {
        "name": "National Bank for Agriculture and Rural Development (NABARD)",
        "group": "Development Bank",
        "aliases": ["national bank for agriculture and rural development", "nabard"],
    },
    {
        "name": "Small Industries Development Bank of India (SIDBI)",
        "group": "Development Bank",
        "aliases": ["small industries development bank of india", "sidbi"],
    },
    {"name": "National Housing Bank", "group": "Development Bank", "aliases": ["national housing bank", "nhb"]},
    {"name": "Export-Import Bank of India", "group": "Development Bank", "aliases": ["export import bank of india", "exim bank"]},
    {"name": "State Bank of India", "group": "PSU Bank", "aliases": ["state bank of india", "sbi"]},
    {"name": "Bank of Baroda", "group": "PSU Bank", "aliases": ["bank of baroda", "bob"]},
    {"name": "Punjab National Bank", "group": "PSU Bank", "aliases": ["punjab national bank", "pnb"]},
    {"name": "Canara Bank", "group": "PSU Bank", "aliases": ["canara bank"]},
    {"name": "Union Bank of India", "group": "PSU Bank", "aliases": ["union bank of india", "union bank", "uboi"]},
    {"name": "Indian Bank", "group": "PSU Bank", "aliases": ["indian bank"]},
    {"name": "Bank of India", "group": "PSU Bank", "aliases": ["bank of india", "boi"]},
    {"name": "Central Bank of India", "group": "PSU Bank", "aliases": ["central bank of india"]},
    {"name": "UCO Bank", "group": "PSU Bank", "aliases": ["uco bank"]},
    {"name": "Indian Overseas Bank", "group": "PSU Bank", "aliases": ["indian overseas bank", "iob"]},
    {"name": "Bank of Maharashtra", "group": "PSU Bank", "aliases": ["bank of maharashtra"]},
    {"name": "Punjab and Sind Bank", "group": "PSU Bank", "aliases": ["punjab and sind bank", "punjab & sind bank"]},
    {"name": "IDBI Bank", "group": "PSU Bank", "aliases": ["idbi bank"]},
    {"name": "HDFC Bank", "group": "Private Bank", "aliases": ["hdfc bank"]},
    {"name": "ICICI Bank", "group": "Private Bank", "aliases": ["icici bank"]},
    {"name": "Axis Bank", "group": "Private Bank", "aliases": ["axis bank"]},
    {"name": "Kotak Mahindra Bank", "group": "Private Bank", "aliases": ["kotak mahindra bank", "kotak bank"]},
    {"name": "IndusInd Bank", "group": "Private Bank", "aliases": ["indusind bank"]},
    {"name": "Yes Bank", "group": "Private Bank", "aliases": ["yes bank"]},
    {"name": "IDFC FIRST Bank", "group": "Private Bank", "aliases": ["idfc first bank", "idfc bank"]},
    {"name": "Federal Bank", "group": "Private Bank", "aliases": ["federal bank"]},
    {"name": "South Indian Bank", "group": "Private Bank", "aliases": ["south indian bank"]},
    {"name": "RBL Bank", "group": "Private Bank", "aliases": ["rbl bank"]},
    {"name": "Bandhan Bank", "group": "Private Bank", "aliases": ["bandhan bank"]},
    {"name": "AU Small Finance Bank", "group": "Small Finance Bank", "aliases": ["au small finance bank", "au bank"]},
    {"name": "Ujjivan Small Finance Bank", "group": "Small Finance Bank", "aliases": ["ujjivan small finance bank"]},
    {"name": "Equitas Small Finance Bank", "group": "Small Finance Bank", "aliases": ["equitas small finance bank"]},
    {"name": "ESAF Small Finance Bank", "group": "Small Finance Bank", "aliases": ["esaf small finance bank"]},
    {
        "name": "Regional Rural Banks",
        "group": "RRB",
        "aliases": ["regional rural bank", "rrb", "grameena bank", "gramin bank", "rural bank"],
    },
    {"name": "Cooperative Banks", "group": "Cooperative", "aliases": ["cooperative bank", "co-operative bank"]},
]


def _normalize_catalog_text(value: str | None) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip())


def normalize_bank_catalog_entry(entry: dict[str, object] | None) -> dict[str, object] | None:
    if not entry:
        return None
    name = _normalize_catalog_text(entry.get("name"))
    if not name:
        return None
    group = _normalize_catalog_text(entry.get("group")) or "Custom Bank"
    aliases = [
        _normalize_catalog_text(item)
        for item in (entry.get("aliases") or [])
        if _normalize_catalog_text(item)
    ]
    aliases = list(dict.fromkeys([name, *aliases]))
    return {
        "name": name,
        "group": group,
        "aliases": aliases,
    }


def bank_catalog_from_settings(settings: dict[str, object] | None = None) -> list[dict[str, object]]:
    merged: list[dict[str, object]] = []
    by_name: dict[str, dict[str, object]] = {}

    for item in BANK_CATALOG:
        normalized = normalize_bank_catalog_entry(item)
        if normalized is None:
            continue
        key = str(normalized["name"]).lower()
        by_name[key] = normalized
        merged.append(normalized)

    for item in (settings or {}).get("custom_bank_catalog", []) or []:
        normalized = normalize_bank_catalog_entry(item if isinstance(item, dict) else None)
        if normalized is None:
            continue
        key = str(normalized["name"]).lower()
        existing = by_name.get(key)
        if existing is not None:
            existing["aliases"] = list(dict.fromkeys([*(existing.get("aliases") or []), *(normalized.get("aliases") or [])]))
            if not existing.get("group"):
                existing["group"] = normalized["group"]
            continue
        by_name[key] = normalized
        merged.append(normalized)

    return merged


def bank_org_keywords_from_settings(settings: dict[str, object] | None = None) -> list[str]:
    base_keywords = list((settings or {}).get("bank_org_keywords", []) or [])
    catalog_aliases = [
        alias
        for bank in bank_catalog_from_settings(settings)
        for alias in (bank.get("aliases") or [])
    ]
    return list(dict.fromkeys([*base_keywords, *catalog_aliases]))

DEFAULT_BANK_KEYWORDS = [
    "bank",
    "banking",
    "psu bank",
    "public sector bank",
    "reserve bank of india",
    "rbi",
    "nabard",
    "sidbi",
    "regional rural bank",
    "rrb",
    "cooperative bank",
    "financial institution",
    "core banking",
    "cbs",
    "atm",
    "payment switch",
    "payment gateway",
    "aml",
    "anti money laundering",
    "kyc",
    "fraud monitoring",
    "credit card",
    "debit card",
    "treasury",
    "bfsi",
    "fintech",
]

DEFAULT_BANK_ORG_KEYWORDS = sorted(
    {
        alias
        for bank in BANK_CATALOG
        for alias in bank["aliases"]
    }
)

DEFAULT_STRATEGIC_KEYWORDS = [
    "cybersecurity",
    "security operations",
    "soc",
    "siem",
    "iam",
    "identity",
    "fraud",
    "aml",
    "kyc",
    "compliance",
    "audit",
    "analytics",
    "data warehouse",
    "data lake",
    "data analytics",
    "bi",
    "cloud",
    "core banking",
    "cbs",
    "payment gateway",
    "switch",
    "api",
    "middleware",
    "rpa",
    "call center",
    "crm",
    "dms",
    "server",
    "network",
    "storage",
    "disaster recovery",
]

DEFAULT_CONSULTING_INCLUDE_KEYWORDS = [
    "consultant",
    "consultancy",
    "advisory",
    "advisor",
    "assessment",
    "audit",
    "due diligence",
    "evaluation",
    "policy",
    "strategy",
    "transformation",
    "pmu",
    "program management",
    "professional service",
    "compliance",
    "risk management",
    "fraud monitoring",
    "expected credit loss",
    "insurance policy",
    "cyber security services",
    "cert-in",
    "implementation of guidelines",
    "gap assessment",
    "governance",
]

DEFAULT_CONSULTING_EXCLUDE_KEYWORDS = [
    "architect",
    "electrical",
    "civil",
    "furnishing",
    "interior",
    "premises",
    "lease",
    "desktop",
    "printer",
    "scanner",
    "passbook",
    "server",
    "storage",
    "network",
    "switch",
    "gpu",
    "lift",
    "plumbing",
    "carpentry",
    "ac work",
    "air conditioning",
    "furniture",
    "cabling",
    "security guard",
    "hardware",
    "supply",
    "installation",
    "sitc",
    "containerization",
]

DEFAULT_WATCHLISTS = [
    {
        "name": "PSU Banks",
        "keywords": ["bank", "banking", "branch", "atm"],
        "org_keywords": ["union bank", "state bank", "bank of baroda", "canara bank"],
        "strategic_keywords": [],
        "min_score": 70,
        "recipient_emails": [],
        "active": True,
    },
    {
        "name": "RBI / NABARD",
        "keywords": ["rbi", "reserve bank", "nabard", "sidbi"],
        "org_keywords": ["rbi", "reserve bank of india", "nabard", "sidbi"],
        "strategic_keywords": ["compliance", "audit", "analytics"],
        "min_score": 75,
        "recipient_emails": [],
        "active": True,
    },
    {
        "name": "Cybersecurity",
        "keywords": ["security", "cybersecurity", "soc", "siem"],
        "org_keywords": [],
        "strategic_keywords": ["cybersecurity", "soc", "siem", "iam"],
        "min_score": 60,
        "recipient_emails": [],
        "active": True,
    },
    {
        "name": "Core Banking / CBS",
        "keywords": ["core banking", "cbs", "switch", "payment gateway"],
        "org_keywords": [],
        "strategic_keywords": ["core banking", "cbs", "payment gateway", "api"],
        "min_score": 60,
        "recipient_emails": [],
        "active": True,
    },
]

DEFAULT_SETTINGS = {
    "lookback_days": 14,
    "max_pages": 60,
    "minimum_relevance_score": 60,
    "pre_filter_score": 28,
    "central_batch_size": 25,
    "central_next_page": 1,
    "central_total_pages": 0,
    "central_total_tenders": 0,
    "central_browser_visible": False,
    "opportunity_focus": "consulting",
    "bank_keywords": DEFAULT_BANK_KEYWORDS,
    "bank_org_keywords": DEFAULT_BANK_ORG_KEYWORDS,
    "strategic_keywords": DEFAULT_STRATEGIC_KEYWORDS,
    "consulting_include_keywords": DEFAULT_CONSULTING_INCLUDE_KEYWORDS,
    "consulting_exclude_keywords": DEFAULT_CONSULTING_EXCLUDE_KEYWORDS,
    "attach_excel_to_email": True,
    "attach_documents_to_email": True,
    "max_email_attachments": 4,
    "max_email_attachment_mb": 18,
    "max_single_email_attachment_mb": 8,
    "send_empty_digest": False,
    "mail_provider": SMTP_PROVIDER,
    "sender_email": SMTP_FROM,
    "smtp_host": SMTP_HOST,
    "smtp_port": SMTP_PORT,
    "summary_provider": SUMMARY_PROVIDER,
    "ollama_base_url": OLLAMA_BASE_URL,
    "ollama_model": OLLAMA_MODEL,
    "dashboard_url": DASHBOARD_URL,
    "selected_bank_names": [],
    "custom_bank_catalog": [],
    "digest_selected_uids": [],
}

DEFAULT_SCHEDULE = {
    "job_name": "daily_digest",
    "enabled": False,
    "run_time": "08:30",
    "frequency": "daily",
    "mode": "central-full",
    "auto_send": False,
    "attach_documents": True,
    "last_run_at": None,
    "last_status": None,
}

DOCUMENT_CAPTCHA_RETRIES = _env_int("EPROC_DOCUMENT_CAPTCHA_RETRIES", 4)

REQUEST_HEADERS = {
    "User-Agent": HTTP_USER_AGENT,
    "Accept-Language": "en-US,en;q=0.9",
}

ensure_directories()
