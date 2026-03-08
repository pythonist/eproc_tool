import { Button } from "@mui/material";

import { BankBadge, Pill, SectionCard, StatCard } from "../components";
import { formatDateTime, getBankName, getProjectType, getTenderAsk, urgencyPill } from "../utils";

function previewSummary(tender) {
  return tender.pdf_summary || tender.summary_business || tender.summary_short || "Summary pending.";
}

function countAttachablePdfs(tenders) {
  const seen = new Set();
  let count = 0;
  for (const tender of tenders) {
    for (const document of tender.documents || []) {
      const path = document.local_path || "";
      if (!path || !path.toLowerCase().endsWith(".pdf")) {
        continue;
      }
      if (document.parse_status === "failed" || document.parse_status === "unavailable") {
        continue;
      }
      if (seen.has(path)) {
        continue;
      }
      seen.add(path);
      count += 1;
    }
  }
  return count;
}

function uniqueBankCount(tenders) {
  return new Set(tenders.map((item) => getBankName(item))).size;
}

export function MailCenterScreen({
  tenders,
  recipients,
  includeAttachments,
  bankScopeLabel,
  busy,
  onSendDigest,
  shortlistMode,
  mailStatus,
  exportWorkbookUrl,
}) {
  const activeRecipients = recipients.filter((item) => item.active);
  const highPriority = tenders.filter((item) => item.priority === "High").length;
  const attachablePdfs = countAttachablePdfs(tenders);
  const bankCount = uniqueBankCount(tenders);

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Tender Notifications</h2>
          <p>Dispatch the shortlist with the Excel register, stored PDFs, and structured tender detail blocks extracted from the portal.</p>
        </div>
        <div className="pill-row">
          <Pill tone="accent">{bankScopeLabel}</Pill>
          <Pill tone={mailStatus?.mail_ready ? "success" : "warning"}>{mailStatus?.mail_ready ? "Sender ready" : "Sender pending"}</Pill>
          <Pill tone={shortlistMode ? "accent" : ""}>{shortlistMode ? "Shortlist mode" : "Visible scope"}</Pill>
        </div>
      </div>

      <div className="grid-4">
        <StatCard label="In Digest" value={tenders.length} />
        <StatCard label="High Priority" value={highPriority} />
        <StatCard label="Recipients" value={activeRecipients.length} />
        <StatCard label="Attachments" value={attachablePdfs + (tenders.length ? 1 : 0)} meta={includeAttachments ? "Excel + PDFs" : "Excel only"} />
      </div>

      <div className="mail-layout-grid">
        <SectionCard title="Notification Register" subtitle="This table ships in the email and as the attached Excel workbook.">
          <div className="table-shell">
            <table className="table">
              <thead>
                <tr>
                  <th>Tender</th>
                  <th>Bank</th>
                  <th>Project Type</th>
                  <th>Tender Ask</th>
                  <th>Start / Publish</th>
                  <th>Deadline</th>
                  <th>Last Scraped</th>
                  <th>Priority</th>
                  <th>PDF</th>
                </tr>
              </thead>
              <tbody>
                {tenders.length ? (
                  tenders.map((tender) => {
                    const urgency = urgencyPill(tender.closing_at);
                    const bankName = getBankName(tender);
                    return (
                      <tr key={tender.id}>
                        <td>
                          <div className="cell-title">
                            <strong>{tender.title}</strong>
                            <span className="cell-subtle">{tender.tender_ref_no || tender.tender_external_id || "Reference unavailable"}</span>
                          </div>
                        </td>
                        <td>
                          <div className="snapshot-bank">
                            <BankBadge bankName={bankName} size={34} />
                            <div>
                              <strong>{bankName}</strong>
                              <div className="cell-subtle">{tender.organization}</div>
                            </div>
                          </div>
                        </td>
                        <td>{getProjectType(tender)}</td>
                        <td>{getTenderAsk(tender)}</td>
                        <td>{formatDateTime(tender.bid_start_at || tender.document_start_at || tender.published_at)}</td>
                        <td>
                          <div className="cell-title">
                            <strong className={`deadline-value ${urgency.tone || ""}`}>{formatDateTime(tender.closing_at)}</strong>
                            <div className="pill-row">
                              <Pill tone={urgency.tone}>{urgency.label}</Pill>
                            </div>
                          </div>
                        </td>
                        <td>{formatDateTime(tender.last_scraped_at)}</td>
                        <td>
                          <Pill tone={tender.priority === "High" ? "danger" : tender.priority === "Medium" ? "warning" : "success"}>{tender.priority}</Pill>
                        </td>
                        <td>{countAttachablePdfs([tender]) ? "Attached if within limits" : "Link + summary"}</td>
                      </tr>
                    );
                  })
                ) : (
                  <tr>
                    <td colSpan={9}>
                      <div className="empty-state">No tenders are currently in the notification scope.</div>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </SectionCard>

        <div className="compact-stack">
          <SectionCard title="Dispatch" subtitle="Send the digest or export the workbook immediately.">
            <div className="action-grid">
              <Button component="a" href={exportWorkbookUrl} variant="outlined" size="large">
                Export Excel
              </Button>
              <Button variant="contained" disabled={busy} onClick={onSendDigest} size="large">
                {busy ? "Sending..." : "Send Notification"}
              </Button>
            </div>
            <div className="text-muted" style={{ marginTop: 16 }}>
              The notification includes the attached register plus stored summaries, deadlines, and tender detail sections already mirrored from the portal.
            </div>
          </SectionCard>

          <SectionCard title="Notification Scope" subtitle="Useful send context instead of mail config noise.">
            <div className="key-value-grid">
              <div className="key-value-card">
                <span>Bank scope</span>
                <strong>{bankScopeLabel}</strong>
              </div>
              <div className="key-value-card">
                <span>Selection mode</span>
                <strong>{shortlistMode ? "Explicit shortlist" : "Current visible scope"}</strong>
              </div>
              <div className="key-value-card">
                <span>Banks covered</span>
                <strong>{bankCount}</strong>
              </div>
              <div className="key-value-card">
                <span>Attachment plan</span>
                <strong>{includeAttachments ? "Excel + stored PDFs" : "Excel register only"}</strong>
              </div>
            </div>
          </SectionCard>

          <SectionCard title="Recipients" subtitle="Active recipients for the next send.">
            {activeRecipients.length ? (
              <div className="recipient-list">
                {activeRecipients.map((recipient) => (
                  <div className="mini-card" key={recipient.id}>
                    <strong>{recipient.name}</strong>
                    <div className="text-muted">{recipient.email}</div>
                    <div className="pill-row">
                      <Pill>{recipient.group_name}</Pill>
                      <Pill tone="success">{recipient.provider}</Pill>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="empty-state">No active recipients are configured yet.</div>
            )}
          </SectionCard>
        </div>
      </div>

      <SectionCard title="Digest Preview" subtitle="Preview the summary blocks that sit below the register in the email.">
        {tenders.length ? (
          <div className="mail-preview-list">
            {tenders.slice(0, 8).map((tender) => {
              const urgency = urgencyPill(tender.closing_at);
              const bankName = getBankName(tender);
              return (
                <div className="mini-card" key={tender.id}>
                  <div className="section-heading">
                    <div>
                      <div className="snapshot-bank">
                        <BankBadge bankName={bankName} size={34} />
                        <div>
                          <strong>{bankName}</strong>
                          <p>
                            {getProjectType(tender)} | {getTenderAsk(tender)}
                          </p>
                        </div>
                      </div>
                      <div style={{ marginTop: 10, fontWeight: 700 }}>{tender.title}</div>
                    </div>
                    <div className="pill-row">
                      <Pill tone={tender.priority === "High" ? "danger" : tender.priority === "Medium" ? "warning" : "success"}>{tender.priority}</Pill>
                      <Pill tone={urgency.tone}>{urgency.label}</Pill>
                    </div>
                  </div>
                  <div className="summary-grid">
                    <div className="summary-block">
                      <strong>Dates</strong>
                      <div className="text-muted">Start / Publish: {formatDateTime(tender.bid_start_at || tender.document_start_at || tender.published_at)}</div>
                      <div className={`deadline-value ${urgency.tone || ""}`}>Deadline: {formatDateTime(tender.closing_at)}</div>
                    </div>
                    <div className="summary-block">
                      <strong>Summary</strong>
                      <div>{previewSummary(tender)}</div>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="empty-state">No tenders are available for the current scope yet. Run a scrape first.</div>
        )}
      </SectionCard>
    </div>
  );
}
