import { BankBadge, Pill, SectionCard, StatCard, TenderTable } from "../components";
import { daysUntil, formatDateTime, getBankName, getTenderAsk, isTenderNew, scheduleSummary } from "../utils";

function arrivalSortValue(tender) {
  return new Date(tender.first_seen_at || tender.last_scraped_at || tender.published_at || 0).getTime();
}

function issueCards(tenders) {
  const overdue = tenders.filter((item) => {
    const days = daysUntil(item.closing_at);
    return days !== null && days < 0;
  });
  const dueToday = tenders.filter((item) => daysUntil(item.closing_at) === 0);
  const newToday = tenders.filter((item) => isTenderNew(item));
  const withNoDocuments = tenders.filter((item) => !item.document_count);
  return {
    overdue: overdue.length,
    dueToday: dueToday.length,
    newToday: newToday.length,
    withNoDocuments: withNoDocuments.length,
  };
}

function currentIssues(tenders) {
  return tenders
    .map((tender) => {
      const days = daysUntil(tender.closing_at);
      const reasons = [];
      if (days !== null && days < 0) {
        reasons.push("Overdue");
      } else if (days === 0) {
        reasons.push("Due today");
      } else if (days !== null && days <= 2) {
        reasons.push("Due soon");
      }
      if (!tender.document_count) {
        reasons.push("No docs");
      }
      if (tender.priority === "High") {
        reasons.push("High priority");
      }
      return { tender, reasons };
    })
    .filter((item) => item.reasons.length)
    .slice(0, 6);
}

export function DashboardScreen({ bootstrap, tenders, selectedTenderId, onSelectTender, bankScopeLabel }) {
  const topIssuers = (bootstrap?.overview?.top_organizations || []).slice(0, 5);
  const latestArrivals = [...tenders].sort((left, right) => arrivalSortValue(right) - arrivalSortValue(left)).slice(0, 6);
  const issues = currentIssues(tenders);
  const cards = issueCards(tenders);

  return (
    <div className="page">
      <section className="dashboard-hero dashboard-hero-compact">
        <div>
          <span className="dashboard-kicker">Today</span>
          <h2>{bankScopeLabel} tender operations</h2>
          <p>Review live bank tenders, deadlines, and next actions from one queue.</p>
        </div>
        <div className="dashboard-hero-meta">
          <Pill tone="accent">{bankScopeLabel}</Pill>
          <Pill tone={bootstrap?.schedule?.enabled ? "success" : "warning"}>{scheduleSummary(bootstrap?.schedule)}</Pill>
          <Pill tone={bootstrap?.mail_status?.mail_ready ? "success" : "warning"}>
            {bootstrap?.mail_status?.mail_ready ? "Mail ready" : "Mail setup pending"}
          </Pill>
        </div>
      </section>

      <div className="grid-4">
        <StatCard label="Overdue" value={cards.overdue} />
        <StatCard label="Due Today" value={cards.dueToday} />
        <StatCard label="New 24h" value={cards.newToday} />
        <StatCard label="No Documents" value={cards.withNoDocuments} />
      </div>

      <div className="grid-2">
        <SectionCard title="Current Issues" subtitle="Deadlines, missing documents, and priority items needing attention.">
          {issues.length ? (
            <div className="log-list">
              {issues.map(({ tender, reasons }) => (
                <button
                  key={tender.id}
                  type="button"
                  className={`mini-card mini-card-button ${selectedTenderId === tender.id ? "is-active" : ""}`}
                  onClick={() => onSelectTender(tender.id)}
                >
                  <div className="snapshot-head">
                    <div className="snapshot-bank">
                      <BankBadge bankName={getBankName(tender)} size={36} />
                      <div>
                        <strong>{getBankName(tender)}</strong>
                        <div className="text-muted">{getTenderAsk(tender)}</div>
                      </div>
                    </div>
                    <Pill tone={tender.priority === "High" ? "danger" : tender.priority === "Medium" ? "warning" : "success"}>{tender.priority}</Pill>
                  </div>
                  <strong>{tender.title}</strong>
                  <div className="pill-row" style={{ marginTop: 10 }}>
                    {reasons.map((reason) => (
                      <Pill key={`${tender.id}-${reason}`} tone={reason === "Overdue" || reason === "Due today" ? "danger" : reason === "High priority" ? "warning" : ""}>
                        {reason}
                      </Pill>
                    ))}
                  </div>
                </button>
              ))}
            </div>
          ) : (
            <div className="empty-state">No urgent issues are visible in the current scope.</div>
          )}
        </SectionCard>

        <SectionCard title="Latest Arrivals" subtitle="Most recently seen tenders in the current consulting queue.">
          {latestArrivals.length ? (
            <div className="log-list">
              {latestArrivals.map((tender) => (
                <button
                  key={tender.id}
                  type="button"
                  className={`mini-card mini-card-button ${selectedTenderId === tender.id ? "is-active" : ""}`}
                  onClick={() => onSelectTender(tender.id)}
                >
                  <div className="snapshot-head">
                    <div className="snapshot-bank">
                      <BankBadge bankName={getBankName(tender)} size={36} />
                      <div>
                        <strong>{getBankName(tender)}</strong>
                        <div className="text-muted">{formatDateTime(tender.published_at)}</div>
                      </div>
                    </div>
                    {isTenderNew(tender) ? <Pill tone="accent">New</Pill> : null}
                  </div>
                  <strong>{tender.title}</strong>
                  <div className="text-muted" style={{ marginTop: 8 }}>
                    Deadline: {formatDateTime(tender.closing_at)}
                  </div>
                </button>
              ))}
            </div>
          ) : (
            <div className="empty-state">No fresh tenders are available yet.</div>
          )}
        </SectionCard>
      </div>

      <div className="grid-2">
        <SectionCard title="Latest Register" subtitle="Current review queue.">
          <TenderTable tenders={tenders.slice(0, 8)} selectedTenderId={selectedTenderId} onSelect={onSelectTender} showLastScraped />
        </SectionCard>

        <SectionCard title="Top Banks" subtitle="Banks contributing the most tenders in the visible scope.">
          {topIssuers.length ? (
            <div className="bar-list">
              {topIssuers.map((item) => (
                <div key={item.name} className="bar-row">
                  <div className="bar-head">
                    <div className="snapshot-bank">
                      <BankBadge bankName={item.name} size={34} />
                      <span>{item.name}</span>
                    </div>
                    <strong>{item.count}</strong>
                  </div>
                  <div className="bar-track">
                    <div className="bar-fill" style={{ width: `${Math.min(100, item.count * 10)}%` }} />
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="empty-state">No issuer data is available yet.</div>
          )}
        </SectionCard>
      </div>
    </div>
  );
}
