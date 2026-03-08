import { Pill, SectionCard } from "../components";

export function RecipientsScreen({
  recipients,
  recipientForm,
  setRecipientForm,
  busy,
  onSave,
  onDelete,
}) {
  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Recipients</h2>
          <p>Manage who receives the scheduled or manual bank tender digest.</p>
        </div>
      </div>

      <div className="split-grid">
        <SectionCard title="Recipient Register" subtitle="Active recipients are included in manual and scheduled digest runs.">
          {recipients.length ? (
            <div className="recipient-list">
              {recipients.map((recipient) => (
                <div className="mini-card" key={recipient.id}>
                  <strong>{recipient.name}</strong>
                  <div className="text-muted">{recipient.email}</div>
                  <div className="pill-row">
                    <Pill>{recipient.group_name}</Pill>
                    <Pill>{recipient.provider}</Pill>
                    <Pill tone={recipient.active ? "success" : ""}>{recipient.active ? "Active" : "Inactive"}</Pill>
                  </div>
                  <div className="action-row">
                    <button className="button-secondary" type="button" onClick={() => setRecipientForm(recipient)}>
                      Edit
                    </button>
                    <button className="button-ghost" type="button" onClick={() => onDelete(recipient.id)}>
                      Delete
                    </button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="empty-state">No recipients configured.</div>
          )}
        </SectionCard>

        <SectionCard title="Recipient Editor" subtitle="Create or update a recipient record.">
          <div className="form-grid">
            <div className="field">
              <label>Name</label>
              <input value={recipientForm.name} onChange={(event) => setRecipientForm((current) => ({ ...current, name: event.target.value }))} />
            </div>
            <div className="field">
              <label>Email</label>
              <input value={recipientForm.email} onChange={(event) => setRecipientForm((current) => ({ ...current, email: event.target.value }))} />
            </div>
            <div className="field">
              <label>Group</label>
              <input value={recipientForm.group_name} onChange={(event) => setRecipientForm((current) => ({ ...current, group_name: event.target.value }))} />
            </div>
            <div className="field">
              <label>Provider</label>
              <select value={recipientForm.provider} onChange={(event) => setRecipientForm((current) => ({ ...current, provider: event.target.value }))}>
                <option value="gmail">Gmail</option>
                <option value="outlook">Outlook</option>
              </select>
            </div>
            <label className="field-inline">
              <input
                type="checkbox"
                checked={recipientForm.active}
                onChange={(event) => setRecipientForm((current) => ({ ...current, active: event.target.checked }))}
              />
              Recipient active
            </label>
          </div>
          <div className="action-row">
            <button className="button" type="button" disabled={busy} onClick={onSave}>
              Save Recipient
            </button>
          </div>
        </SectionCard>
      </div>
    </div>
  );
}
