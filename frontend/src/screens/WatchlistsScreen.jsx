import { SectionCard, Pill } from "../components";
import { linesToText } from "../utils";

function matchedCounts(tenders) {
  const counts = new Map();
  for (const tender of tenders) {
    for (const name of tender.matched_watchlists || []) {
      counts.set(name, (counts.get(name) || 0) + 1);
    }
  }
  return counts;
}

function matchedSamples(tenders) {
  const samples = new Map();
  for (const tender of tenders) {
    for (const name of tender.matched_watchlists || []) {
      if (!samples.has(name)) {
        samples.set(name, []);
      }
      const current = samples.get(name);
      if (current.length < 3) {
        current.push(tender.title);
      }
    }
  }
  return samples;
}

export function WatchlistsScreen({ watchlists, tenders, watchlistForm, setWatchlistForm, busy, onSave, onDelete }) {
  const counts = matchedCounts(tenders);
  const samples = matchedSamples(tenders);

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Saved Filters</h2>
          <p>Save reusable keyword filters and see what each one is catching right now.</p>
        </div>
      </div>

      <div className="grid-2">
        <SectionCard title="Current Filter Snapshot" subtitle="How the visible queue maps to saved filters right now.">
          {watchlists.length ? (
            <div className="doc-list">
              {watchlists.map((watchlist) => (
                <div className="mini-card" key={watchlist.id}>
                  <strong>{watchlist.name}</strong>
                  <div className="pill-row">
                    <Pill>{counts.get(watchlist.name) || 0} current matches</Pill>
                    <Pill tone={watchlist.active ? "success" : ""}>{watchlist.active ? "Active" : "Inactive"}</Pill>
                  </div>
                  <div className="text-muted">{(samples.get(watchlist.name) || []).join(" | ") || "No live matches in the current queue."}</div>
                </div>
              ))}
            </div>
          ) : (
            <div className="empty-state">No saved filters configured.</div>
          )}
        </SectionCard>

        <SectionCard title="Saved Filters" subtitle="Current saved monitoring profiles.">
          <div className="watchlist-list">
            {watchlists.length ? (
              watchlists.map((watchlist) => (
                <div className="mini-card" key={watchlist.id}>
                  <strong>{watchlist.name}</strong>
                  <div className="pill-row">
                    <Pill>{watchlist.min_score}+ score</Pill>
                    <Pill>{counts.get(watchlist.name) || 0} matches</Pill>
                    <Pill tone={watchlist.active ? "success" : ""}>{watchlist.active ? "Active" : "Inactive"}</Pill>
                  </div>
                  <div className="text-muted">Keywords: {(watchlist.keywords || []).join(", ") || "None"}</div>
                  <div className="text-muted">Current hits: {(samples.get(watchlist.name) || []).join(" | ") || "None yet"}</div>
                  <div className="action-row">
                    <button
                      className="button-secondary"
                      type="button"
                      onClick={() =>
                        setWatchlistForm({
                          id: watchlist.id,
                          name: watchlist.name,
                          keywordsText: linesToText(watchlist.keywords),
                          orgKeywordsText: linesToText(watchlist.org_keywords),
                          strategicKeywordsText: linesToText(watchlist.strategic_keywords),
                          min_score: watchlist.min_score,
                          recipientEmailsText: "",
                          active: watchlist.active,
                        })
                      }
                    >
                      Edit
                    </button>
                    <button className="button-ghost" type="button" onClick={() => onDelete(watchlist.id)}>
                      Delete
                    </button>
                  </div>
                </div>
              ))
            ) : (
              <div className="empty-state">No saved filters configured.</div>
            )}
          </div>
        </SectionCard>
      </div>

      <SectionCard title="Filter Editor" subtitle="Create or update a reusable filter profile.">
        <div className="form-grid">
          <div className="field">
            <label>Name</label>
            <input value={watchlistForm.name} onChange={(event) => setWatchlistForm((current) => ({ ...current, name: event.target.value }))} />
          </div>
          <div className="field">
            <label>Minimum Score</label>
            <input type="number" value={watchlistForm.min_score} onChange={(event) => setWatchlistForm((current) => ({ ...current, min_score: event.target.value }))} />
          </div>
          <div className="field">
            <label>Keywords</label>
            <textarea value={watchlistForm.keywordsText} onChange={(event) => setWatchlistForm((current) => ({ ...current, keywordsText: event.target.value }))} />
          </div>
          <div className="field">
            <label>Organisation Keywords</label>
            <textarea value={watchlistForm.orgKeywordsText} onChange={(event) => setWatchlistForm((current) => ({ ...current, orgKeywordsText: event.target.value }))} />
          </div>
          <div className="field">
            <label>Strategic Keywords</label>
            <textarea value={watchlistForm.strategicKeywordsText} onChange={(event) => setWatchlistForm((current) => ({ ...current, strategicKeywordsText: event.target.value }))} />
          </div>
        </div>
        <div className="action-row">
          <button className="button" type="button" disabled={busy} onClick={onSave}>
            Save Filter
          </button>
        </div>
      </SectionCard>
    </div>
  );
}
