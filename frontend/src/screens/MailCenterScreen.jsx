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
  onClearDigestShortlist,
  shortlistMode,
  mailStatus,
  exportWorkbookUrl,
  dispatchPreview,
  loading,
}) {
  const previewItems = dispatchPreview?.items || tenders;
  const reviewCounts = dispatchPreview?.review_queue?.counts || {};
  const dispatchCounts = dispatchPreview?.counts || {};
  const activeRecipients = recipients.filter((item) => item.active);
  const attachablePdfs = countAttachablePdfs(previewItems);
  const bankCount = uniqueBankCount(previewItems);
  const activeShortlistMode = shortlistMode;
  const shortlistedCount = dispatchCounts.shortlisted ?? previewItems.length;
  const reviewNewCount = reviewCounts.new_24h || 0;

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <div className="section-kicker">Notifications</div>
          <h2>Notification Dispatch</h2>
          <p>Preview the actual digest scope before sending or exporting the workbook.</p>
        </div>
        <div className="pill-row">
          <Pill tone="accent">{bankScopeLabel}</Pill>
          <Pill tone={mailStatus?.mail_ready ? "success" : "warning"}>{mailStatus?.mail_ready ? "Sender ready" : "Sender pending"}</Pill>
          <Pill tone={activeShortlistMode ? "accent" : ""}>{activeShortlistMode ? "Shortlist mode" : "Auto dispatch mode"}</Pill>
          {loading ? <Pill tone="warning">Preview refreshing</Pill> : null}
        </div>
      </div>

      <div className="grid-4">
        <StatCard label="Dispatchable" value={dispatchCounts.dispatchable ?? previewItems.length} meta={`${dispatchCounts.shortlisted ?? previewItems.length} shortlisted before unchanged suppression`} />
        <StatCard label="Review New 24h" value={reviewCounts.new_24h || 0} meta="Review-queue count, not the final send count" />
        <StatCard label="Review Updated" value={reviewCounts.updated_since_last_success || 0} meta="Changed since the last successful digest run" />
        <StatCard label="Recipients" value={activeRecipients.length} />
      </div>

      {activeShortlistMode ? (
        <div className="mail-shortlist-banner">
          <div>
            <strong>Explicit digest shortlist is active.</strong>{" "}
            The `New 24h` count is the review-queue count ({reviewNewCount}). Only {shortlistedCount} shortlisted tender{shortlistedCount === 1 ? "" : "s"} can be sent right now.
          </div>
          <Button variant="outlined" onClick={onClearDigestShortlist} disabled={busy}>
            Clear shortlist
          </Button>
        </div>
      ) : null}

      <div className="mail-layout-grid">
        <SectionCard title="Notification Register" subtitle="Actual send preview used for the email body and workbook.">
          <div className="table-shell">
            <table className="table table-mail-register">
              <thead>
                <tr>
                  <th>Tender</th>
                  <th>Bank</th>
                  <th>Fit</th>
                  <th>Timeline</th>
                  <th>Included Because</th>
                  <th>Delivery</th>
                </tr>
              </thead>
              <tbody>
                {previewItems.length ? (
                  previewItems.map((tender) => {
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
                        <td>
                          <div className="mail-register-fit">
                            <strong>{getProjectType(tender)}</strong>
                            <div className="cell-subtle">{getTenderAsk(tender)}</div>
                          </div>
                        </td>
                        <td>
                          <div className="mail-register-timing">
                            <div>
                              <div className="cell-subtle">Start / Publish</div>
                              <strong>{formatDateTime(tender.bid_start_at || tender.document_start_at || tender.published_at)}</strong>
                            </div>
                            <div>
                              <div className="cell-subtle">Deadline</div>
                              <div className="cell-title">
                                <strong className={`deadline-value ${urgency.tone || ""}`}>{formatDateTime(tender.closing_at)}</strong>
                                <div className="pill-row">
                                  <Pill tone={urgency.tone}>{urgency.label}</Pill>
                                </div>
                              </div>
                            </div>
                            <div>
                              <div className="cell-subtle">Last scraped</div>
                              <strong>{formatDateTime(tender.last_scraped_at)}</strong>
                            </div>
                          </div>
                        </td>
                        <td>
                          <div className="mail-register-inclusion">
                            <div className="pill-row">
                              <Pill tone={tender.priority === "High" ? "danger" : tender.priority === "Medium" ? "warning" : "success"}>{tender.priority}</Pill>
                            </div>
                            <div>{(tender.review_reasons || []).join(", ") || "Dispatch scope"}</div>
                          </div>
                        </td>
                        <td>
                          <div className="mail-register-delivery">
                            <div>
                              <div className="cell-subtle">PDF</div>
                              <strong>{countAttachablePdfs([tender]) ? "Attached if within limits" : "Link + summary"}</strong>
                            </div>
                            <div className="cell-subtle">{tender.documents?.length ? `${tender.documents.length} linked document(s)` : "No stored documents"}</div>
                          </div>
                        </td>
                      </tr>
                    );
                  })
                ) : (
                  <tr>
                    <td colSpan={6}>
                      <div className="empty-state">{loading ? "Refreshing the actual dispatch preview..." : "No tenders are currently in the notification scope."}</div>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </SectionCard>

        <div className="compact-stack">
          <SectionCard title="Dispatch" subtitle="Send the digest or export the workbook.">
            <div className="action-grid">
              <Button component="a" href={exportWorkbookUrl} variant="outlined" size="large">
                Export Excel
              </Button>
              <Button variant="contained" disabled={busy} onClick={onSendDigest} size="large">
                {busy ? "Sending..." : "Send Notification"}
              </Button>
            </div>
            <div className="text-muted" style={{ marginTop: 16 }}>
              The notification includes the attached register plus stored summaries, deadlines, and Tender Detail Extract sections already mirrored from the portal.
            </div>
          </SectionCard>

          <SectionCard title="Dispatch Logic" subtitle="Current automatic selection rules.">
            <div className="key-value-grid">
              <div className="key-value-card">
                <span>New 24h</span>
                <strong>First seen by this system in the last 24 hours, not necessarily published today.</strong>
              </div>
              <div className="key-value-card">
                <span>Auto-send rule</span>
                <strong>{activeShortlistMode ? "Manual shortlist controls the digest." : "Interested, Submitted, New 24h, Updated, Due next 7d, and High priority items are picked automatically."}</strong>
              </div>
              <div className="key-value-card">
                <span>Tender detail extract</span>
                <strong>Included in the email body for each tender when structured detail is available.</strong>
              </div>
              <div className="key-value-card">
                <span>PDF summary</span>
                <strong>Stored in the database and reused in the email instead of being regenerated during send.</strong>
              </div>
            </div>
          </SectionCard>

          <SectionCard title="Notification Scope" subtitle="Current send context.">
            <div className="key-value-grid">
              <div className="key-value-card">
                <span>Bank scope</span>
                <strong>{bankScopeLabel}</strong>
              </div>
              <div className="key-value-card">
                <span>Selection mode</span>
                <strong>{activeShortlistMode ? "Explicit shortlist" : "Automatic dispatch selection"}</strong>
              </div>
              <div className="key-value-card">
                <span>Banks covered</span>
                <strong>{bankCount}</strong>
              </div>
              <div className="key-value-card">
                <span>Attachment plan</span>
                <strong>{includeAttachments ? `Excel + up to ${attachablePdfs} stored PDFs` : "Excel register only"}</strong>
              </div>
              <div className="key-value-card">
                <span>Due next 7d</span>
                <strong>{reviewCounts.due_next_7d || 0}</strong>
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
        {previewItems.length ? (
          <div className="mail-preview-list">
            {previewItems.slice(0, 8).map((tender) => {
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
                      {(tender.review_reasons || []).slice(0, 1).map((reason) => (
                        <Pill key={`${tender.id}-${reason}`} tone="accent">
                          {reason}
                        </Pill>
                      ))}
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
          <div className="empty-state">{loading ? "Refreshing the actual dispatch preview..." : "No tenders are available for the current dispatch scope yet. Run a scrape first."}</div>
        )}
      </SectionCard>
    </div>
  );
}
