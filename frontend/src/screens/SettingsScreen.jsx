import { useMemo, useState } from "react";

import { Pill, SectionCard, StatCard } from "../components";

const SMTP_PROVIDER_DEFAULTS = {
  gmail: { host: "smtp.gmail.com", port: 587 },
  outlook: { host: "smtp.office365.com", port: 587 },
};

const EMPTY_CUSTOM_BANK = {
  name: "",
  group: "Custom Bank",
  aliasesText: "",
};

function toggleBankSelection(currentSettings, bankName) {
  const selected = new Set(currentSettings.selected_bank_names || []);
  if (selected.has(bankName)) {
    selected.delete(bankName);
  } else {
    selected.add(bankName);
  }
  return Array.from(selected);
}

function applyMailProvider(current, provider) {
  const defaults = SMTP_PROVIDER_DEFAULTS[provider] || SMTP_PROVIDER_DEFAULTS.gmail;
  return {
    ...current,
    mail_provider: provider,
    smtp_host: defaults.host,
    smtp_port: defaults.port,
  };
}

function normalizeAliasList(value) {
  return Array.from(
    new Set(
      String(value || "")
        .split(/\r?\n|,/)
        .map((item) => item.trim())
        .filter(Boolean)
    )
  );
}

function upsertCustomBank(currentSettings, draft) {
  const name = String(draft.name || "").trim();
  if (!name) {
    return currentSettings;
  }
  const aliases = Array.from(new Set([name, ...normalizeAliasList(draft.aliasesText)]));
  const nextEntry = {
    name,
    group: String(draft.group || "").trim() || "Custom Bank",
    aliases,
  };
  const nextCatalog = [...(currentSettings.custom_bank_catalog || [])];
  const existingIndex = nextCatalog.findIndex((item) => item.name.toLowerCase() === name.toLowerCase());
  if (existingIndex >= 0) {
    nextCatalog[existingIndex] = nextEntry;
  } else {
    nextCatalog.push(nextEntry);
  }
  return {
    ...currentSettings,
    custom_bank_catalog: nextCatalog.sort((left, right) => left.name.localeCompare(right.name)),
  };
}

function removeCustomBank(currentSettings, bankName) {
  return {
    ...currentSettings,
    custom_bank_catalog: (currentSettings.custom_bank_catalog || []).filter((item) => item.name !== bankName),
    selected_bank_names: (currentSettings.selected_bank_names || []).filter((item) => item !== bankName),
  };
}

export function SettingsScreen({ settingsForm, setSettingsForm, bankCatalog, busy, onSave }) {
  const selectedBankNames = settingsForm?.selected_bank_names || [];
  const customBanks = settingsForm?.custom_bank_catalog || [];
  const [bankSearch, setBankSearch] = useState("");
  const [customBankDraft, setCustomBankDraft] = useState(EMPTY_CUSTOM_BANK);

  const visibleBanks = useMemo(() => {
    const searchTerm = bankSearch.trim().toLowerCase();
    if (!searchTerm) {
      return bankCatalog;
    }
    return bankCatalog.filter((bank) => `${bank.name} ${bank.group}`.toLowerCase().includes(searchTerm));
  }, [bankCatalog, bankSearch]);

  const selectedBankPreview = selectedBankNames.slice(0, 8);

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Settings</h2>
          <p>Configure crawl rules, sender defaults, and scheduled bank scope.</p>
        </div>
      </div>

      <div className="grid-4">
        <StatCard label="Banks In Catalog" value={bankCatalog.length} />
        <StatCard label="Scheduled Scope" value={selectedBankNames.length || "All"} />
        <StatCard label="Custom Banks" value={customBanks.length} />
        <StatCard label="Batch Size" value={settingsForm?.central_batch_size || 25} />
      </div>

      <div className="grid-2">
        <SectionCard title="Crawl Rules" subtitle="Scope, thresholds, and central crawl behavior.">
          <div className="form-grid">
            <div className="field">
              <label>Lookback Days</label>
              <input type="number" value={settingsForm?.lookback_days || 14} onChange={(event) => setSettingsForm((current) => ({ ...current, lookback_days: event.target.value }))} />
            </div>
            <div className="field">
              <label>Max Pages</label>
              <input type="number" value={settingsForm?.max_pages || 60} onChange={(event) => setSettingsForm((current) => ({ ...current, max_pages: event.target.value }))} />
            </div>
            <div className="field">
              <label>Minimum Relevance Score</label>
              <input
                type="number"
                value={settingsForm?.minimum_relevance_score || 60}
                onChange={(event) => setSettingsForm((current) => ({ ...current, minimum_relevance_score: event.target.value }))}
              />
            </div>
            <div className="field">
              <label>Pre-filter Score</label>
              <input type="number" value={settingsForm?.pre_filter_score || 28} onChange={(event) => setSettingsForm((current) => ({ ...current, pre_filter_score: event.target.value }))} />
            </div>
            <div className="field">
              <label>Central Batch Size</label>
              <input
                type="number"
                value={settingsForm?.central_batch_size || 25}
                onChange={(event) => setSettingsForm((current) => ({ ...current, central_batch_size: event.target.value }))}
              />
            </div>
            <label className="field-inline" style={{ alignSelf: "end", minHeight: 42 }}>
              <input
                type="checkbox"
                checked={!!settingsForm?.central_browser_visible}
                onChange={(event) => setSettingsForm((current) => ({ ...current, central_browser_visible: event.target.checked }))}
              />
              Show central browser during crawl
            </label>
          </div>
        </SectionCard>

        <SectionCard title="Mail Sender" subtitle="Switch provider defaults without touching backend passwords.">
          <div className="form-grid">
            <div className="field">
              <label>Mail Provider</label>
              <select value={settingsForm?.mail_provider || "gmail"} onChange={(event) => setSettingsForm((current) => applyMailProvider(current, event.target.value))}>
                <option value="gmail">Gmail</option>
                <option value="outlook">Outlook / Microsoft 365</option>
              </select>
            </div>
            <div className="field">
              <label>Sender Email</label>
              <input value={settingsForm?.sender_email || ""} onChange={(event) => setSettingsForm((current) => ({ ...current, sender_email: event.target.value }))} />
            </div>
            <div className="field">
              <label>SMTP Host</label>
              <input value={settingsForm?.smtp_host || ""} onChange={(event) => setSettingsForm((current) => ({ ...current, smtp_host: event.target.value }))} />
            </div>
            <div className="field">
              <label>SMTP Port</label>
              <input type="number" value={settingsForm?.smtp_port || 587} onChange={(event) => setSettingsForm((current) => ({ ...current, smtp_port: event.target.value }))} />
            </div>
          </div>
        </SectionCard>
      </div>

      <SectionCard title="Keyword Rules" subtitle="Tune bank and opportunity matching without one oversized form.">
        <div className="form-grid">
          <div className="field">
            <label>Bank Keywords</label>
            <textarea value={settingsForm?.bank_keywords_text || ""} onChange={(event) => setSettingsForm((current) => ({ ...current, bank_keywords_text: event.target.value }))} />
          </div>
          <div className="field">
            <label>Organisation Keywords</label>
            <textarea value={settingsForm?.bank_org_keywords_text || ""} onChange={(event) => setSettingsForm((current) => ({ ...current, bank_org_keywords_text: event.target.value }))} />
          </div>
          <div className="field" style={{ gridColumn: "1 / -1" }}>
            <label>Strategic Keywords</label>
            <textarea value={settingsForm?.strategic_keywords_text || ""} onChange={(event) => setSettingsForm((current) => ({ ...current, strategic_keywords_text: event.target.value }))} />
          </div>
        </div>
      </SectionCard>

      <SectionCard title="PDF Summary Engine" subtitle="Choose how stored PDF summaries are generated before they are reused in mail and review screens.">
        <div className="form-grid">
          <div className="field">
            <label>Summary Provider</label>
            <select value={settingsForm?.summary_provider || "extractive"} onChange={(event) => setSettingsForm((current) => ({ ...current, summary_provider: event.target.value }))}>
              <option value="extractive">Built-in Extractive</option>
              <option value="ollama">Ollama Local Model</option>
            </select>
          </div>
          <div className="field">
            <label>Ollama Base URL</label>
            <input value={settingsForm?.ollama_base_url || ""} onChange={(event) => setSettingsForm((current) => ({ ...current, ollama_base_url: event.target.value }))} placeholder="http://127.0.0.1:11434" />
          </div>
          <div className="field">
            <label>Ollama Model</label>
            <input value={settingsForm?.ollama_model || ""} onChange={(event) => setSettingsForm((current) => ({ ...current, ollama_model: event.target.value }))} placeholder="llama3.2:3b" />
          </div>
        </div>
        <div className="text-muted" style={{ marginTop: 14 }}>
          Built-in summaries are fast and free. Ollama runs locally, stores the generated summary in the tender record, and reuses it in email until the source document text changes.
        </div>
      </SectionCard>

      <div className="grid-2">
        <SectionCard title="Scheduled Bank Scope" subtitle="Scheduled runs use the banks selected here. Manual runs can use the top bank filter for one-bank enrichment.">
          <div className="key-value-grid">
            <div className="key-value-card">
              <span>Current scope</span>
              <strong>{selectedBankNames.length ? `${selectedBankNames.length} selected banks` : "All banks in catalog"}</strong>
            </div>
            <div className="key-value-card">
              <span>Custom banks</span>
              <strong>{customBanks.length}</strong>
            </div>
          </div>

          <div className="action-row" style={{ marginTop: 14 }}>
            <button className="button-secondary" type="button" onClick={() => setSettingsForm((current) => ({ ...current, selected_bank_names: [] }))}>
              Use All Banks
            </button>
            <button className="button-ghost" type="button" onClick={() => setSettingsForm((current) => ({ ...current, selected_bank_names: bankCatalog.map((bank) => bank.name) }))}>
              Select All
            </button>
          </div>

          {selectedBankNames.length ? (
            <div className="pill-row" style={{ marginTop: 14 }}>
              {selectedBankPreview.map((name) => (
                <Pill key={name} tone="accent">
                  {name}
                </Pill>
              ))}
              {selectedBankNames.length > selectedBankPreview.length ? <Pill>{selectedBankNames.length - selectedBankPreview.length} more</Pill> : null}
            </div>
          ) : (
            <div className="text-muted" style={{ marginTop: 14 }}>No bank is pinned, so the scheduler will track the full catalog.</div>
          )}

          <div className="field" style={{ marginTop: 14 }}>
            <label>Search Bank Catalog</label>
            <input value={bankSearch} onChange={(event) => setBankSearch(event.target.value)} placeholder="Filter by bank or group" />
          </div>

          <details className="settings-collapse" style={{ marginTop: 12 }}>
            <summary className="settings-collapse-summary">Browse bank catalog ({visibleBanks.length})</summary>
            <div className="settings-scroll-panel">
              <div className="bank-check-grid">
                {visibleBanks.map((bank) => (
                  <label className="bank-check" key={bank.name}>
                    <input
                      type="checkbox"
                      checked={selectedBankNames.includes(bank.name)}
                      onChange={() =>
                        setSettingsForm((current) => ({
                          ...current,
                          selected_bank_names: toggleBankSelection(current, bank.name),
                        }))
                      }
                    />
                    <span>
                      <strong>{bank.name}</strong>
                      <small>{bank.group}</small>
                    </span>
                  </label>
                ))}
              </div>
            </div>
          </details>
        </SectionCard>

        <SectionCard title="Custom Bank Catalog" subtitle="Add a bank once, then use it in filters, scheduled scope, and one-bank enrichment runs.">
          <div className="form-grid">
            <div className="field">
              <label>Bank Name</label>
              <input value={customBankDraft.name} onChange={(event) => setCustomBankDraft((current) => ({ ...current, name: event.target.value }))} placeholder="Example Bank Ltd" />
            </div>
            <div className="field">
              <label>Group</label>
              <input value={customBankDraft.group} onChange={(event) => setCustomBankDraft((current) => ({ ...current, group: event.target.value }))} placeholder="Private Bank" />
            </div>
            <div className="field" style={{ gridColumn: "1 / -1" }}>
              <label>Aliases</label>
              <textarea
                value={customBankDraft.aliasesText}
                onChange={(event) => setCustomBankDraft((current) => ({ ...current, aliasesText: event.target.value }))}
                placeholder="One alias per line or comma-separated"
              />
            </div>
          </div>
          <div className="action-row">
            <button
              className="button-secondary"
              type="button"
              onClick={() => {
                setSettingsForm((current) => upsertCustomBank(current, customBankDraft));
                setCustomBankDraft(EMPTY_CUSTOM_BANK);
              }}
            >
              Add Or Update Bank
            </button>
          </div>

          <div className="recipient-list" style={{ marginTop: 14 }}>
            {customBanks.length ? (
              customBanks.map((bank) => (
                <div className="mini-card" key={bank.name}>
                  <strong>{bank.name}</strong>
                  <div className="pill-row">
                    <Pill>{bank.group}</Pill>
                    <Pill>{(bank.aliases || []).length} aliases</Pill>
                  </div>
                  <div className="text-muted">{(bank.aliases || []).join(", ")}</div>
                  <div className="action-row">
                    <button
                      className="button-secondary"
                      type="button"
                      onClick={() =>
                        setCustomBankDraft({
                          name: bank.name,
                          group: bank.group,
                          aliasesText: (bank.aliases || []).filter((item) => item !== bank.name).join("\n"),
                        })
                      }
                    >
                      Edit
                    </button>
                    <button className="button-ghost" type="button" onClick={() => setSettingsForm((current) => removeCustomBank(current, bank.name))}>
                      Remove
                    </button>
                  </div>
                </div>
              ))
            ) : (
              <div className="empty-state">No custom banks added yet.</div>
            )}
          </div>
        </SectionCard>
      </div>

      <div className="action-row">
        <button className="button" type="button" disabled={busy} onClick={onSave}>
          Save Settings
        </button>
      </div>
    </div>
  );
}
