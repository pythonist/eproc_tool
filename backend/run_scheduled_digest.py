from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import config
from database import Database
from email_service import EmailConfigurationError
from workflow_service import WorkflowConfigurationError, dispatch_digest, execute_scrape_run, normalize_string_list


EXIT_OK = 0
EXIT_CONFIGURATION_ERROR = 1
EXIT_SCRAPE_FAILURE = 2
EXIT_DIGEST_FAILURE = 3


def _timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the configured scheduled scrape and digest workflow.")
    parser.add_argument("--force", action="store_true", help="Run even when the SQLite schedule is disabled.")
    parser.add_argument("--skip-scrape", action="store_true", help="Reuse the current database and only prepare/send the digest.")
    parser.add_argument("--dry-run", action="store_true", help="Prepare and log the digest without sending email.")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    db = Database(config.DB_PATH)
    db.initialize()
    schedule = db.get_schedule()
    settings = db.get_settings()

    def log_event(source: str, message: str, metadata: dict[str, Any] | None = None, level: str = "INFO") -> None:
        print(f"[{_timestamp()}] {level.upper():<7} {source}: {message}")
        if metadata:
            print(f"[{_timestamp()}] DETAIL  {metadata}")
        db.log(source, message, level=level, metadata=metadata)

    if not schedule.get("enabled") and not args.force:
        log_event("scheduler", "Scheduled digest skipped because the SQLite schedule is disabled.", {"job_name": schedule.get("job_name")})
        return EXIT_OK

    selected_bank_names = normalize_string_list(settings.get("selected_bank_names"))
    include_excel_attachment = bool(settings.get("attach_excel_to_email", True))
    skip_duplicate_dispatch = bool(schedule.get("auto_send"))

    if not args.skip_scrape:
        try:
            scrape_result = execute_scrape_run(
                db,
                log_event,
                trigger_type="scheduled-task",
                mode=str(schedule.get("mode") or config.DEFAULT_SCHEDULE["mode"]).lower(),
                send_email_after=False,
                include_attachments=bool(schedule.get("attach_documents")),
                include_excel_attachment=include_excel_attachment,
                selected_bank_names=selected_bank_names or None,
                progress_callback=None,
            )
            log_event(
                "scheduler",
                "Scheduled scrape completed.",
                {
                    "run_id": scrape_result["run_id"],
                    "new_tenders": scrape_result["scrape_run"]["new_tender_count"],
                    "updated_tenders": scrape_result["scrape_run"]["updated_tender_count"],
                },
            )
        except WorkflowConfigurationError as exc:
            log_event("scheduler", "Scheduled scrape configuration failed.", {"error": str(exc)}, level="ERROR")
            return EXIT_CONFIGURATION_ERROR
        except Exception as exc:  # noqa: BLE001
            log_event("scheduler", "Scheduled scrape failed.", {"error": str(exc)}, level="ERROR")
            return EXIT_SCRAPE_FAILURE
    else:
        log_event("scheduler", "Skipping scrape because --skip-scrape was provided.")

    try:
        digest_result = dispatch_digest(
            db,
            log_event,
            include_attachments=bool(schedule.get("attach_documents")),
            include_excel_attachment=include_excel_attachment,
            selected_bank_names=selected_bank_names or None,
            auto_send=bool(schedule.get("auto_send")) and not args.dry_run,
            skip_unchanged_tenders=skip_duplicate_dispatch,
        )
    except WorkflowConfigurationError as exc:
        # "No shortlisted tenders" is an expected no-op for some days; it is logged in email_logs as skipped.
        if "No shortlisted tenders" in str(exc) or "No changed shortlisted tenders" in str(exc):
            log_event("scheduler", "Digest preparation produced no shortlisted tenders.", {"detail": str(exc)})
            return EXIT_OK
        log_event("scheduler", "Digest preparation failed.", {"error": str(exc)}, level="ERROR")
        return EXIT_DIGEST_FAILURE
    except EmailConfigurationError as exc:
        log_event("scheduler", "Digest delivery failed.", {"error": str(exc)}, level="ERROR")
        return EXIT_DIGEST_FAILURE
    except Exception as exc:  # noqa: BLE001
        log_event("scheduler", "Unexpected digest failure.", {"error": str(exc)}, level="ERROR")
        return EXIT_DIGEST_FAILURE

    log_event(
        "scheduler",
        "Scheduled digest completed.",
        {
            "status": digest_result["status"],
            "tender_count": digest_result["tender_count"],
            "attachment_count": digest_result["attachment_count"],
            "auto_send": bool(schedule.get("auto_send")) and not args.dry_run,
        },
    )
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
