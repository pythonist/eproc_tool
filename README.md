# Bank Tender Command Center

React + FastAPI tool for scraping bank-oriented tenders, mirroring tender details, reviewing PDFs, and sending digest emails with an attached Excel register.

## Usage guide

- See `USER_GUIDE.md` for tab-by-tab behavior, scraping flow, and auto-mail flow.

## What changed

- Horizontal desktop-style top navigation using Material UI.
- Bank logos stored locally in the repo for common issuers in the current workflow.
- Email digests no longer include `http://127.0.0.1:5173` or stale issuer detail links.
- Every digest now attaches an Excel register; PDFs are attached when available and within limits.
- Mail settings support Gmail and Outlook / Microsoft 365 host selection from the UI.

## Setup

1. Run `setup_env.bat` from the repo root.
2. Review `backend/.env` and add real SMTP credentials.
3. Start both services with `start_all.bat`.

Manual install alternative:
   - Backend: `python -m venv backend\\venv` then `backend\\venv\\Scripts\\pip install -r backend\\requirements.txt`
   - Frontend: `cd frontend && npm install`

## Git / portability

- The repo is self-contained: `setup_env.bat`, `start_all.bat`, `start_backend.bat`, and `start_frontend.bat` all live in the repo root.
- `.gitignore` excludes `node_modules`, `venv`, runtime data, logs, secrets, build output, and local editor artifacts.
- Do not commit `backend/.env`, `backend/data`, `frontend/node_modules`, or `frontend/dist`.
- On another laptop, clone the repo, run `setup_env.bat`, update `backend/.env`, then run `start_all.bat`.

## Mail notes

- Outlook / Exchange Online works when authenticated SMTP is allowed for the mailbox.
- If your tenant blocks SMTP AUTH, use a relay or approved service account.

## Headless schedule

- `backend/run_scheduled_digest.py` runs the configured scrape mode, rebuilds the shortlist-driven digest, and writes status to `scrape_runs`, `email_logs`, and `audit_logs`.
- `run_tender_job.ps1` is the Windows wrapper for Task Scheduler. It resolves the backend venv automatically when present and writes a timestamped log file to `logs/`.
- Default command for Task Scheduler:
  - `powershell.exe -ExecutionPolicy Bypass -NoProfile -File "E:\VS CODE Backup\Trae\Eproc\eprocure_app\run_tender_job.ps1"`
- Useful flags for manual checks:
  - `-DryRun`: prepare the digest without sending email.
  - `-SkipScrape`: reuse current SQLite data and only prepare/send the digest.
  - `-Force`: run even if the SQLite schedule toggle is disabled.

## Review queue and idempotency

- Review Queue semantics are explicit in the backend now: a tender enters the queue only if it is bank-matched, not archived/closed, and is new in 24h, updated since the last successful run, due in 7 days, manually shortlisted, marked `Interested` / `Submitted`, or currently `High` priority.
- Lifecycle stages are exposed as: `discovered`, `enriched`, `docs_pending`, `docs_parsed`, `shortlisted`, `dispatched`, `archived`, and `closed`.
- Scheduled digest sends suppress unchanged tenders that were already dispatched. A tender is redispatched only when digest-significant content changes or it crosses a tighter deadline urgency bucket.
