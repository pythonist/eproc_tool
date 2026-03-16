# Bank Tender Command Center User Guide

This guide explains what each tab does, which actions actually run the scraper, and how the email flow works.

## Short answer

- To run the scraper manually: use the `Automation` tab.
- To review what is currently stored: use `Tender Database` and `Review Queue`.
- To send mail manually: use `Notifications`.
- To send mail automatically after a scheduled scrape: use `Schedule` and enable `Send notification email after the scheduled scrape`.

## What each tab does

### `Dashboard`

Use this as the landing page.

- Shows current issues, latest arrivals, and a compact latest register.
- Good for quick inspection.
- Does not run scraping.
- Does not send email.

### `Automation`

This is the manual scraper control center.

- `Run Central Batch`: scans the central portal in batch mode.
- `Batch With Live Browser`: same, but with visible browser activity.
- `Reset Checkpoint + Batch`: restarts batch scanning from page 1.
- `Run Full Central Crawl`: full central crawl from the beginning.
- `Full Crawl With Live Browser`: full crawl with visible browser.
- `Run Bank Enrichment`: refreshes bank detail pages, documents, summaries, and bank-matched tenders.
- `Send notification email after this manual crawl`: optional manual auto-send using the same digest shortlist and recipients as `Notifications`.

Important:

- The top bank selector affects manual one-bank enrichment runs.
- If the top selector is set to one bank, manual enrichment runs only for that bank.
- This tab runs the scraper manually.
- This tab does not itself schedule recurring runs.

### `Tender Database`

This is the full stored tender register.

- Shows raw and enriched tenders already stored in the database.
- Use it to filter by bank, organisation, source, scope, status, documents, and keywords.
- Shows `Last Scraped` so you know when each row was refreshed.
- Good for auditing what has already been captured.

Important:

- This tab does not scrape.
- This tab shows current stored data.

### `Review Queue`

This is the working list for decision-making.

- Narrower than the full database.
- Focuses on bank-matched tenders that are relevant for review.
- Use this for shortlist decisions, workflow status, and opening tender detail modals.
- Shows `Last Scraped`.

Important:

- This tab does not scrape.
- This tab is where users review current tenders.

### `Documents`

This is the tender document and summary view for the selected tender.

- Shows stored document summaries, structured output, risks, recommended action, and source links.
- Useful after a tender has already been captured.

Important:

- This tab does not scrape by itself.
- It reads from stored tender and document data.

### `Saved Filters`

This stores reusable keyword filters.

- Use it to create repeatable monitoring profiles.
- Shows current live matches for each saved filter.

Important:

- This tab does not scrape.
- This tab does not send email directly.

### `Schedule`

This controls automatic recurring runs.

- Enables hourly, daily, or fortnightly scheduled scraping.
- Lets you choose the scrape mode.
- Controls whether notification email is sent automatically after the scheduled scrape.
- Shows the current scheduled bank scope and mail readiness.

This is the answer to:

- "Which tab will send the mail automatically when new tenders are found?"

Operationally, the answer is:

- `Schedule`
- Enable the schedule.
- Enable `Send notification email after the scheduled scrape`.

Important:

- Auto-send happens after a scheduled scrape finishes.
- The system does not blindly resend everything every time.
- Already-dispatched unchanged tenders are suppressed.

### `Notifications`

This is the manual dispatch tab.

- Shows the current notification register.
- Lets you export Excel.
- Lets you send the notification immediately.
- Shows notification scope, attachment plan, and recipients.

Important:

- This tab sends mail manually.
- This tab does not schedule automatic mail.

### `Recipients`

This stores who receives notifications.

- Add, edit, or remove recipient records.
- Only active recipients are used for mail sending.

### `Audit Logs`

This is the operational history.

- Recent scrape runs.
- Email history.
- Backend audit trail.

Use this to answer:

- Did the scraper run?
- Did email send?
- What failed?

### `Settings`

This is the configuration tab.

- Crawl rules.
- Mail sender defaults.
- Keyword rules.
- Scheduled bank scope.
- Custom bank catalog.

Use this to:

- Add a new bank.
- Change matching keywords.
- Define which banks the scheduler tracks.

## Main flows

### Flow 1: Review existing tenders

1. Open `Tender Database` to inspect all stored tenders.
2. Filter by bank, organisation, status, or last scraped.
3. Open `Review Queue` to work only on relevant tenders.
4. Open a tender row to inspect the modal and documents.

### Flow 2: Run the scraper manually

1. Use the top bank selector.
2. If you want all banks, keep it on `All Indian Banks`.
3. If you want one bank only, choose that bank in the top selector.
4. Open `Automation`.
5. Run the crawl you want.

Recommended:

- Use `Run Central Batch` for normal refreshes.
- Use `Run Full Central Crawl` only when you want a broad rescan.
- Use `Run Bank Enrichment` when you mainly want bank detail pages, documents, and summaries refreshed.
- Enable `Send notification email after this manual crawl` if you want the latest digest mailed right after the run completes.

### Flow 3: Add a new bank and scrape only that bank

1. Open `Settings`.
2. Go to `Custom Bank Catalog`.
3. Add the bank name, group, and aliases.
4. Save settings.
5. Use the top bank selector to choose that bank.
6. Open `Automation`.
7. Run `Run Bank Enrichment` for a one-bank refresh.

Important:

- Adding a custom bank makes it available in bank filters and scope selection.
- Manual one-bank runs use the top selector.
- Scheduled runs use the bank list saved in `Settings`, not the temporary top selector.

### Flow 4: Automatic scheduled scrape and auto-mail

1. Open `Settings`.
2. Select the banks that scheduled runs should track, or leave blank for all banks.
3. Open `Schedule`.
4. Enable automatic scrape.
5. Choose frequency and scrape mode.
6. Enable `Send notification email after the scheduled scrape`.
7. Save schedule.

What happens next:

- The backend runs on the schedule.
- It performs the configured scrape.
- It rebuilds the digest shortlist.
- It sends notification mail automatically if mail is ready and eligible tenders exist.
- Unchanged already-dispatched tenders are suppressed.

## Common confusion cleared up

### "Which tab scans current tenders?"

If you mean "which tab runs scanning":

- `Automation`

If you mean "which tab shows what is already scanned":

- `Tender Database`
- `Review Queue`

### "Which tab runs the scraper?"

- `Automation` for manual runs
- `Schedule` for recurring automatic runs

### "Which tab sends email automatically?"

- `Schedule` controls automatic email after scheduled scrape
- `Notifications` is for manual send only

### "Which bank list does the scheduler use?"

- The saved bank scope in `Settings`

### "Which bank list does a manual one-bank run use?"

- The current top bank selector

## Practical recommendation

For normal usage:

1. Add or maintain banks in `Settings`.
2. Use `Automation` to refresh data manually when needed.
3. Use `Tender Database` for full audit and filtering.
4. Use `Review Queue` for actual tender review.
5. Use `Notifications` for manual dispatch.
6. Use `Schedule` only for recurring unattended runs and automatic mail.
