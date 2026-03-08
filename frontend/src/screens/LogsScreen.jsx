import { Pill, SectionCard } from "../components";
import { formatDateTime, titleCase } from "../utils";

export function LogsScreen({ recentRuns, emailLogs, logs }) {
  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Audit Logs</h2>
          <p>Track scrape execution, digest delivery, and backend events.</p>
        </div>
      </div>

      <div className="grid-2">
        <SectionCard title="Recent Scrape Runs" subtitle="Execution history for manual and scheduled jobs.">
          {(recentRuns || []).length ? (
            <div className="log-list">
              {recentRuns.map((run) => (
                <div className="mini-card" key={run.id}>
                  <div className="pill-row">
                    <Pill>{titleCase(run.trigger_type)}</Pill>
                    <Pill tone={run.status === "success" ? "success" : run.status === "failed" ? "danger" : "warning"}>
                      {titleCase(run.status)}
                    </Pill>
                  </div>
                  <strong>{run.total_bank_related} bank tenders stored</strong>
                  <div className="text-muted">
                    Started: {formatDateTime(run.started_at)}
                    <br />
                    Finished: {formatDateTime(run.finished_at)}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="empty-state">No scrape runs recorded yet.</div>
          )}
        </SectionCard>

        <SectionCard title="Email History" subtitle="Latest digest delivery activity.">
          {(emailLogs || []).length ? (
            <div className="log-list">
              {emailLogs.map((item) => (
                <div className="mini-card" key={item.id}>
                  <div className="pill-row">
                    <Pill tone={item.status === "sent" ? "success" : "danger"}>{titleCase(item.status)}</Pill>
                    <Pill>{item.attachment_count} attachments</Pill>
                  </div>
                  <strong>{item.subject}</strong>
                  <div className="text-muted">
                    {(item.recipients || []).join(", ") || "No recipients"}
                    <br />
                    {formatDateTime(item.sent_at)}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="empty-state">No email logs recorded yet.</div>
          )}
        </SectionCard>
      </div>

      <SectionCard title="Backend Audit Trail" subtitle="Most recent operational messages from the API.">
        {(logs || []).length ? (
          <div className="log-list">
            {logs.map((item) => (
              <div className="mini-card" key={item.id}>
                <div className="pill-row">
                  <Pill tone={item.level === "ERROR" ? "danger" : item.level === "WARNING" ? "warning" : ""}>{item.level}</Pill>
                  <Pill>{item.source}</Pill>
                </div>
                <strong>{item.message}</strong>
                <div className="text-muted">{formatDateTime(item.created_at)}</div>
              </div>
            ))}
          </div>
        ) : (
          <div className="empty-state">No audit events are available.</div>
        )}
      </SectionCard>
    </div>
  );
}
