from __future__ import annotations

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.common.by import By
from selenium.webdriver.edge.options import Options as EdgeOptions
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

import config
import scraper


CENTRAL_LISTING_URL = "https://eprocure.gov.in/cppp/latestactivetendersnew/cpppdata"
PAGER_SELECTOR = "ul.pagination a, .pagination a, .pager a"
ROW_SELECTOR = "table tr"
FULL_CRAWL_PREVIEW_STRIDE = 15
FULL_CRAWL_WORKERS = 8
REQUEST_RETRY_COUNT = 4
BATCH_REQUEST_PAUSE_SECONDS = 0.08
BATCH_STALE_PAGE_LIMIT = 2
BROWSER_CANDIDATES = [
    ("chrome", Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")),
    ("chrome", Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe")),
    ("edge", Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")),
    ("edge", Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")),
]
THREAD_LOCAL = threading.local()


def _browser_target() -> tuple[str, str]:
    for browser_name, path in BROWSER_CANDIDATES:
        if path.exists():
            return browser_name, str(path)
    raise RuntimeError("No supported browser binary was found for Selenium automation.")


def _build_driver(visible: bool) -> webdriver.Chrome | webdriver.Edge:
    browser_name, binary_location = _browser_target()
    common_args = [
        "--window-size=1700,2200",
        "--disable-gpu",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--log-level=3",
    ]
    if browser_name == "edge":
        options = EdgeOptions()
        options.binary_location = binary_location
        for argument in common_args:
            options.add_argument(argument)
        if not visible:
            options.add_argument("--headless=new")
        return webdriver.Edge(options=options)

    options = ChromeOptions()
    options.binary_location = binary_location
    for argument in common_args:
        options.add_argument(argument)
    if not visible:
        options.add_argument("--headless=new")
    return webdriver.Chrome(options=options)


def _listing_url(page_number: int) -> str:
    return CENTRAL_LISTING_URL if page_number <= 1 else f"{CENTRAL_LISTING_URL}?page={page_number}"


def _build_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": config.HTTP_USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-IN,en;q=0.9",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        }
    )
    return session


def _thread_session() -> requests.Session:
    session = getattr(THREAD_LOCAL, "central_session", None)
    if session is None:
        session = _build_session()
        THREAD_LOCAL.central_session = session
    return session


def _safe_preview_driver(
    visible: bool,
    log: Callable[[str, str, dict[str, Any] | None], None],
) -> webdriver.Chrome | webdriver.Edge | None:
    try:
        return _build_driver(visible)
    except Exception as exc:  # noqa: BLE001
        if visible:
            raise
        log("scraper", "Selenium preview browser could not be started", {"error": str(exc)}, level="WARNING")
        return None


def _fetch_listing_html(session: requests.Session, page_number: int) -> tuple[str, str]:
    listing_url = _listing_url(page_number)
    last_error: Exception | None = None
    for attempt in range(1, REQUEST_RETRY_COUNT + 1):
        try:
            response = session.get(listing_url, timeout=config.REQUEST_TIMEOUT_SECONDS)
            response.raise_for_status()
            return listing_url, response.text
        except requests.RequestException as exc:
            last_error = exc
            time.sleep(min(2.0, 0.35 * attempt))
    if last_error is None:
        raise RuntimeError(f"Central listing request failed for page {page_number}.")
    raise last_error


def _preview_stride(crawl_mode: str, visible: bool) -> int:
    if crawl_mode == "batch":
        return 1
    if visible:
        return 8
    return FULL_CRAWL_PREVIEW_STRIDE


def _publish_progress(
    progress_callback: Callable[[dict[str, Any]], None] | None,
    *,
    crawl_mode: str,
    current_page: int,
    total_pages: int,
    total_tenders: int,
    step: str,
    preview_updated: bool = False,
) -> None:
    if progress_callback is None:
        return
    payload = {
        "mode": f"central-{crawl_mode}",
        "current_page": current_page,
        "total_pages": total_pages,
        "total_tenders": total_tenders,
        "step": step,
    }
    if preview_updated:
        payload["preview_updated_at"] = time.time()
    progress_callback(payload)


def _refresh_preview(
    driver: webdriver.Chrome | webdriver.Edge | None,
    *,
    page_number: int,
    crawl_mode: str,
    total_pages: int,
    total_tenders: int,
    progress_callback: Callable[[dict[str, Any]], None] | None,
) -> None:
    if driver is None:
        _publish_progress(
            progress_callback,
            crawl_mode=crawl_mode,
            current_page=page_number,
            total_pages=total_pages,
            total_tenders=total_tenders,
            step=f"Scanning central page {page_number} of {total_pages}",
            preview_updated=False,
        )
        return

    driver.get(_listing_url(page_number))
    WebDriverWait(driver, 30).until(EC.presence_of_element_located((By.CSS_SELECTOR, ROW_SELECTOR)))
    time.sleep(0.4)
    config.AUTOMATION_PREVIEW_PATH.write_bytes(driver.get_screenshot_as_png())
    _publish_progress(
        progress_callback,
        crawl_mode=crawl_mode,
        current_page=page_number,
        total_pages=total_pages,
        total_tenders=total_tenders,
        step=f"Scanning central page {page_number} of {total_pages}",
        preview_updated=True,
    )


def _split_listing_text(cell: Any) -> tuple[str, str, str, str]:
    title_link = cell.find("a", href=True)
    title = scraper.clean_text(title_link.get_text(" ", strip=True) if title_link else "")
    full_text = scraper.clean_text(cell.get_text(" ", strip=True))
    detail_url = urljoin("https://eprocure.gov.in", title_link["href"]) if title_link else ""
    remainder = full_text
    if title and full_text.startswith(title):
        remainder = full_text[len(title) :].strip(" /")
    elif title:
        remainder = full_text.replace(title, "", 1).strip(" /")
    extra_parts = [scraper.clean_text(part) for part in re.split(r"\s+/\s+", remainder) if scraper.clean_text(part)]
    tender_ref_no = extra_parts[0] if extra_parts else ""
    tender_external_id = extra_parts[1] if len(extra_parts) > 1 else ""

    decoded_ref_no, decoded_external_id = scraper.extract_central_identifiers(detail_url)
    if decoded_ref_no:
        tender_ref_no = decoded_ref_no
    if decoded_external_id:
        tender_external_id = decoded_external_id
    return title or full_text, tender_ref_no, tender_external_id, detail_url


def _map_bank_match(organization: str, title: str, bank_catalog: list[dict[str, Any]]) -> dict[str, Any] | None:
    candidates: list[tuple[int, dict[str, Any]]] = []
    for bank in bank_catalog:
        score = scraper._entry_match_score(organization, bank)
        if score == 0:
            score = max(score, scraper._entry_match_score(title, bank) // 2)
        if score > 0:
            candidates.append((score, bank))
    if not candidates:
        return None
    _, bank = max(candidates, key=lambda item: item[0])
    return bank


def _parse_totals(soup: BeautifulSoup) -> tuple[int, int]:
    text = soup.get_text("\n", strip=True)
    total_match = re.search(r"Total\s+Tenders\s*:?\s*([0-9,]+)", text, flags=re.IGNORECASE)
    total_tenders = int(total_match.group(1).replace(",", "")) if total_match else 0
    page_numbers = []
    for anchor in soup.select(PAGER_SELECTOR):
        label = scraper.clean_text(anchor.get_text(" ", strip=True))
        if label.isdigit():
            page_numbers.append(int(label))
    total_pages = max(page_numbers) if page_numbers else 1
    return total_pages, total_tenders


def _build_listing_tender(
    row: Any,
    page_number: int,
    listing_url: str,
    settings: dict[str, Any],
    watchlists: list[dict[str, Any]],
    *,
    crawl_mode: str,
) -> dict[str, Any] | None:
    cells = row.find_all("td")
    if len(cells) < 6:
        return None

    title, tender_ref_no, tender_external_id, detail_url = _split_listing_text(cells[4])
    organization = scraper.clean_text(cells[5].get_text(" ", strip=True))
    if not title or not organization:
        return None

    full_cell_text = scraper.clean_text(cells[4].get_text(" ", strip=True))
    bank_match = _map_bank_match(organization, title, config.bank_catalog_from_settings(settings))
    supporting_text = " ".join(part for part in [full_cell_text, organization] if part)
    if bank_match:
        supporting_text = f"{supporting_text} {bank_match['name']}"

    relevance_score, relevance_reasons = scraper.score_bank_relevance(
        title,
        organization,
        bank_keywords=list(settings.get("bank_keywords", [])),
        bank_org_keywords=config.bank_org_keywords_from_settings(settings),
        supporting_text=supporting_text,
    )
    if bank_match and relevance_score < 70:
        relevance_score = 70
        relevance_reasons = [f"Organisation match: {bank_match['name']}"] + relevance_reasons

    focus_match, focus_details = scraper.assess_opportunity_focus(
        title,
        organization,
        supporting_text,
        focus_mode=str(settings.get("opportunity_focus") or "consulting"),
        consulting_include_keywords=list(settings.get("consulting_include_keywords", [])),
        consulting_exclude_keywords=list(settings.get("consulting_exclude_keywords", [])),
    )

    tender = {
        "tender_uid": scraper.build_tender_uid(
            organization,
            tender_ref_no,
            tender_external_id,
            detail_url or listing_url,
            title=title,
            published_at=scraper.parse_datetime_value(cells[1].get_text(" ", strip=True)) or "",
            closing_at=scraper.parse_datetime_value(cells[2].get_text(" ", strip=True)) or "",
        ),
        "source_portal": "CPPP Central Listing",
        "listing_page": page_number,
        "listing_url": listing_url,
        "detail_url": detail_url,
        "document_page_url": detail_url,
        "primary_document_url": detail_url,
        "primary_document_path": None,
        "primary_document_name": "Central tender detail page",
        "document_status": "pending",
        "summary_status": "listing-ready",
        "corrigendum_status": scraper.clean_text(cells[6].get_text(" ", strip=True)) if len(cells) > 6 else None,
        "published_at": scraper.parse_datetime_value(cells[1].get_text(" ", strip=True)),
        "closing_at": scraper.parse_datetime_value(cells[2].get_text(" ", strip=True)),
        "opening_at": scraper.parse_datetime_value(cells[3].get_text(" ", strip=True)),
        "document_start_at": None,
        "document_end_at": None,
        "bid_start_at": None,
        "bid_end_at": None,
        "title": title,
        "tender_ref_no": tender_ref_no,
        "tender_external_id": tender_external_id,
        "organization": organization,
        "organization_type": None,
        "tender_type": None,
        "tender_category": None,
        "product_category": None,
        "product_sub_category": None,
        "location": None,
        "tender_fee": None,
        "emd_amount": None,
        "tender_value": None,
        "currency": "INR",
        "work_description": title,
        "contact_name": None,
        "contact_address": None,
        "submission_mode": "Central listing discovery",
        "relevance_score": relevance_score,
        "relevance_reasons": list(dict.fromkeys(relevance_reasons + focus_details["focus_reasons"])),
        "priority": "Low",
        "risk_flags": ["Central listing discovery only", "Detailed document enrichment pending"],
        "tags": scraper.derive_tags(f"{title} {organization}", list(settings.get("strategic_keywords", []))),
        "matched_watchlists": [],
        "status": "New",
        "summary_short": "",
        "summary_business": "",
        "scope_summary": "",
        "eligibility_summary": "",
        "pdf_summary": "",
        "recommended_action": "",
        "structured_dates": {
            "published_at": scraper.parse_datetime_value(cells[1].get_text(" ", strip=True)),
            "closing_at": scraper.parse_datetime_value(cells[2].get_text(" ", strip=True)),
            "opening_at": scraper.parse_datetime_value(cells[3].get_text(" ", strip=True)),
        },
        "metadata": {
            "crawl_mode": f"central-{crawl_mode}",
            "central_detail_url": detail_url,
            "central_listing_url": listing_url,
            "central_row_text": full_cell_text,
            "discovery_only": True,
            **focus_details,
        },
        "_supporting_text": supporting_text,
        "_primary_document_summary": "",
    }
    if bank_match:
        tender["metadata"]["bank_name"] = bank_match["name"]
        tender["metadata"]["bank_group"] = bank_match["group"]

    tender["priority"] = scraper.determine_priority(tender)
    scraper.summarize_tender(tender)
    tender["matched_watchlists"] = scraper.match_watchlists(tender, watchlists) if bank_match else []
    tender["source_hash"] = scraper.stable_hash(
        {
            "source_portal": tender["source_portal"],
            "listing_page": page_number,
            "title": tender["title"],
            "ref": tender["tender_ref_no"],
            "external_id": tender["tender_external_id"],
            "organization": tender["organization"],
            "published_at": tender["published_at"],
            "closing_at": tender["closing_at"],
            "priority": tender["priority"],
        }
    )
    return tender


def _page_result_from_soup(
    soup: BeautifulSoup,
    *,
    page_number: int,
    listing_url: str,
    settings: dict[str, Any],
    watchlists: list[dict[str, Any]],
    crawl_mode: str,
) -> dict[str, Any]:
    tender_map: dict[str, dict[str, Any]] = {}
    bank_names: set[str] = set()
    page_rows = 0
    candidate_count = 0
    for row in soup.select(ROW_SELECTOR)[1:]:
        tender = _build_listing_tender(row, page_number, listing_url, settings, watchlists, crawl_mode=crawl_mode)
        if tender is None:
            continue
        page_rows += 1
        tender_map[tender["tender_uid"]] = tender
        if tender.get("metadata", {}).get("bank_name"):
            candidate_count += 1
            bank_names.add(tender["metadata"]["bank_name"])
    return {
        "page_number": page_number,
        "listing_url": listing_url,
        "rows_scanned": page_rows,
        "candidate_count": candidate_count,
        "total_bank_related": candidate_count,
        "bank_names": bank_names,
        "tenders": list(tender_map.values()),
    }


def _fetch_page_result(
    page_number: int,
    settings: dict[str, Any],
    watchlists: list[dict[str, Any]],
    crawl_mode: str,
) -> dict[str, Any]:
    listing_url, html = _fetch_listing_html(_thread_session(), page_number)
    soup = BeautifulSoup(html, "html.parser")
    return _page_result_from_soup(
        soup,
        page_number=page_number,
        listing_url=listing_url,
        settings=settings,
        watchlists=watchlists,
        crawl_mode=crawl_mode,
    )


def _ingest_page_result(
    page_result: dict[str, Any],
    *,
    tender_map: dict[str, dict[str, Any]],
    encountered_banks: set[str],
    stats: dict[str, Any],
) -> None:
    for tender in page_result["tenders"]:
        tender_map[tender["tender_uid"]] = tender
    encountered_banks.update(page_result["bank_names"])
    stats["pages_scanned"] += 1
    stats["rows_scanned"] += page_result["rows_scanned"]
    stats["candidate_count"] += page_result["candidate_count"]
    stats["total_bank_related"] += page_result["total_bank_related"]
    stats["batch_end_page"] = max(stats["batch_end_page"], page_result["page_number"])


def _page_is_known_and_stale(
    page_result: dict[str, Any],
    *,
    known_tender_uids: set[str],
    latest_published_at: str | None,
) -> bool:
    tenders = page_result.get("tenders", [])
    if not tenders:
        return True
    if not all(tender.get("tender_uid") in known_tender_uids for tender in tenders):
        return False
    if not latest_published_at:
        return True
    return not any((tender.get("published_at") or "") > latest_published_at for tender in tenders)


def collect_central_tenders(
    settings: dict[str, Any],
    watchlists: list[dict[str, Any]],
    log: Callable[[str, str, dict[str, Any] | None], None],
    *,
    crawl_mode: str = "batch",
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
    browser_visible_override: bool | None = None,
    known_tender_uids: set[str] | None = None,
    latest_published_at: str | None = None,
) -> dict[str, Any]:
    crawl_mode = "full" if crawl_mode == "full" else "batch"
    start_page = 1
    batch_size = max(1, int(settings.get("central_batch_size", 25) or 25))
    visible_browser = bool(settings.get("central_browser_visible")) if browser_visible_override is None else bool(browser_visible_override)
    preview_driver = _safe_preview_driver(visible_browser, log) if visible_browser or crawl_mode == "batch" else None
    preview_stride = _preview_stride(crawl_mode, visible_browser)
    session = _build_session()
    known_tender_uids = set(known_tender_uids or set())

    tender_map: dict[str, dict[str, Any]] = {}
    encountered_banks: set[str] = set()
    stats = {
        "pages_scanned": 0,
        "rows_scanned": 0,
        "candidate_count": 0,
        "total_bank_related": 0,
        "total_failed": 0,
        "total_pages_available": 0,
        "total_tenders_available": 0,
        "batch_start_page": start_page,
        "batch_end_page": start_page,
        "next_page": start_page,
        "stop_reason": "running",
    }

    try:
        first_url, first_html = _fetch_listing_html(session, start_page)
        first_soup = BeautifulSoup(first_html, "html.parser")
        total_pages, total_tenders = _parse_totals(first_soup)
        stats["total_pages_available"] = total_pages
        stats["total_tenders_available"] = total_tenders

        if crawl_mode == "full":
            end_page = total_pages
        else:
            end_page = min(total_pages, start_page + batch_size - 1)

        first_page_result = _page_result_from_soup(
            first_soup,
            page_number=start_page,
            listing_url=first_url,
            settings=settings,
            watchlists=watchlists,
            crawl_mode=crawl_mode,
        )
        _refresh_preview(
            preview_driver,
            page_number=start_page,
            crawl_mode=crawl_mode,
            total_pages=total_pages,
            total_tenders=total_tenders,
            progress_callback=progress_callback,
        )
        _ingest_page_result(first_page_result, tender_map=tender_map, encountered_banks=encountered_banks, stats=stats)
        stale_page_count = (
            1
            if crawl_mode == "batch"
            and _page_is_known_and_stale(first_page_result, known_tender_uids=known_tender_uids, latest_published_at=latest_published_at)
            else 0
        )

        if crawl_mode == "full" and end_page > start_page:
            completed_pages = 1
            next_preview_page = min(end_page, start_page + preview_stride)
            with ThreadPoolExecutor(max_workers=FULL_CRAWL_WORKERS) as executor:
                future_map = {
                    executor.submit(_fetch_page_result, page_number, settings, watchlists, crawl_mode): page_number
                    for page_number in range(start_page + 1, end_page + 1)
                }
                for future in as_completed(future_map):
                    page_result = future.result()
                    _ingest_page_result(page_result, tender_map=tender_map, encountered_banks=encountered_banks, stats=stats)
                    completed_pages += 1
                    progress_page = min(end_page, start_page + completed_pages - 1)
                    should_refresh_preview = (
                        progress_page >= next_preview_page
                        or progress_page >= end_page
                        or page_result["page_number"] == end_page
                    )
                    if should_refresh_preview:
                        _refresh_preview(
                            preview_driver,
                            page_number=progress_page,
                            crawl_mode=crawl_mode,
                            total_pages=total_pages,
                            total_tenders=total_tenders,
                            progress_callback=progress_callback,
                        )
                        next_preview_page = min(end_page, progress_page + preview_stride)
                    else:
                        _publish_progress(
                            progress_callback,
                            crawl_mode=crawl_mode,
                            current_page=progress_page,
                            total_pages=total_pages,
                            total_tenders=total_tenders,
                            step=f"Scanning central page {progress_page} of {total_pages}",
                            preview_updated=False,
                        )
            stats["stop_reason"] = "full-crawl"
        else:
            for page_number in range(start_page + 1, end_page + 1):
                listing_url, html = _fetch_listing_html(session, page_number)
                soup = BeautifulSoup(html, "html.parser")
                page_result = _page_result_from_soup(
                    soup,
                    page_number=page_number,
                    listing_url=listing_url,
                    settings=settings,
                    watchlists=watchlists,
                    crawl_mode=crawl_mode,
                )
                should_refresh_preview = (
                    page_number == end_page
                    or page_number == total_pages
                    or (page_number - start_page) % preview_stride == 0
                )
                if should_refresh_preview:
                    _refresh_preview(
                        preview_driver,
                        page_number=page_number,
                        crawl_mode=crawl_mode,
                        total_pages=total_pages,
                        total_tenders=total_tenders,
                        progress_callback=progress_callback,
                    )
                else:
                    _publish_progress(
                        progress_callback,
                        crawl_mode=crawl_mode,
                        current_page=page_number,
                        total_pages=total_pages,
                        total_tenders=total_tenders,
                        step=f"Scanning central page {page_number} of {total_pages}",
                        preview_updated=False,
                    )
                _ingest_page_result(page_result, tender_map=tender_map, encountered_banks=encountered_banks, stats=stats)
                if crawl_mode == "batch":
                    if _page_is_known_and_stale(page_result, known_tender_uids=known_tender_uids, latest_published_at=latest_published_at):
                        stale_page_count += 1
                    else:
                        stale_page_count = 0
                    if stale_page_count >= BATCH_STALE_PAGE_LIMIT:
                        stats["stop_reason"] = "known-page-limit"
                        break
                if page_number < end_page:
                    time.sleep(BATCH_REQUEST_PAUSE_SECONDS)

        total_pages = stats["total_pages_available"] or max(1, stats["batch_end_page"])
        if crawl_mode == "batch":
            if stats["stop_reason"] == "running":
                stats["stop_reason"] = "portal-end" if stats["batch_end_page"] >= total_pages else "batch-limit"
            stats["next_page"] = 1
        else:
            if stats["stop_reason"] == "running":
                stats["stop_reason"] = "full-crawl"
            stats["next_page"] = 1

        results = list(tender_map.values())
        results.sort(key=lambda item: (item.get("listing_page") or 0, item.get("title") or ""))
        return {"tenders": results, "bank_names": sorted(encountered_banks), **stats}
    except Exception as exc:  # noqa: BLE001
        log(
            "scraper",
            "Central listing crawl failed",
            {"error": str(exc), "page": stats["batch_end_page"], "crawl_mode": crawl_mode},
            level="ERROR",
        )
        raise
    finally:
        session.close()
        if preview_driver is not None:
            preview_driver.quit()


def collect_central_tender_batch(
    settings: dict[str, Any],
    watchlists: list[dict[str, Any]],
    log: Callable[[str, str, dict[str, Any] | None], None],
    *,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
    browser_visible_override: bool | None = None,
) -> dict[str, Any]:
    return collect_central_tenders(
        settings,
        watchlists,
        log,
        crawl_mode="batch",
        progress_callback=progress_callback,
        browser_visible_override=browser_visible_override,
    )
