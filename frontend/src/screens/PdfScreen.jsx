import { InfoPanel, Pill, SectionCard, StatCard } from "../components";
import { daysUntil, formatAmount, formatDateTime, formatLifecycleStage, getBankName, titleCase } from "../utils";

function priorityFactors(tender) {
  const factors = [];
  if ((tender?.relevance_score || 0) >= 85) {
    factors.push("Strong bank relevance");
  } else if ((tender?.relevance_score || 0) >= 70) {
    factors.push("Good bank relevance");
  }
  const daysLeft = daysUntil(tender?.closing_at);
  if (daysLeft !== null && daysLeft <= 3) {
    factors.push("Deadline within 3 days");
  } else if (daysLeft !== null && daysLeft <= 7) {
    factors.push("Deadline within 7 days");
  }
  if ((tender?.tags || []).length) {
    factors.push(`Strategic tags: ${(tender.tags || []).join(", ")}`);
  }
  if (tender?.tender_value) {
    factors.push(`Tender value ${formatAmount(tender.tender_value)}`);
  }
  if (tender?.emd_amount) {
    factors.push(`EMD present (${formatAmount(tender.emd_amount)})`);
  }
  return factors.length ? factors : ["Priority remained low because urgency or strategic signals were limited."];
}

export function PdfScreen({ selectedTender }) {
  if (!selectedTender) {
    return (
      <div className="page">
        <div className="page-header">
          <div>
            <h2>Documents</h2>
            <p>Review downloaded files, parsed text, and generated summaries for the selected tender.</p>
          </div>
        </div>
        <div className="empty-state">Select a tender from the Review Queue to inspect documents and summaries.</div>
      </div>
    );
  }

  const documents = selectedTender.documents || [];
  const parsedDocuments = documents.filter((item) => item.parse_status === "parsed");
  const primaryDocument = documents.find((item) => item.name === selectedTender.primary_document_name) || documents[0];
  const documentInsights = parsedDocuments.filter((item) => item.summary).slice(0, 6);
  const issuerPortalUrl = selectedTender.metadata?.issuer_portal_url || selectedTender.metadata?.tender_document_url || "Unavailable";
  const detailLink =
    selectedTender.source_portal === "CPPP Central Listing"
      ? issuerPortalUrl
      : selectedTender.detail_url || selectedTender.document_page_url || "Unavailable";

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Documents</h2>
          <p>Downloaded files, parsed output, and structured summaries for the selected tender.</p>
        </div>
        <div className="action-row">
          <Pill>{getBankName(selectedTender)}</Pill>
          <Pill tone={selectedTender.priority === "High" ? "danger" : selectedTender.priority === "Medium" ? "warning" : "success"}>
            {selectedTender.priority}
          </Pill>
          <InfoPanel label="Info" title="Document processing">
            <div className="rule-list">
              <div className="rule-item">
                <strong>Detail page</strong>
                <div className="text-muted">The scraper first opens the tender detail and printable detail page to capture fields and document links.</div>
              </div>
              <div className="rule-item">
                <strong>Download</strong>
                <div className="text-muted">Files are stored locally. PDFs are parsed when possible and page-link fallbacks are kept if direct download is blocked.</div>
              </div>
              <div className="rule-item">
                <strong>Summary</strong>
                <div className="text-muted">Business summary, scope, eligibility, and PDF summary are built from the parsed text plus structured fields.</div>
              </div>
            </div>
          </InfoPanel>
        </div>
      </div>

      <div className="grid-4">
        <StatCard label="Documents Found" value={documents.length} />
        <StatCard label="Documents Parsed" value={parsedDocuments.length} />
        <StatCard label="Relevance Score" value={selectedTender.relevance_score || 0} />
        <StatCard label="Primary File" value={selectedTender.primary_document_name || "Not set"} />
      </div>

      <div className="grid-2">
        <SectionCard title="Structured Output" subtitle="The summaries and key fields used in review and email.">
          <div className="key-value-grid">
            <div className="key-value-card">
              <span>Business Summary</span>
              <strong>{selectedTender.summary_business || "Pending"}</strong>
            </div>
            <div className="key-value-card">
              <span>PDF Summary</span>
              <strong>{selectedTender.pdf_summary || "Pending"}</strong>
            </div>
            <div className="key-value-card">
              <span>Eligibility</span>
              <strong>{selectedTender.eligibility_summary || "Pending"}</strong>
            </div>
            <div className="key-value-card">
              <span>Scope</span>
              <strong>{selectedTender.scope_summary || "Pending"}</strong>
            </div>
            <div className="key-value-card">
              <span>Critical Dates</span>
              <strong>Publish {formatDateTime(selectedTender.published_at)} | Close {formatDateTime(selectedTender.closing_at)} | Open {formatDateTime(selectedTender.opening_at)}</strong>
            </div>
            <div className="key-value-card">
              <span>Commercials</span>
              <strong>EMD {formatAmount(selectedTender.emd_amount)} | Fee {formatAmount(selectedTender.tender_fee)}</strong>
            </div>
          </div>
        </SectionCard>

        <SectionCard title="Review Signals" subtitle="What matters for decision-making right now.">
          <div className="key-value-grid">
            <div className="key-value-card">
              <span>Why relevant</span>
              <strong>{(selectedTender.relevance_reasons || []).join(", ") || "No matching rationale captured."}</strong>
            </div>
            <div className="key-value-card">
              <span>Priority cues</span>
              <strong>{priorityFactors(selectedTender).join(", ")}</strong>
            </div>
            <div className="key-value-card">
              <span>Risk flags</span>
              <strong>{(selectedTender.risk_flags || []).join(", ") || "No open risk flags."}</strong>
            </div>
            <div className="key-value-card">
              <span>Recommended action</span>
              <strong>{selectedTender.recommended_action || "Review and qualify for fit."}</strong>
            </div>
            <div className="key-value-card">
              <span>Workflow stage</span>
              <strong>{formatLifecycleStage(selectedTender.lifecycle_stage)} | {selectedTender.status}</strong>
            </div>
            <div className="key-value-card">
              <span>Last scraped</span>
              <strong>{formatDateTime(selectedTender.last_scraped_at)}</strong>
            </div>
          </div>
        </SectionCard>
      </div>

      <div className="grid-2">
        <SectionCard title="Document Register" subtitle="Resolved files and parse status.">
          <div className="doc-list">
            {documents.length ? (
              documents.map((document) => (
                <div className="mini-card" key={document.id || `${document.name}-${document.download_url}`}>
                  <strong>{document.name}</strong>
                  <div className="pill-row">
                    <Pill>{document.document_type || "Document"}</Pill>
                    <Pill tone={document.parse_status === "parsed" ? "success" : document.parse_status === "failed" ? "danger" : "warning"}>
                      {titleCase(document.parse_status || "pending")}
                    </Pill>
                  </div>
                  <div className="text-muted">{document.summary || "No summary extracted for this document."}</div>
                </div>
              ))
            ) : (
              <div className="empty-state">No stored documents for this tender.</div>
            )}
          </div>
        </SectionCard>

        <SectionCard title="Source Links" subtitle="Direct links to the captured tender page and primary file.">
          <div className="key-value-grid">
            <div className="key-value-card">
              <span>{selectedTender.source_portal === "CPPP Central Listing" ? "Issuer Portal" : "Detail URL"}</span>
              <strong>{detailLink}</strong>
            </div>
            <div className="key-value-card">
              <span>Primary Document</span>
              <strong>{primaryDocument?.name || "Unavailable"}</strong>
            </div>
            <div className="key-value-card">
              <span>Printable Detail</span>
              <strong>{selectedTender.metadata?.printable_detail_url || "Unavailable"}</strong>
            </div>
          </div>
        </SectionCard>
      </div>

      <SectionCard title="Document Insights" subtitle="Stored summaries generated from parsed files, without dumping raw extraction text.">
        {documentInsights.length ? (
          <div className="doc-list">
            {documentInsights.map((document) => (
              <div className="mini-card" key={document.id || document.name}>
                <strong>{document.name}</strong>
                <div className="pill-row">
                  <Pill>{document.document_type || "Document"}</Pill>
                  <Pill tone="success">Parsed summary</Pill>
                </div>
                <div>{document.summary}</div>
              </div>
            ))}
          </div>
        ) : (
          <div className="summary-block">{selectedTender.pdf_summary || "No parsed document summary is stored for this tender yet."}</div>
        )}
      </SectionCard>
    </div>
  );
}
