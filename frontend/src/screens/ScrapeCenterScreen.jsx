import { Pill, SectionCard, StatCard } from "../components";
import { formatDateTime } from "../utils";

const CENTRAL_PORTAL_URL = "https://eprocure.gov.in/cppp/latestactivetendersnew/cpppdata";
const EPUBLISH_DIRECTORY_URL = "https://eprocure.gov.in/epublish/app?component=%24DirectLink_0&page=FrontEndOrganisationListing&service=page";

export function ScrapeCenterScreen({
  latestRun,
  bankScopeLabel,
  scrapeState,
  databaseOverview,
  settings,
  busy,
  sendEmailAfterRun,
  onToggleSendEmailAfterRun,
  mailStatus,
  onRunCentralScrape,
  onRunCentralScrapeLive,
  onRunFullCentralScrape,
  onRunFullCentralScrapeLive,
  onRunBankEnrichment,
  previewUrl,
}) {
  const groupedBanks = databaseOverview?.bank_distribution || [];
  const manualRuns = [
    {
      title: "Quick Central Refresh",
      badge: "Recommended",
      tone: "accent",
      description: "Scans the CPPP central listing from page 1, picks up the newest rows first, then stops once the crawler reaches already-known stale pages.",
      bestFor: "Normal manual refreshes when you want the latest tenders quickly.",
      result: "Refreshes the central listing and then updates bank-matched detail pages.",
      actionLabel: "Run Quick Refresh",
      onClick: onRunCentralScrape,
    },
    {
      title: "Full Central Rescan",
      badge: "Deep scan",
      tone: "warning",
      description: "Scans every available CPPP central page before running the bank detail refresh.",
      bestFor: "Broad recovery, validation, or rebuilding the latest full picture.",
      result: "Longest run, but gives the widest central-listing coverage.",
      actionLabel: "Run Full Rescan",
      onClick: onRunFullCentralScrape,
    },
    {
      title: "Bank Detail Refresh",
      badge: bankScopeLabel,
      tone: "",
      description: "Skips the central listing crawl and only refreshes bank detail pages, downloaded documents, and generated summaries.",
      bestFor: "Refreshing one bank or reprocessing bank-specific detail pages.",
      result: "Uses the current top-bar bank scope for the enrichment run.",
      actionLabel: "Refresh Bank Details",
      onClick: onRunBankEnrichment,
    },
  ];
  const advancedActions = [
    {
      title: "Quick Refresh With Visible Browser",
      description: "Runs the same quick refresh but keeps the Selenium browser open so you can watch the portal and debug interaction issues.",
      actionLabel: "Run Visible Quick Refresh",
      onClick: onRunCentralScrapeLive,
    },
    {
      title: "Full Rescan With Visible Browser",
      description: "Runs the full rescan with a visible browser session. Useful for diagnostics, but slower and noisier than the normal run.",
      actionLabel: "Run Visible Full Rescan",
      onClick: onRunFullCentralScrapeLive,
    },
  ];

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <span className="dashboard-kicker">Manual control</span>
          <h2>Automation Control</h2>
          <p>Pick a bank scope, choose one of three clear manual actions, and only open operator tools when you need browser-level diagnostics.</p>
        </div>
        <div className="action-row">
          <Pill tone="accent">{bankScopeLabel}</Pill>
          <Pill tone={scrapeState?.running ? "warning" : "success"}>{scrapeState?.running ? "Automation running" : "Ready"}</Pill>
        </div>
      </div>

      <div className="grid-4">
        <StatCard label="Portal Rows" value={databaseOverview?.central_total_tenders || 0} meta={`${databaseOverview?.central_total_pages || 0} pages reported`} />
        <StatCard label="Current Rows" value={databaseOverview?.stored_tenders || 0} meta="Live unique tenders in database" />
        <StatCard label="New 24h" value={databaseOverview?.new_last_24h || 0} meta="Rows carrying the New tag" />
        <StatCard label="Last Scan Rows" value={latestRun?.rows_scanned || 0} meta={`${latestRun?.pages_scanned || 0} pages scanned`} />
      </div>

      <div className="grid-2">
        <SectionCard title="Start a Manual Run" subtitle={`The top bank selector only affects bank enrichment. Current enrichment scope: ${bankScopeLabel}.`}>
          <div className="step-grid automation-step-grid">
            <div className="step-card">
              <span>Step 1</span>
              <strong>Set the bank scope in the top bar if you want a bank-specific enrichment run.</strong>
            </div>
            <div className="step-card">
              <span>Step 2</span>
              <strong>Choose one clear action below instead of sorting through six similar buttons.</strong>
            </div>
          </div>

          <div className="run-mode-grid">
            {manualRuns.map((run) => (
              <div key={run.title} className={`run-mode-card${run.tone === "accent" ? " is-recommended" : ""}`}>
                <div className="run-mode-head">
                  <div>
                    <div className="card-kicker">{run.title}</div>
                    <h3>{run.actionLabel}</h3>
                  </div>
                  <Pill tone={run.tone}>{run.badge}</Pill>
                </div>
                <p className="run-mode-description">{run.description}</p>
                <div className="run-mode-meta">
                  <div>
                    <span>Best for</span>
                    <strong>{run.bestFor}</strong>
                  </div>
                  <div>
                    <span>What it does</span>
                    <strong>{run.result}</strong>
                  </div>
                </div>
                <button className={run.tone === "accent" ? "button" : "button-secondary"} type="button" disabled={busy || scrapeState?.running} onClick={run.onClick}>
                  {run.actionLabel}
                </button>
              </div>
            ))}
          </div>

          <details className="settings-collapse automation-advanced-panel">
            <summary className="settings-collapse-summary">Advanced operator tools</summary>
            <div className="settings-scroll-panel">
              <div className="advanced-action-list">
                {advancedActions.map((action) => (
                  <div key={action.title} className="advanced-action-item">
                    <div className="advanced-action-copy">
                      <strong>{action.title}</strong>
                      <div className="text-muted">{action.description}</div>
                    </div>
                    <button className="button-secondary" type="button" disabled={busy || scrapeState?.running} onClick={action.onClick}>
                      {action.actionLabel}
                    </button>
                  </div>
                ))}
              </div>
              <div className="advanced-note">
                The old checkpoint reset button has been removed from the main workflow because the current quick refresh already starts from page 1.
              </div>
            </div>
          </details>

          <div className="automation-footer">
            <div className="field-inline">
              <input type="checkbox" checked={!!sendEmailAfterRun} onChange={(event) => onToggleSendEmailAfterRun?.(event.target.checked)} />
              Send the digest automatically after this manual run
            </div>
            <div className="text-muted">
              {mailStatus?.mail_ready
                ? "Digest delivery uses the same shortlist and recipients shown in Notifications."
                : "SMTP is not ready yet, so the crawl can finish but mail delivery will fail until sender credentials are configured."}
            </div>
            <div className="action-row">
              <a className="button-ghost" href={CENTRAL_PORTAL_URL} target="_blank" rel="noreferrer">
                Open CPPP Central Portal
              </a>
              <a className="button-ghost" href={EPUBLISH_DIRECTORY_URL} target="_blank" rel="noreferrer">
                Open Bank Directory
              </a>
            </div>
          </div>
        </SectionCard>

        <SectionCard title="Automation Status" subtitle="Live progress and saved crawl configuration.">
          <div className="mini-card automation-status-callout">
            <strong>{scrapeState?.running ? `Crawler is active: ${scrapeState?.step || "Working"}` : "No manual crawl is running right now."}</strong>
            <div className="text-muted">
              {scrapeState?.running
                ? "The live status below updates while the run is in progress."
                : "Use Quick Central Refresh for the normal day-to-day manual run."}
            </div>
          </div>
          <div className="key-value-grid">
            <div className="key-value-card">
              <span>Status</span>
              <strong>{scrapeState?.running ? "Running" : latestRun?.status || "Idle"}</strong>
            </div>
            <div className="key-value-card">
              <span>Current step</span>
              <strong>{scrapeState?.step || "Idle"}</strong>
            </div>
            <div className="key-value-card">
              <span>Current page</span>
              <strong>{scrapeState?.current_page || 1}</strong>
            </div>
            <div className="key-value-card">
              <span>Default run</span>
              <strong>Quick Central Refresh</strong>
            </div>
            <div className="key-value-card">
              <span>Manual bank scope</span>
              <strong>{bankScopeLabel}</strong>
            </div>
            <div className="key-value-card">
              <span>Batch size</span>
              <strong>{settings?.central_batch_size || 25} pages</strong>
            </div>
            <div className="key-value-card">
              <span>Portal coverage</span>
              <strong>
                {databaseOverview?.central_total_tenders || 0} rows / {databaseOverview?.central_total_pages || 0} pages
              </strong>
            </div>
            <div className="key-value-card">
              <span>Last finished</span>
              <strong>{formatDateTime(latestRun?.finished_at)}</strong>
            </div>
            <div className="key-value-card">
              <span>New 24h</span>
              <strong>First seen by this system in the last 24 hours, not necessarily published today.</strong>
            </div>
          </div>
          <div className="summary-block automation-status-notes">{latestRun?.notes || "No run notes recorded yet."}</div>
        </SectionCard>
      </div>

      <div className="grid-2">
        <SectionCard title="Live Portal Preview" subtitle="Latest Selenium screenshot from the visible browser run.">
          {previewUrl ? (
            <div className="preview-card">
              <img className="preview-image" src={previewUrl} alt="Central crawl preview" />
            </div>
          ) : (
            <div className="empty-state">Run a visible-browser action once to generate the portal preview.</div>
          )}
        </SectionCard>

        <SectionCard title="Bank Coverage" subtitle="Banks currently represented in the stored tender database.">
          {groupedBanks.length ? (
            <div className="bar-list">
              {groupedBanks.map((item) => (
                <div key={item.name} className="bar-row">
                  <div className="bar-head">
                    <span>{item.name}</span>
                    <strong>{item.count}</strong>
                  </div>
                  <div className="bar-track">
                    <div className="bar-fill" style={{ width: `${Math.min(100, item.count * 6)}%` }} />
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="empty-state">No bank-mapped rows have been stored yet.</div>
          )}
        </SectionCard>
      </div>
    </div>
  );
}
