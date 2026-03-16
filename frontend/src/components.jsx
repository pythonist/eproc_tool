import { useEffect, useState } from "react";
import {
  Accordion,
  AccordionDetails,
  AccordionSummary,
  AppBar,
  Avatar,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Divider,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  IconButton,
  MenuItem,
  Paper,
  Select,
  Stack,
  Tab,
  Tabs,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Typography,
} from "@mui/material";
import DashboardRounded from "@mui/icons-material/DashboardRounded";
import CloseRounded from "@mui/icons-material/CloseRounded";
import DescriptionRounded from "@mui/icons-material/DescriptionRounded";
import ExpandMoreRounded from "@mui/icons-material/ExpandMoreRounded";
import GroupsRounded from "@mui/icons-material/GroupsRounded";
import HistoryRounded from "@mui/icons-material/HistoryRounded";
import MailRounded from "@mui/icons-material/MailRounded";
import NotificationsActiveRounded from "@mui/icons-material/NotificationsActiveRounded";
import PlayCircleRounded from "@mui/icons-material/PlayCircleRounded";
import ScheduleRounded from "@mui/icons-material/ScheduleRounded";
import SearchRounded from "@mui/icons-material/SearchRounded";
import SettingsRounded from "@mui/icons-material/SettingsRounded";
import StorageRounded from "@mui/icons-material/StorageRounded";
import TuneRounded from "@mui/icons-material/TuneRounded";

import { getBankLogo, getBankInitials } from "./bankAssets";
import { TABS } from "./constants";
import {
  formatAmount,
  formatDateTime,
  getBankName,
  getPrimaryDocumentHref,
  getProjectType,
  getTenderAsk,
  isTenderNew,
  priorityTone,
  scheduleSummary,
  titleCase,
  urgencyPill,
} from "./utils";

const TAB_ICONS = {
  dashboard: DashboardRounded,
  scrape: PlayCircleRounded,
  database: StorageRounded,
  tenders: TuneRounded,
  pdf: DescriptionRounded,
  watchlists: NotificationsActiveRounded,
  scheduler: ScheduleRounded,
  mail: MailRounded,
  recipients: GroupsRounded,
  logs: HistoryRounded,
  settings: SettingsRounded,
};
const BRAND_MARK_SRC = "/pwc-mark.png";

function toneSx(tone = "") {
  if (tone === "accent") {
    return {
      bgcolor: "rgba(208, 74, 2, 0.10)",
      color: "#8A3300",
      borderColor: "rgba(208, 74, 2, 0.16)",
    };
  }
  if (tone === "warning") {
    return {
      bgcolor: "rgba(221, 122, 1, 0.10)",
      color: "#8C4B02",
      borderColor: "rgba(221, 122, 1, 0.16)",
    };
  }
  if (tone === "success") {
    return {
      bgcolor: "rgba(46, 132, 74, 0.10)",
      color: "#2E844A",
      borderColor: "rgba(46, 132, 74, 0.16)",
    };
  }
  if (tone === "danger") {
    return {
      bgcolor: "rgba(186, 5, 23, 0.08)",
      color: "#BA0517",
      borderColor: "rgba(186, 5, 23, 0.14)",
    };
  }
  return {
    bgcolor: "#F5F2EC",
    color: "#5F6570",
    borderColor: "#E3DBCF",
  };
}

function chunkDetailPairs(pairs) {
  const rows = [];
  for (let index = 0; index < pairs.length; index += 2) {
    rows.push({ pairs: pairs.slice(index, index + 2) });
  }
  return rows;
}

function fallbackDetailSections(tender) {
  const rawFields = tender?.metadata?.raw_fields || {};
  const rawOrValue = (label, value, formatter) => {
    if (rawFields[label]) {
      return String(rawFields[label]);
    }
    if (value === null || value === undefined || value === "") {
      return "";
    }
    return formatter ? formatter(value) : String(value);
  };

  const sections = [];
  const organisationPairs = [
    { label: "Organisation Name", value: rawOrValue("Organisation Name", tender?.organization) },
    { label: "Organisation Type", value: rawOrValue("Organisation Type", tender?.organization_type) },
  ].filter((pair) => pair.value);
  if (organisationPairs.length) {
    sections.push({ title: "Organisation Details", rows: chunkDetailPairs(organisationPairs) });
  }

  const tenderPairs = [
    { label: "Tender Title", value: rawOrValue("Tender Title", tender?.title) },
    { label: "Tender Reference Number", value: rawOrValue("Tender Reference Number", tender?.tender_ref_no || tender?.tender_external_id) },
    { label: "Tender Type", value: rawOrValue("Tender Type", tender?.tender_type) },
    { label: "Tender Category", value: rawOrValue("Tender Category", tender?.tender_category) },
    { label: "Product Category", value: rawOrValue("Product Category", tender?.product_category) },
    { label: "Product Sub-Category", value: rawOrValue("Product Sub-Category", tender?.product_sub_category) },
    { label: "Tender Fee", value: rawOrValue("Tender Fee", tender?.tender_fee, formatAmount) },
    { label: "EMD", value: rawOrValue("EMD", tender?.emd_amount, formatAmount) },
    { label: "Location", value: rawOrValue("Location", tender?.location) },
  ].filter((pair) => pair.value);
  if (tenderPairs.length) {
    sections.push({ title: "Tender Details", rows: chunkDetailPairs(tenderPairs) });
  }

  const criticalPairs = [
    { label: "ePublished Date", value: rawOrValue("ePublished Date", tender?.published_at, formatDateTime) },
    { label: "Bid Opening Date", value: rawOrValue("Bid Opening Date", tender?.opening_at, formatDateTime) },
    { label: "Document Download Start Date", value: rawOrValue("Document Download Start Date", tender?.document_start_at, formatDateTime) },
    { label: "Document Download End Date", value: rawOrValue("Document Download End Date", tender?.document_end_at, formatDateTime) },
    { label: "Bid Submission Start Date", value: rawOrValue("Bid Submission Start Date", tender?.bid_start_at, formatDateTime) },
    { label: "Bid Submission End Date", value: rawOrValue("Bid Submission End Date", tender?.closing_at, formatDateTime) },
  ].filter((pair) => pair.value);
  if (criticalPairs.length) {
    sections.push({ title: "Critical Dates", rows: chunkDetailPairs(criticalPairs) });
  }

  const workRows = [];
  const workDescription = rawOrValue("Work Description", tender?.work_description);
  if (workDescription) {
    workRows.push({ pairs: [{ label: "Work Description", value: workDescription }] });
  }
  const issuerUrl = tender?.metadata?.issuer_portal_url || tender?.metadata?.tender_document_url;
  const tenderDocument = rawOrValue("Tender Document", issuerUrl);
  if (tenderDocument) {
    workRows.push({ pairs: [{ label: "Tender Document", value: tenderDocument, href: issuerUrl || tenderDocument }] });
  }
  if (workRows.length) {
    sections.push({ title: "Work Details", rows: workRows });
  }

  const authorityPairs = [
    { label: "Name", value: rawOrValue("Name", tender?.contact_name) },
    { label: "Address", value: rawOrValue("Address", tender?.contact_address) },
  ].filter((pair) => pair.value);
  if (authorityPairs.length) {
    sections.push({ title: "Tender Inviting Authority Details", rows: chunkDetailPairs(authorityPairs) });
  }
  return sections;
}

function getDetailSections(tender) {
  const sections = tender?.metadata?.detail_sections || [];
  return sections.length ? sections : fallbackDetailSections(tender);
}

function getPrimaryAction(tender) {
  const primaryDocument = (tender?.documents || []).find((item) => item.local_path || item.download_url || item.source_url);
  if (primaryDocument) {
    return { label: "Open Stored Document", href: getPrimaryDocumentHref(tender) };
  }
  const issuerUrl = tender?.metadata?.issuer_portal_url || tender?.metadata?.tender_document_url;
  if (issuerUrl) {
    return { label: "Open Issuer Portal", href: issuerUrl };
  }
  return null;
}

function DetailValue({ pair }) {
  const href = pair?.href || (String(pair?.value || "").startsWith("http") ? pair.value : "");
  if (!href) {
    return <strong>{pair?.value || " "}</strong>;
  }
  return (
    <strong>
      <a href={href} target="_blank" rel="noreferrer">
        {pair?.value}
      </a>
    </strong>
  );
}

export function BankBadge({ bankName, size = 36 }) {
  const logo = getBankLogo(bankName);
  return (
    <Avatar
      src={logo || undefined}
      alt={bankName}
      variant="square"
      sx={{
        width: size,
        height: size,
        bgcolor: logo ? "common.white" : "secondary.light",
        color: logo ? "transparent" : "secondary.dark",
        border: "1px solid rgba(31, 41, 55, 0.08)",
        borderRadius: "8px",
        fontWeight: 800,
        fontSize: size < 30 ? 11 : 12,
      }}
    >
      {!logo ? getBankInitials(bankName) : null}
    </Avatar>
  );
}

function tabIconFor(tabId) {
  return TAB_ICONS[tabId] || DashboardRounded;
}

export function Pill({ tone = "", children }) {
  return (
    <Chip
      label={children}
      size="small"
      variant="outlined"
      sx={{
        fontWeight: 700,
        borderWidth: 1,
        ...toneSx(tone),
      }}
    />
  );
}

export function StatCard({ label, value, meta }) {
  return (
    <Card className="stat-card-shell" sx={{ height: "100%" }}>
      <CardContent sx={{ display: "grid", gap: 0.75, p: { xs: 2, md: 2.25 } }}>
        <Typography variant="overline" className="card-kicker" sx={{ color: "text.secondary", letterSpacing: "0.12em" }}>
          {label}
        </Typography>
        <Typography variant="h4" sx={{ fontSize: { xs: 28, md: 34 }, color: "secondary.dark" }}>
          {value}
        </Typography>
        {meta ? (
          <Typography variant="body2" color="text.secondary">
            {meta}
          </Typography>
        ) : null}
      </CardContent>
    </Card>
  );
}

export function SectionCard({ title, subtitle, actions, children }) {
  return (
    <Card className="section-card-shell">
      <CardContent sx={{ p: { xs: 2, md: 2.25 } }}>
        <Box className="section-heading" sx={{ mb: 1.5 }}>
          <Box sx={{ minWidth: 0 }}>
            <Typography variant="h6">{title}</Typography>
            {subtitle ? (
              <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
                {subtitle}
              </Typography>
            ) : null}
          </Box>
          {actions ? <Box className="section-heading-actions" sx={{ flexShrink: 0 }}>{actions}</Box> : null}
        </Box>
        {children}
      </CardContent>
    </Card>
  );
}

export function InfoPanel({ label = "Info", title, children }) {
  return (
    <Accordion
      disableGutters
      elevation={0}
      sx={{
        border: "1px solid #DFD8CF",
        borderRadius: "6px !important",
        bgcolor: "common.white",
        "&:before": { display: "none" },
        "&.Mui-expanded": {
          borderRadius: "6px !important",
        },
      }}
    >
      <AccordionSummary expandIcon={<ExpandMoreRounded />} sx={{ minHeight: 42, px: 1.5, py: 0 }}>
        <Typography variant="body2" sx={{ fontWeight: 800 }}>
          {label}
        </Typography>
      </AccordionSummary>
      <AccordionDetails sx={{ pt: 0, px: 2, pb: 2 }}>
        {title ? (
          <Typography variant="subtitle2" sx={{ mb: 1, fontWeight: 800 }}>
            {title}
          </Typography>
        ) : null}
        {children}
      </AccordionDetails>
    </Accordion>
  );
}

export function Sidebar() {
  return null;
}

export function Topbar({
  activeTab,
  onTabChange,
  search,
  onSearch,
  activeBankName,
  bankOptions,
  onBankChange,
  scrapeState,
  latestRun,
  schedule,
}) {
  return (
    <AppBar position="sticky" color="transparent" elevation={0} className="topbar">
      <Box sx={{ px: { xs: 2, md: 3 }, py: { xs: 2, md: 2.5 } }} className="topbar-main-shell">
        <Box className="topbar-grid">
          <Box sx={{ minWidth: 0 }} className="topbar-brand-block">
            <Box className="brand-lockup">
              <img className="brand-mark" src={BRAND_MARK_SRC} alt="PwC mark" />
              <Box sx={{ minWidth: 0 }}>
                <Typography variant="overline" className="topbar-kicker" sx={{ letterSpacing: "0.18em", color: "primary.main", fontWeight: 800 }}>
                  PwC E-Procurement
                </Typography>
                <Typography variant="h4" sx={{ mt: 0.5, fontSize: { xs: 23, md: 30 }, color: "secondary.main" }}>
                  Bank Tender Operations
                </Typography>
              </Box>
            </Box>
            <Typography variant="body2" className="topbar-description" sx={{ mt: 0.85, maxWidth: 620, color: "text.secondary" }}>
              Crawl, review, shortlist, and dispatch from one structured workspace.
            </Typography>
          </Box>

          <Stack direction={{ xs: "column", sm: "row" }} spacing={1.25} alignItems={{ xs: "stretch", sm: "center" }} className="topbar-controls">
            <TextField
              size="small"
              value={search}
              onChange={(event) => onSearch(event.target.value)}
              placeholder="Search title, bank, summary, reference"
              InputProps={{
                startAdornment: <SearchRounded fontSize="small" style={{ marginRight: 8, opacity: 0.7 }} />,
              }}
              sx={{
                minWidth: { xs: "100%", sm: 280, md: 340 },
                "& .MuiOutlinedInput-root": {
                  bgcolor: "#FFFFFF",
                  borderRadius: "10px",
                },
              }}
            />
            <FormControl size="small" sx={{ minWidth: { xs: "100%", sm: 220 } }}>
              <Select
                value={activeBankName}
                onChange={(event) => onBankChange(event.target.value)}
                sx={{
                  bgcolor: "#FFFFFF",
                  borderRadius: "10px",
                }}
              >
                {bankOptions.map((option) => (
                  <MenuItem key={option.value} value={option.value}>
                    {option.label}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
          </Stack>
        </Box>
        <Box className="topbar-tabs-row">
          <Tabs
            value={activeTab}
            onChange={(_, value) => onTabChange(value)}
            variant="scrollable"
            scrollButtons="auto"
            sx={{
              minHeight: 0,
              "& .MuiTabs-indicator": { display: "none" },
              "& .MuiTabs-flexContainer": {
                gap: "10px",
              },
            }}
          >
            {TABS.map((tab) => {
              const Icon = tabIconFor(tab.id);
              const selected = activeTab === tab.id;
              return (
                <Tab
                  key={tab.id}
                  value={tab.id}
                  icon={<Icon fontSize="small" />}
                  iconPosition="start"
                  label={tab.label}
                  disableRipple
                  sx={{
                    border: "1px solid rgba(223, 216, 207, 0.95)",
                    borderRadius: "999px",
                    bgcolor: selected ? "#FFFFFF" : "transparent",
                    color: selected ? "#B53F02" : "#5C544B",
                    fontWeight: 800,
                    minHeight: 40,
                    minWidth: 0,
                    px: 1.4,
                    boxShadow: selected ? "0 6px 18px rgba(24, 24, 24, 0.05)" : "none",
                    "&:hover": {
                      bgcolor: "#FFF8F1",
                    },
                  }}
                />
              );
            })}
          </Tabs>
          <Box className="topbar-status-row">
            <Pill tone="accent">Last sync {latestRun?.finished_at ? formatDateTime(latestRun.finished_at) : "Pending"}</Pill>
            <Pill tone={scrapeState?.running ? "warning" : "success"}>{scrapeState?.running ? "Scrape running" : "Scrape idle"}</Pill>
            <Pill tone={schedule?.enabled ? "success" : ""}>{scheduleSummary(schedule)}</Pill>
          </Box>
        </Box>
      </Box>
    </AppBar>
  );
}

export function TenderTable({ tenders, selectedTenderId, onSelect, showKeywords = false, compact = false, showLastScraped = false }) {
  return (
    <TableContainer
      component={Paper}
      variant="outlined"
      sx={{
        borderRadius: "10px",
        borderColor: "rgba(31, 41, 55, 0.08)",
        overflowX: "auto",
      }}
    >
      <Table size={compact ? "small" : "medium"} sx={{ minWidth: showKeywords || showLastScraped ? 1240 : 980 }}>
        <TableHead>
          <TableRow>
            <TableCell>Tender</TableCell>
            <TableCell>Bank / Organisation</TableCell>
            {showKeywords ? <TableCell>Keywords</TableCell> : null}
            <TableCell>Priority</TableCell>
            <TableCell>Score</TableCell>
            <TableCell>Deadline</TableCell>
            {showLastScraped ? <TableCell>Last Scraped</TableCell> : null}
            <TableCell>Docs</TableCell>
            <TableCell>Status</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {tenders.length ? (
            tenders.map((tender) => {
              const urgency = urgencyPill(tender.closing_at);
              const keywordItems = [getProjectType(tender), getTenderAsk(tender), ...(tender.tags || []).filter(Boolean)].slice(0, 4);
              const bankName = getBankName(tender);
              const isNew = isTenderNew(tender);
              return (
                <TableRow
                  key={tender.id}
                  hover
                  selected={selectedTenderId === tender.id}
                  onClick={() => onSelect(tender.id)}
                  sx={{ cursor: "pointer" }}
                >
                  <TableCell sx={{ minWidth: 320 }}>
                    <Stack spacing={1}>
                      <Box>
                        <Typography variant="subtitle2" sx={{ fontWeight: 800 }}>
                          {tender.title}
                        </Typography>
                        <Typography variant="caption" color="text.secondary">
                          {tender.tender_ref_no || tender.tender_external_id || "Reference unavailable"}
                        </Typography>
                      </Box>
                      <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap>
                        {isNew ? <Pill tone="accent">New</Pill> : null}
                        <Pill tone={priorityTone(tender.priority)}>{tender.priority}</Pill>
                        <Pill>{getTenderAsk(tender)}</Pill>
                        {tender.digest_selected ? <Pill tone="accent">Digest</Pill> : null}
                        {tender.is_updated ? <Pill tone="warning">Updated</Pill> : null}
                      </Stack>
                    </Stack>
                  </TableCell>
                  <TableCell sx={{ minWidth: 220 }}>
                    <Stack direction="row" spacing={1.25} alignItems="center">
                      <BankBadge bankName={bankName} size={34} />
                      <Box sx={{ minWidth: 0 }}>
                        <Typography variant="subtitle2" sx={{ fontWeight: 800 }}>
                          {bankName}
                        </Typography>
                        <Typography variant="caption" color="text.secondary">
                          {tender.organization}
                        </Typography>
                      </Box>
                    </Stack>
                  </TableCell>
                  {showKeywords ? (
                    <TableCell sx={{ minWidth: 220 }}>
                      <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap>
                        {keywordItems.length ? keywordItems.map((item) => <Pill key={`${tender.id}-${item}`}>{item}</Pill>) : <Typography variant="caption">No tags</Typography>}
                      </Stack>
                    </TableCell>
                  ) : null}
                  <TableCell>
                    <Pill tone={priorityTone(tender.priority)}>{tender.priority}</Pill>
                  </TableCell>
                  <TableCell>
                    <Typography variant="subtitle2" sx={{ fontWeight: 800 }}>
                      {tender.relevance_score}
                    </Typography>
                  </TableCell>
                  <TableCell sx={{ minWidth: 170 }}>
                    <Typography variant="subtitle2" sx={{ fontWeight: 800 }}>
                      {formatDateTime(tender.closing_at)}
                    </Typography>
                    <Box sx={{ mt: 0.75 }}>
                      <Pill tone={urgency.tone}>{urgency.label}</Pill>
                    </Box>
                  </TableCell>
                  {showLastScraped ? (
                    <TableCell sx={{ minWidth: 170 }}>
                      <Typography variant="subtitle2" sx={{ fontWeight: 800 }}>
                        {formatDateTime(tender.last_scraped_at)}
                      </Typography>
                    </TableCell>
                  ) : null}
                  <TableCell sx={{ minWidth: 140 }}>
                    <Typography variant="subtitle2" sx={{ fontWeight: 800 }}>
                      {tender.document_count || 0}
                    </Typography>
                    <Typography variant="caption" color="text.secondary">
                      {tender.parsed_document_count || 0} parsed / {tender.document_status}
                    </Typography>
                  </TableCell>
                  <TableCell>
                    <Pill>{tender.status}</Pill>
                  </TableCell>
                </TableRow>
              );
            })
          ) : (
            <TableRow>
              <TableCell colSpan={showKeywords ? (showLastScraped ? 9 : 8) : showLastScraped ? 8 : 7}>
                <Box className="empty-state">No tenders match the current filters.</Box>
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>
    </TableContainer>
  );
}

export function TenderDetailPanel({ tender, statuses, onUpdateWorkflow, saving, onToggleDigest, onOpenDocuments }) {
  if (!tender) {
    return <Box className="empty-state">Select a tender from the register to inspect the mirrored summary, documents, and workflow.</Box>;
  }

  return (
    <DetailDrawerBody
      tender={tender}
      statuses={statuses}
      onUpdateWorkflow={onUpdateWorkflow}
      saving={saving}
      onToggleDigest={onToggleDigest}
      onOpenDocuments={onOpenDocuments}
    />
  );
}

function DetailDrawerBody({ tender, statuses, onUpdateWorkflow, saving, onToggleDigest, onOpenDocuments }) {
  const coverDetails = tender.metadata?.cover_details || [];
  const detailSections = getDetailSections(tender);
  const primaryAction = getPrimaryAction(tender);
  const [draftStatus, setDraftStatus] = useState(tender.status || "New");
  const [draftNotes, setDraftNotes] = useState(tender.notes || "");
  const bankName = getBankName(tender);
  const urgency = urgencyPill(tender.closing_at);
  const isNew = isTenderNew(tender);

  useEffect(() => {
    setDraftStatus(tender.status || "New");
    setDraftNotes(tender.notes || "");
  }, [tender]);

  return (
    <Stack spacing={2}>
      <Paper variant="outlined" sx={{ p: { xs: 2, md: 2.25 }, borderRadius: "10px" }}>
        <Stack direction={{ xs: "column", md: "row" }} spacing={2} justifyContent="space-between">
          <Stack direction="row" spacing={1.5} alignItems="flex-start">
            <BankBadge bankName={bankName} size={46} />
            <Box>
              <Typography variant="h6" sx={{ lineHeight: 1.2 }}>
                {tender.title}
              </Typography>
              <Typography variant="body2" color="text.secondary" sx={{ mt: 0.75 }}>
                {bankName} | {tender.organization}
              </Typography>
              <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap sx={{ mt: 1.25 }}>
                {isNew ? <Pill tone="accent">New</Pill> : null}
                <Pill tone={priorityTone(tender.priority)}>{tender.priority}</Pill>
                <Pill>{getProjectType(tender)}</Pill>
                <Pill tone="accent">{getTenderAsk(tender)}</Pill>
                <Pill tone={urgency.tone}>{urgency.label}</Pill>
              </Stack>
            </Box>
          </Stack>

          <Stack spacing={1.25} sx={{ minWidth: { md: 240 } }}>
            <Box className="detail-stat">
              <span>Publish</span>
              <strong>{formatDateTime(tender.published_at)}</strong>
            </Box>
            <Box className="detail-stat">
              <span>Deadline</span>
              <strong>{formatDateTime(tender.closing_at)}</strong>
            </Box>
            <Box className="detail-stat">
              <span>Commercials</span>
              <strong>
                EMD {formatAmount(tender.emd_amount)} | Fee {formatAmount(tender.tender_fee)}
              </strong>
            </Box>
          </Stack>
        </Stack>
      </Paper>

      <Paper variant="outlined" sx={{ p: { xs: 2, md: 2.25 }, borderRadius: "10px" }}>
        <Typography variant="subtitle1" sx={{ fontWeight: 800, mb: 1.25 }}>
          Tender Mirror
        </Typography>
        <div className="key-value-grid">
          <div className="key-value-card">
            <span>Executive summary</span>
            <strong>{tender.summary_business || "Summary pending."}</strong>
          </div>
          <div className="key-value-card">
            <span>PDF summary</span>
            <strong>{tender.pdf_summary || "No parsed PDF summary yet."}</strong>
          </div>
          <div className="key-value-card">
            <span>Eligibility</span>
            <strong>{tender.eligibility_summary || "Eligibility details pending."}</strong>
          </div>
          <div className="key-value-card">
            <span>Scope</span>
            <strong>{tender.scope_summary || "Scope details pending."}</strong>
          </div>
          <div className="key-value-card">
            <span>Why matched</span>
            <strong>{(tender.relevance_reasons || []).join(", ") || "No rationale captured."}</strong>
          </div>
          <div className="key-value-card">
            <span>Reference</span>
            <strong>{tender.tender_ref_no || tender.tender_external_id || "Not available"}</strong>
          </div>
          <div className="key-value-card">
            <span>Last Scraped</span>
            <strong>{formatDateTime(tender.last_scraped_at)}</strong>
          </div>
        </div>
      </Paper>

      <Paper variant="outlined" sx={{ p: { xs: 2, md: 2.25 }, borderRadius: "10px" }}>
        <Typography variant="subtitle1" sx={{ fontWeight: 800, mb: 1.25 }}>
          Tender Detail Extract
        </Typography>
        {detailSections.length ? (
          <div className="tender-sections">
            {detailSections.map((section) => (
              <div key={section.title} className="tender-section">
                <div className="tender-section-title">{section.title}</div>
                <table className="tender-section-table">
                  <tbody>
                    {(section.rows || []).map((row, rowIndex) => {
                      if (row.note) {
                        return (
                          <tr key={`${section.title}-note-${rowIndex}`}>
                            <td colSpan={4} className="section-note">
                              {row.note}
                            </td>
                          </tr>
                        );
                      }
                      const pairs = [...(row.pairs || []).slice(0, 2)];
                      while (pairs.length < 2) {
                        pairs.push({ label: "", value: "" });
                      }
                      return (
                        <tr key={`${section.title}-${rowIndex}`}>
                          <td className="section-label">{pairs[0].label}</td>
                          <td className="section-value">
                            <DetailValue pair={pairs[0]} />
                          </td>
                          <td className="section-label">{pairs[1].label}</td>
                          <td className="section-value">
                            <DetailValue pair={pairs[1]} />
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ))}
          </div>
        ) : (
          <Box className="empty-state">No structured tender detail is available for this record yet.</Box>
        )}
        {coverDetails.length ? (
          <div className="detail-list" style={{ marginTop: 16 }}>
            {coverDetails.map((cover) => (
              <div key={`${cover.cover_no}-${cover.cover_type}`} className="mini-card">
                <strong>{cover.cover_type}</strong>
                <div className="text-muted">
                  Cover {cover.cover_no} | {cover.document_type || "Document"}
                </div>
                <div className="text-muted">{cover.description}</div>
              </div>
            ))}
          </div>
        ) : null}
        <Stack direction={{ xs: "column", sm: "row" }} spacing={1} sx={{ mt: 2 }}>
          {onOpenDocuments ? (
            <Button variant="outlined" onClick={onOpenDocuments}>
              View Documents
            </Button>
          ) : null}
          {primaryAction ? (
            <Button variant="contained" href={primaryAction.href} target="_blank" rel="noreferrer">
              {primaryAction.label}
            </Button>
          ) : null}
          {tender.detail_url && tender.source_portal !== "CPPP Central Listing" ? (
            <Button variant="outlined" href={tender.detail_url} target="_blank" rel="noreferrer">
              Open Source Page
            </Button>
          ) : null}
          {tender.metadata?.printable_detail_url ? (
            <Button variant="text" href={tender.metadata.printable_detail_url} target="_blank" rel="noreferrer">
              Printable View
            </Button>
          ) : null}
        </Stack>
      </Paper>

      <Paper variant="outlined" sx={{ p: { xs: 2, md: 2.25 }, borderRadius: "10px" }}>
        <Typography variant="subtitle1" sx={{ fontWeight: 800, mb: 1.25 }}>
          Workflow
        </Typography>
        <div className="form-grid">
          <div className="field">
            <label>Status</label>
            <TextField select fullWidth size="small" value={draftStatus} onChange={(event) => setDraftStatus(event.target.value)}>
              {statuses.map((status) => (
                <MenuItem key={status} value={status}>
                  {status}
                </MenuItem>
              ))}
            </TextField>
          </div>
          <div className="field" style={{ gridColumn: "1 / -1" }}>
            <label>Notes</label>
            <TextField fullWidth multiline minRows={4} value={draftNotes} onChange={(event) => setDraftNotes(event.target.value)} />
          </div>
        </div>
        <Stack direction={{ xs: "column", sm: "row" }} spacing={1} sx={{ mt: 1.5 }}>
          <Button variant="contained" disabled={saving} onClick={() => onUpdateWorkflow(draftStatus, draftNotes)}>
            {saving ? "Saving..." : "Save Workflow"}
          </Button>
          <Button variant="outlined" disabled={saving} onClick={() => onToggleDigest?.(!tender.digest_selected)}>
            {tender.digest_selected ? "Remove From Digest" : "Add To Digest"}
          </Button>
        </Stack>
      </Paper>

      <Paper variant="outlined" sx={{ p: { xs: 2, md: 2.25 }, borderRadius: "10px" }}>
        <Typography variant="subtitle1" sx={{ fontWeight: 800, mb: 1.25 }}>
          Documents
        </Typography>
        {(tender.documents || []).length ? (
          <Stack spacing={1.25}>
            {tender.documents.map((document) => (
              <Paper key={document.id || `${document.name}-${document.download_url}`} variant="outlined" sx={{ p: 1.5, borderRadius: "8px" }}>
                <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} justifyContent="space-between">
                  <Box>
                    <Typography variant="subtitle2" sx={{ fontWeight: 800 }}>
                      {document.name}
                    </Typography>
                    <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap sx={{ mt: 0.75 }}>
                      <Pill>{document.document_type || "Document"}</Pill>
                      <Pill tone={document.parse_status === "parsed" ? "success" : document.parse_status === "failed" ? "danger" : "warning"}>
                        {titleCase(document.parse_status || "pending")}
                      </Pill>
                    </Stack>
                    <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                      {document.summary || "No document summary available yet."}
                    </Typography>
                  </Box>
                  <Box sx={{ flexShrink: 0 }}>
                    <Button
                      variant="outlined"
                      href={document.id ? `/api/documents/${document.id}/download` : document.download_url || document.source_url || "#"}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Download
                    </Button>
                  </Box>
                </Stack>
              </Paper>
            ))}
          </Stack>
        ) : (
          <Box className="empty-state">No documents stored for this tender.</Box>
        )}
      </Paper>
    </Stack>
  );
}

export function TenderDetailDialog({ open, tender, statuses, saving, onClose, onUpdateWorkflow, onToggleDigest, onOpenDocuments }) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      fullWidth
      maxWidth="lg"
      PaperProps={{ sx: { borderRadius: "18px", overflow: "hidden", border: "1px solid #DFD8CF", boxShadow: "0 28px 64px rgba(24, 24, 24, 0.18)" } }}
    >
      <DialogTitle sx={{ px: 3, py: 2.25, background: "linear-gradient(180deg, #FFF7F2 0%, #FFFFFF 100%)", borderBottom: "1px solid #E5DED6" }}>
        <Stack direction="row" justifyContent="space-between" alignItems="center" spacing={2}>
          <Box>
            <Typography variant="overline" sx={{ color: "primary.main", letterSpacing: "0.16em", fontWeight: 800 }}>
              Tender Detail
            </Typography>
            <Typography variant="h6" sx={{ mt: 0.5 }}>
              {tender?.title || "Tender"}
            </Typography>
          </Box>
          <IconButton onClick={onClose} sx={{ border: "1px solid rgba(208, 74, 2, 0.18)", bgcolor: "#FFF2E8", "&:hover": { bgcolor: "#FFE7D6" } }}>
            <CloseRounded />
          </IconButton>
        </Stack>
      </DialogTitle>
      <DialogContent dividers sx={{ p: 3, bgcolor: "#F6F3EF" }}>
        {tender ? (
          <TenderDetailPanel
            tender={tender}
            statuses={statuses}
            onUpdateWorkflow={onUpdateWorkflow}
            onToggleDigest={onToggleDigest}
            saving={saving}
            onOpenDocuments={onOpenDocuments}
          />
        ) : (
          <Box className="empty-state">Loading tender detail...</Box>
        )}
      </DialogContent>
    </Dialog>
  );
}

export function TenderDocumentDialog({ open, tender, onClose }) {
  const documents = tender?.documents || [];
  const parsedDocuments = documents.filter((item) => item.parse_status === "parsed");
  const documentInsights = parsedDocuments.filter((item) => item.summary).slice(0, 6);

  return (
    <Dialog
      open={open}
      onClose={onClose}
      fullWidth
      maxWidth="lg"
      PaperProps={{ sx: { borderRadius: "18px", overflow: "hidden", border: "1px solid #DFD8CF", boxShadow: "0 28px 64px rgba(24, 24, 24, 0.18)" } }}
    >
      <DialogTitle sx={{ px: 3, py: 2.25, background: "linear-gradient(180deg, #FFF7F2 0%, #FFFFFF 100%)", borderBottom: "1px solid #E5DED6" }}>
        <Stack direction="row" justifyContent="space-between" alignItems="center" spacing={2}>
          <Box>
            <Typography variant="overline" sx={{ color: "primary.main", letterSpacing: "0.16em", fontWeight: 800 }}>
              Tender Documents
            </Typography>
            <Typography variant="h6" sx={{ mt: 0.5 }}>
              {tender?.title || "Tender"}
            </Typography>
          </Box>
          <IconButton onClick={onClose} sx={{ border: "1px solid rgba(208, 74, 2, 0.18)", bgcolor: "#FFF2E8", "&:hover": { bgcolor: "#FFE7D6" } }}>
            <CloseRounded />
          </IconButton>
        </Stack>
      </DialogTitle>
      <DialogContent dividers sx={{ p: 3, bgcolor: "#F6F3EF" }}>
        {tender ? (
          <div className="grid-2">
            <div className="compact-stack">
              <div className="dialog-panel-head">
                <div>
                  <strong>Document Register</strong>
                  <div className="text-muted">Stored files, parse state, and summaries.</div>
                </div>
                <Pill tone={documents.length ? "accent" : ""}>{documents.length} docs</Pill>
              </div>
              {documents.length ? (
                <div className="doc-list">
                  {documents.map((document) => (
                    <div className="mini-card" key={document.id || `${document.name}-${document.download_url}`}>
                      <strong>{document.name}</strong>
                      <div className="pill-row">
                        <Pill>{document.document_type || "Document"}</Pill>
                        <Pill tone={document.parse_status === "parsed" ? "success" : document.parse_status === "failed" ? "danger" : "warning"}>
                          {titleCase(document.parse_status || "pending")}
                        </Pill>
                      </div>
                      <div className="text-muted">{document.summary || "No parsed summary available for this file yet."}</div>
                      {document.id ? (
                        <Button variant="outlined" href={`/api/documents/${document.id}/download`} target="_blank" rel="noreferrer" sx={{ justifySelf: "flex-start" }}>
                          Download
                        </Button>
                      ) : null}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="empty-state">No stored documents are available for this tender yet.</div>
              )}
            </div>

            <div className="compact-stack">
              <div className="dialog-panel-head">
                <div>
                  <strong>Document Insights</strong>
                  <div className="text-muted">Stored parsed summaries for quick review.</div>
                </div>
              </div>
              {documentInsights.length ? (
                <div className="doc-list">
                  {documentInsights.map((document) => (
                    <div className="mini-card" key={document.id || document.name}>
                      <strong>{document.name}</strong>
                      <div className="text-muted">{document.summary}</div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="summary-block">{tender?.pdf_summary || "No parsed summary is available yet."}</div>
              )}
            </div>
          </div>
        ) : (
          <Box className="empty-state">Loading tender documents...</Box>
        )}
      </DialogContent>
      <DialogActions sx={{ px: 3, py: 2, borderTop: "1px solid #E5DED6", bgcolor: "#FFFFFF" }}>
        <Button onClick={onClose}>Close</Button>
      </DialogActions>
    </Dialog>
  );
}
