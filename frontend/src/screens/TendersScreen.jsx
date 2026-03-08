import { InfoPanel, SectionCard, StatCard, TenderTable } from "../components";
import { daysUntil } from "../utils";

function toCsvValue(value) {
  const text = String(value ?? "");
  return `"${text.replaceAll('"', '""')}"`;
}

function exportTendersCsv(tenders) {
  const headers = [
    "Title",
    "Bank",
    "Organisation",
    "Reference",
    "Priority",
    "Relevance Score",
    "Published At",
    "Closing At",
    "Document Count",
    "Parsed Document Count",
    "Status",
    "Summary",
  ];
  const rows = tenders.map((tender) => [
    tender.title,
    tender.metadata?.bank_name || tender.organization,
    tender.organization,
    tender.tender_ref_no || tender.tender_external_id || "",
    tender.priority,
    tender.relevance_score,
    tender.published_at || "",
    tender.closing_at || "",
    tender.document_count || 0,
    tender.parsed_document_count || 0,
    tender.status,
    tender.pdf_summary || tender.summary_business || tender.summary_short || "",
  ]);
  const csv = [headers, ...rows].map((row) => row.map(toCsvValue).join(",")).join("\r\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "bank-tenders.csv";
  link.click();
  URL.revokeObjectURL(url);
}

export function TendersScreen({
  tenders,
  filters,
  setFilters,
  activeBankName,
  bankOptions,
  onBankChange,
  watchlistOptions,
  selectedTenderId,
  onSelectTender,
  bankScopeLabel,
}) {
  const highPriority = tenders.filter((item) => item.priority === "High").length;
  const dueSoon = tenders.filter((item) => {
    const days = daysUntil(item.closing_at);
    return days !== null && days >= 0 && days <= 3;
  }).length;
  const shortlistCount = tenders.filter((item) => item.digest_selected).length;

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Review Queue</h2>
          <p>Filter the current consulting queue, export it, and review each tender in full below.</p>
        </div>
        <div className="action-row">
          <button className="button-secondary" type="button" onClick={() => exportTendersCsv(tenders)}>
            Export CSV
          </button>
          <InfoPanel label="Info" title="Queue scope">
            <div className="rule-list">
              <div className="rule-item">
                <strong>Source</strong>
                <div className="text-muted">This queue shows bank-matched consulting tenders, not the full raw crawl database.</div>
              </div>
              <div className="rule-item">
                <strong>Digest selection</strong>
                <div className="text-muted">Use `Add To Digest` in the detail panel to manually shortlist tenders for the next notification email.</div>
              </div>
            </div>
          </InfoPanel>
        </div>
      </div>

      <div className="grid-4">
        <StatCard label="In Queue" value={tenders.length} />
        <StatCard label="High Priority" value={highPriority} />
        <StatCard label="Due In 3 Days" value={dueSoon} />
        <StatCard label="Digest Shortlist" value={shortlistCount} />
      </div>

      <SectionCard title="Tender Register" subtitle={`${tenders.length} records in view for ${bankScopeLabel}. Click a row to open the tender modal.`}>
        <div className="filter-row" style={{ marginBottom: 12 }}>
          <select value={activeBankName} onChange={(event) => onBankChange(event.target.value)}>
            {bankOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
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
            {["All", "New", "Reviewed", "Interested", "Not Relevant", "Submitted", "Archived"].map((value) => (
              <option key={value} value={value}>
                {value} Status
              </option>
            ))}
          </select>
          <select value={filters.watchlist} onChange={(event) => setFilters((current) => ({ ...current, watchlist: event.target.value }))}>
            <option value="All">All Saved Filters</option>
            {watchlistOptions.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
          <select value={filters.documentState} onChange={(event) => setFilters((current) => ({ ...current, documentState: event.target.value }))}>
            {["All", "Parsed PDFs", "Downloaded Only", "Needs PDF Review"].map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
          <label className="field-inline">
            <input type="checkbox" checked={filters.updatedOnly} onChange={(event) => setFilters((current) => ({ ...current, updatedOnly: event.target.checked }))} />
            Updated only
          </label>
        </div>
        <TenderTable tenders={tenders} selectedTenderId={selectedTenderId} onSelect={onSelectTender} showLastScraped />
      </SectionCard>
    </div>
  );
}
