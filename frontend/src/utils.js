import { ALL_BANKS_VALUE } from "./constants";

const TENDER_ASK_PATTERNS = [
  { label: "Consultant appointment", patterns: ["appointment of consultant", "engagement of consultant"] },
  { label: "Bidder selection", patterns: ["selection of bidder", "selection of agency", "selection of service provider", "selection of cert-in empaneled bidder"] },
  { label: "Insurance cover", patterns: ["insurance policy", "indemnity insurance", "all risk", "terrorism insurance"] },
  { label: "Empanelment", patterns: ["empanelment"] },
  { label: "EOI response", patterns: ["expression of interest", "eoi"] },
  { label: "Security audit", patterns: ["cyber security audit", "information security audit", "security audit"] },
  { label: "Audit / assessment", patterns: ["assessment", "evaluation", "audit"] },
  { label: "Policy implementation", patterns: ["implementation of guidelines", "expected credit loss", "policy section"] },
  { label: "RFP response", patterns: ["request for proposal", "rfp"] },
  { label: "Tender response", patterns: ["tender"] },
];

export function formatDateTime(value) {
  if (!value) {
    return "Not available";
  }
  return new Date(value).toLocaleString("en-IN", {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatAmount(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "N/A";
  }
  return new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: 0,
  }).format(Number(value));
}

export function titleCase(value) {
  return value?.toLowerCase().replace(/\b\w/g, (match) => match.toUpperCase());
}

export function formatLifecycleStage(stage) {
  if (!stage) {
    return "Unstaged";
  }
  return titleCase(String(stage).replaceAll("_", " "));
}

export function daysUntil(value) {
  if (!value) {
    return null;
  }
  const date = new Date(value);
  const now = new Date();
  date.setHours(0, 0, 0, 0);
  now.setHours(0, 0, 0, 0);
  return Math.round((date - now) / 86400000);
}

export function priorityTone(priority) {
  if (priority === "High") {
    return "danger";
  }
  if (priority === "Medium") {
    return "warning";
  }
  return "success";
}

export function urgencyPill(deadline) {
  const days = daysUntil(deadline);
  if (days === null) {
    return { label: "No deadline", tone: "" };
  }
  if (days < 0) {
    return { label: `Overdue by ${Math.abs(days)}d`, tone: "danger" };
  }
  if (days === 0) {
    return { label: "Due today", tone: "danger" };
  }
  if (days <= 2) {
    return { label: `${days}d left`, tone: "danger" };
  }
  if (days <= 5) {
    return { label: `${days}d left`, tone: "warning" };
  }
  return { label: `${days}d left`, tone: "success" };
}

export function scheduleSummary(schedule) {
  if (!schedule?.enabled) {
    return "Disabled";
  }
  const runTime = schedule?.run_time || "08:30";
  const frequency = (schedule?.frequency || "daily").toLowerCase();
  if (frequency === "hourly") {
    return `Hourly at ${runTime.slice(-2)} min`;
  }
  if (frequency === "fortnightly") {
    return `${runTime} every 14 days`;
  }
  return `${runTime} daily`;
}

export function scheduleFrequencyLabel(frequency) {
  const value = (frequency || "daily").toLowerCase();
  if (value === "hourly") {
    return "Hourly";
  }
  if (value === "fortnightly") {
    return "Fortnightly";
  }
  return "Daily";
}

export function stringToLines(value) {
  return value
    .split(/\r?\n|,/)
    .map((item) => item.trim())
    .filter(Boolean);
}

export function linesToText(values) {
  return (values || []).join("\n");
}

export function getBankName(tender) {
  return tender?.metadata?.bank_name || tender?.organization || "Unmapped";
}

export function getProjectType(tender) {
  return tender?.metadata?.opportunity_type || tender?.product_category || tender?.tender_category || "Unclassified";
}

export function getTenderAsk(tender) {
  const title = String(tender?.title || "").trim().toLowerCase();
  for (const entry of TENDER_ASK_PATTERNS) {
    if (entry.patterns.some((pattern) => title.includes(pattern))) {
      return entry.label;
    }
  }
  return tender?.recommended_action || getProjectType(tender);
}

export function bankOptionsFromCatalog(bankCatalog = []) {
  return [
    { value: ALL_BANKS_VALUE, label: "All Indian Banks" },
    ...bankCatalog.map((bank) => ({ value: bank.name, label: bank.name })),
  ];
}

export function getPrimaryDocumentHref(tender) {
  const primaryDocument = (tender?.documents || []).find((item) => item.local_path || item.download_url || item.source_url);
  if (!primaryDocument) {
    return tender?.detail_url || tender?.document_page_url || "#";
  }
  if (primaryDocument.id) {
    return `/api/documents/${primaryDocument.id}/download`;
  }
  return primaryDocument.download_url || primaryDocument.source_url || tender?.detail_url || "#";
}

export function isTenderNew(tender) {
  if (typeof tender?.is_new === "boolean") {
    return tender.is_new;
  }
  if (!tender?.first_seen_at) {
    return false;
  }
  const firstSeen = new Date(tender.first_seen_at);
  if (Number.isNaN(firstSeen.getTime())) {
    return false;
  }
  return Date.now() - firstSeen.getTime() < 24 * 60 * 60 * 1000;
}
