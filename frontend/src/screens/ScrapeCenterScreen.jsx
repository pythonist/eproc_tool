import { InfoPanel, Pill, SectionCard, StatCard } from "../components";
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
  onRunCentralScrape,
  onRunCentralScrapeLive,
  onResetAndRunCentralScrape,
  onRunFullCentralScrape,
  onRunFullCentralScrapeLive,
  onRunBankEnrichment,
  previewUrl,
}) {
  const groupedBanks = databaseOverview?.bank_distribution || [];

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Automation</h2>
          <p>Run the crawl, monitor the live portal preview, and refresh the bank consulting queue.</p>
        </div>
        <div className="action-row">
          <Pill tone="accent">{bankScopeLabel}</Pill>
          <Pill tone={scrapeState?.running ? "warning" : "success"}>{scrapeState?.running ? "Automation running" : "Ready"}</Pill>
          <InfoPanel label="Info" title="Automation notes">
            <div className="rule-list">
              <div className="rule-item">
                <strong>Central crawl</strong>
                <div className="text-muted">Batch mode now starts from page 1, pulls the newest portal rows first, and stops after unchanged pages.</div>
              </div>
              <div className="rule-item">
                <strong>Bank enrichment</strong>
                <div className="text-muted">Opens bank detail pages, downloads documents, parses PDFs, and updates summaries for the review queue.</div>
              </div>
              <div className="rule-item">
                <strong>Live browser</strong>
                <div className="text-muted">Visible Selenium runs mirror the crawl in a local browser while the main ingestion still uses the faster request-based collector.</div>
              </div>
            </div>
          </InfoPanel>
        </div>
      </div>

      <div className="grid-4">
        <StatCard label="Portal Rows" value={databaseOverview?.central_total_tenders || 0} meta={`${databaseOverview?.central_total_pages || 0} pages reported`} />
        <StatCard label="Current Rows" value={databaseOverview?.stored_tenders || 0} meta="Live unique tenders in database" />
        <StatCard label="New 24h" value={databaseOverview?.new_last_24h || 0} meta="Rows carrying the New tag" />
        <StatCard label="Last Scan Rows" value={latestRun?.rows_scanned || 0} meta={`${latestRun?.pages_scanned || 0} pages scanned`} />
      </div>

      <div className="grid-2">
        <SectionCard title="Run Crawl" subtitle={`Choose the crawl type you want to run now. Manual bank enrichment uses the current top-bar bank scope: ${bankScopeLabel}.`}>
          <div className="action-grid">
            <button className="button" type="button" disabled={busy || scrapeState?.running} onClick={onRunCentralScrape}>
              Run Central Batch
            </button>
            <button className="button-secondary" type="button" disabled={busy || scrapeState?.running} onClick={onRunCentralScrapeLive}>
              Batch With Live Browser
            </button>
            <button className="button-secondary" type="button" disabled={busy || scrapeState?.running} onClick={onResetAndRunCentralScrape}>
              Reset Checkpoint + Batch
            </button>
            <button className="button" type="button" disabled={busy || scrapeState?.running} onClick={onRunFullCentralScrape}>
              Run Full Central Crawl
            </button>
            <button className="button-secondary" type="button" disabled={busy || scrapeState?.running} onClick={onRunFullCentralScrapeLive}>
              Full Crawl With Live Browser
            </button>
            <button className="button-secondary" type="button" disabled={busy || scrapeState?.running} onClick={onRunBankEnrichment}>
              Run Bank Enrichment
            </button>
          </div>
          <div className="action-row" style={{ marginTop: 14 }}>
            <a className="button-ghost" href={CENTRAL_PORTAL_URL} target="_blank" rel="noreferrer">
              Open CPPP Central Portal
            </a>
            <a className="button-ghost" href={EPUBLISH_DIRECTORY_URL} target="_blank" rel="noreferrer">
              Open Bank Directory
            </a>
          </div>
        </SectionCard>

        <SectionCard title="Automation Status" subtitle="Live progress and saved crawl configuration.">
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
              <span>Batch mode</span>
              <strong>Newest first from page 1</strong>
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
              <span>Notes</span>
              <strong>{latestRun?.notes || "No run notes recorded."}</strong>
            </div>
          </div>
        </SectionCard>
      </div>

      <div className="grid-2">
        <SectionCard title="Live Portal Preview" subtitle="Latest Selenium screenshot from the visible browser run.">
          {previewUrl ? (
            <div className="preview-card">
              <img className="preview-image" src={previewUrl} alt="Central crawl preview" />
            </div>
          ) : (
            <div className="empty-state">Run a live browser crawl once to generate the portal preview.</div>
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
