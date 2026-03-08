import { InfoPanel, SectionCard, StatCard, TenderTable } from "../components";
import { ALL_BANKS_VALUE } from "../constants";

export function TenderDatabaseScreen({
  tenders,
  filters,
  setFilters,
  activeBankName,
  bankOptions,
  onBankChange,
  page,
  setPage,
  total,
  totalPages,
  loading,
  selectedTenderId,
  onSelectTender,
  statuses,
  databaseOverview,
  search,
  setSearch,
}) {
  const opportunityTypes = (databaseOverview?.opportunity_types || []).map((item) => item.name);
  const pageStart = total ? (page - 1) * (filters.pageSize || 75) + 1 : 0;
  const pageEnd = total ? Math.min(total, page * (filters.pageSize || 75)) : 0;

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Tender Database</h2>
          <p>Paginated raw crawl storage with backend-side filtering for fast review.</p>
        </div>
        <div className="action-row">
          <InfoPanel label="Info" title="Database scope">
            <div className="rule-list">
              <div className="rule-item">
                <strong>Central storage</strong>
                <div className="text-muted">This table includes raw central crawl rows plus enriched bank detail rows.</div>
              </div>
              <div className="rule-item">
                <strong>Use</strong>
                <div className="text-muted">Use this page to audit coverage, filter by bank or consulting match, and verify what has already been scraped.</div>
              </div>
            </div>
          </InfoPanel>
        </div>
      </div>

      <div className="grid-4">
        <StatCard label="Current Rows" value={databaseOverview?.stored_tenders || total} />
        <StatCard label="New 24h" value={databaseOverview?.new_last_24h || 0} />
        <StatCard label="Bank Matched" value={databaseOverview?.bank_matched || 0} />
        <StatCard label="Consulting Matched" value={databaseOverview?.consulting_matched || 0} />
      </div>

      <SectionCard
        title="Database Register"
        subtitle={`Portal reports ${databaseOverview?.central_total_tenders || 0} rows across ${databaseOverview?.central_total_pages || 0} pages. Showing ${pageStart}-${pageEnd} of ${total}. Click a row to open the tender modal.`}
        actions={
          <div className="action-row">
            <button className="button-secondary" type="button" onClick={() => setFilters((current) => ({ ...current, scope: "Bank Matched" }))}>
              Bank matched
            </button>
            <button className="button-secondary" type="button" onClick={() => setFilters((current) => ({ ...current, status: "New" }))}>
              New only
            </button>
            <button className="button-secondary" type="button" onClick={() => setFilters((current) => ({ ...current, documentState: "Has Documents" }))}>
              Has docs
            </button>
            <button
              className="button-ghost"
              type="button"
              onClick={() =>
                setFilters({
                  source: "All",
                  scope: "All",
                  priority: "All",
                  status: "All",
                  documentState: "All",
                  opportunityType: "All",
                  keyword: "",
                  pageSize: 75,
                })
              }
            >
              Reset
            </button>
            <button className="button-ghost" type="button" onClick={() => onBankChange(ALL_BANKS_VALUE)}>
              All banks
            </button>
          </div>
        }
      >
        <div className="database-search-row">
          <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search bank / organisation, title, ref, summary" />
          <div className="text-muted">Use search plus scope filters together to get to the exact tender faster.</div>
        </div>
        <div className="database-filter-grid">
          <select value={activeBankName} onChange={(event) => onBankChange(event.target.value)}>
            {bankOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
          <select value={filters.source} onChange={(event) => setFilters((current) => ({ ...current, source: event.target.value }))}>
            {["All", "CPPP Central Listing", "ePublishing", "CPPP"].map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
          <select value={filters.scope} onChange={(event) => setFilters((current) => ({ ...current, scope: event.target.value }))}>
            {["All", "Bank Matched", "Consulting Matched", "Digest Selected"].map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
          <select value={filters.priority} onChange={(event) => setFilters((current) => ({ ...current, priority: event.target.value }))}>
            {["All", "High", "Medium", "Low"].map((value) => (
              <option key={value} value={value}>
                {value} Priority
              </option>
            ))}
          </select>
          <select value={filters.status} onChange={(event) => setFilters((current) => ({ ...current, status: event.target.value }))}>
            {["All", ...statuses].map((value) => (
              <option key={value} value={value}>
                {value} Status
              </option>
            ))}
          </select>
          <select value={filters.documentState} onChange={(event) => setFilters((current) => ({ ...current, documentState: event.target.value }))}>
            {["All", "Has Documents", "Parsed PDFs", "Downloaded Only", "No Documents"].map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
          <select value={filters.opportunityType} onChange={(event) => setFilters((current) => ({ ...current, opportunityType: event.target.value }))}>
            {["All", ...opportunityTypes].map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
          <input
            value={filters.keyword}
            onChange={(event) => setFilters((current) => ({ ...current, keyword: event.target.value }))}
            placeholder="Keyword tag, cyber, audit, consultant"
          />
          <select value={filters.pageSize} onChange={(event) => setFilters((current) => ({ ...current, pageSize: Number(event.target.value) }))}>
            {[50, 75, 100, 150].map((value) => (
              <option key={value} value={value}>
                {value} rows / page
              </option>
            ))}
          </select>
        </div>

        <TenderTable tenders={tenders} selectedTenderId={selectedTenderId} onSelect={onSelectTender} showKeywords showLastScraped compact />

        <div className="pagination-bar">
          <div className="text-muted">{loading ? "Loading database page..." : `Page ${page} of ${totalPages}`}</div>
          <div className="action-row">
            <button className="button-secondary" type="button" disabled={loading || page <= 1} onClick={() => setPage(Math.max(1, page - 1))}>
              Previous
            </button>
            <button className="button-secondary" type="button" disabled={loading || page >= totalPages} onClick={() => setPage(Math.min(totalPages, page + 1))}>
              Next
            </button>
          </div>
        </div>
      </SectionCard>
    </div>
  );
}
