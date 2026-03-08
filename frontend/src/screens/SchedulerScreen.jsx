import { InfoPanel, Pill, SectionCard } from "../components";
import { formatDateTime, scheduleSummary } from "../utils";

export function SchedulerScreen({ scheduleForm, setScheduleForm, busy, onSave, onSendDigest, settings, mailStatus }) {
  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Schedule</h2>
          <p>Set when the scraper runs and whether a notification email is sent automatically after that run.</p>
        </div>
        <div className="action-row">
          <Pill tone={scheduleForm?.enabled ? "success" : ""}>{scheduleSummary(scheduleForm)}</Pill>
          <InfoPanel label="Info" title="Scheduler behavior">
            <div className="rule-list">
              <div className="rule-item">
                <strong>Hourly</strong>
                <div className="text-muted">Runs every hour using the minute from the selected time field.</div>
              </div>
              <div className="rule-item">
                <strong>Daily</strong>
                <div className="text-muted">Runs once each day at the selected time.</div>
              </div>
              <div className="rule-item">
                <strong>Fortnightly</strong>
                <div className="text-muted">Runs every 14 days at the selected time, based on the last successful or failed scheduled run.</div>
              </div>
              <div className="rule-item">
                <strong>Auto-send</strong>
                <div className="text-muted">When enabled, the digest is sent immediately after the scheduled scrape finishes.</div>
              </div>
            </div>
          </InfoPanel>
        </div>
      </div>

      <div className="split-grid">
        <SectionCard title="Automation Schedule" subtitle="This schedule is evaluated while the backend is running.">
          <div className="form-grid">
            <div className="field-inline">
              <input type="checkbox" checked={!!scheduleForm?.enabled} onChange={(event) => setScheduleForm((current) => ({ ...current, enabled: event.target.checked }))} />
              Enable automatic scrape
            </div>
            <div className="field">
              <label>Frequency</label>
              <select value={scheduleForm?.frequency || "daily"} onChange={(event) => setScheduleForm((current) => ({ ...current, frequency: event.target.value }))}>
                <option value="hourly">Hourly</option>
                <option value="daily">Daily</option>
                <option value="fortnightly">Fortnightly</option>
              </select>
            </div>
            <div className="field">
              <label>Run Time</label>
              <input type="time" value={scheduleForm?.run_time || "08:30"} onChange={(event) => setScheduleForm((current) => ({ ...current, run_time: event.target.value }))} />
            </div>
            <div className="field">
              <label>Scrape Mode</label>
              <select value={scheduleForm?.mode || "central-full"} onChange={(event) => setScheduleForm((current) => ({ ...current, mode: event.target.value }))}>
                <option value="central-batch">Central crawl batch</option>
                <option value="central-full">Full central crawl</option>
                <option value="bank-enrichment">Bank enrichment only</option>
              </select>
            </div>
            <div className="field-inline">
              <input type="checkbox" checked={!!scheduleForm?.auto_send} onChange={(event) => setScheduleForm((current) => ({ ...current, auto_send: event.target.checked }))} />
              Send notification email after the scheduled scrape
            </div>
            <div className="field-inline">
              <input type="checkbox" checked={!!scheduleForm?.attach_documents} onChange={(event) => setScheduleForm((current) => ({ ...current, attach_documents: event.target.checked }))} />
              Attach local PDFs when limits permit
            </div>
          </div>
          <div className="key-value-grid" style={{ marginTop: 12 }}>
            <div className="key-value-card">
              <span>Current plan</span>
              <strong>{scheduleSummary(scheduleForm)}</strong>
            </div>
            <div className="key-value-card">
              <span>Run type</span>
              <strong>{scheduleForm?.mode === "central-batch" ? "Central crawl batch" : scheduleForm?.mode === "bank-enrichment" ? "Bank enrichment only" : "Full central crawl"}</strong>
            </div>
            <div className="key-value-card">
              <span>Mail action</span>
              <strong>{scheduleForm?.auto_send ? "Automatic after scrape" : "Manual send only"}</strong>
            </div>
            <div className="key-value-card">
              <span>Last run</span>
              <strong>{formatDateTime(scheduleForm?.last_run_at)}</strong>
            </div>
          </div>
          <div className="action-row">
            <button className="button" type="button" disabled={busy} onClick={onSave}>
              Save Schedule
            </button>
            <button className="button-secondary" type="button" disabled={busy} onClick={onSendDigest}>
              Send Test Notification
            </button>
          </div>
        </SectionCard>

        <SectionCard title="Auto-Send Scope" subtitle="What the scheduler will use when automatic notification is enabled.">
          <div className="drawer-meta">
            <div className="meta-pair">
              <span>Provider</span>
              <div>{mailStatus?.smtp_provider || settings?.mail_provider || "gmail"}</div>
            </div>
            <div className="meta-pair">
              <span>Sender</span>
              <div>{mailStatus?.sender_email_effective || settings?.sender_email || "Not configured"}</div>
            </div>
            <div className="meta-pair">
              <span>Mail Ready</span>
              <div>{mailStatus?.mail_ready ? "Yes" : "No"}</div>
            </div>
            <div className="meta-pair">
              <span>Tracked Banks</span>
              <div>{(settings?.selected_bank_names || []).length ? settings.selected_bank_names.join(", ") : "All Indian banks"}</div>
            </div>
            {!mailStatus?.mail_ready ? (
              <div className="empty-state">
                Mail is not ready. Put the sender account in `backend/.env`, then restart the backend before using scheduled notifications.
              </div>
            ) : null}
          </div>
        </SectionCard>
      </div>
    </div>
  );
}
