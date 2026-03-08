import { API_BASE } from "./constants";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, options);
  const contentType = response.headers.get("content-type") || "";
  const payload = contentType.includes("application/json") ? await response.json() : await response.text();
  if (!response.ok) {
    const detail = typeof payload === "string" ? payload : payload.detail || "Request failed";
    throw new Error(detail);
  }
  return payload;
}

export const api = {
  bootstrap: () => request("/bootstrap"),
  tenders: () => request("/tenders"),
  getRecentBucket: (kind, limit = 100) => request(`/tenders/recent?kind=${encodeURIComponent(kind)}&limit=${encodeURIComponent(limit)}`),
  getRecentBuckets: (limit = 100) => request(`/tenders/recent-buckets?limit=${encodeURIComponent(limit)}`),
  getReviewQueue: (limit = 250) => request(`/review-queue?limit=${encodeURIComponent(limit)}`),
  getDispatchPreview: (options = {}) => {
    const params = new URLSearchParams();
    if (options.skip_unchanged !== undefined) {
      params.set("skip_unchanged", String(Boolean(options.skip_unchanged)));
    }
    (options.selected_bank_names || []).forEach((bankName) => {
      if (bankName) {
        params.append("selected_bank_names", bankName);
      }
    });
    return request(`/dispatch/preview${params.toString() ? `?${params.toString()}` : ""}`);
  },
  getDeliveryLogs: (limit = 50) => request(`/delivery-logs?limit=${encodeURIComponent(limit)}`),
  getRunStatus: () => request("/run-status"),
  digestWorkbookUrl: (selectedBankNames = []) => {
    const params = new URLSearchParams();
    (selectedBankNames || []).forEach((bankName) => {
      if (bankName) {
        params.append("selected_bank_names", bankName);
      }
    });
    const query = params.toString();
    return `${API_BASE}/email/digest/export${query ? `?${query}` : ""}`;
  },
  databaseTenders: (query = {}) => {
    const params = new URLSearchParams();
    Object.entries(query || {}).forEach(([key, value]) => {
      if (value === undefined || value === null || value === "") {
        return;
      }
      params.set(key, String(value));
    });
    return request(`/tenders/database?${params.toString()}`);
  },
  tender: (id) => request(`/tenders/${id}`),
  updateTender: (id, payload) =>
    request(`/tenders/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  runScrape: (payload) =>
    request("/scrape/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload || {}),
    }),
  sendDigest: (payload) =>
    request("/email/digest", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  saveSettings: (payload) =>
    request("/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  saveSchedule: (payload) =>
    request("/schedule", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  saveRecipient: (payload) =>
    request("/recipients", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteRecipient: (id) => request(`/recipients/${id}`, { method: "DELETE" }),
  saveWatchlist: (payload) =>
    request("/watchlists", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteWatchlist: (id) => request(`/watchlists/${id}`, { method: "DELETE" }),
};
