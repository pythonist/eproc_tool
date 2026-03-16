import { startTransition, useDeferredValue, useEffect, useMemo, useState } from "react";
import { Alert, Box, CircularProgress, Snackbar } from "@mui/material";

import { api } from "./api";
import { TenderDetailDialog, TenderDocumentDialog, Topbar } from "./components";
import { ALL_BANKS_VALUE } from "./constants";
import { useToast } from "./hooks/useToast";
import { DashboardScreen } from "./screens/DashboardScreen";
import { LogsScreen } from "./screens/LogsScreen";
import { MailCenterScreen } from "./screens/MailCenterScreen";
import { PdfScreen } from "./screens/PdfScreen";
import { RecipientsScreen } from "./screens/RecipientsScreen";
import { ScrapeCenterScreen } from "./screens/ScrapeCenterScreen";
import { SchedulerScreen } from "./screens/SchedulerScreen";
import { SettingsScreen } from "./screens/SettingsScreen";
import { TenderDatabaseScreen } from "./screens/TenderDatabaseScreen";
import { TendersScreen } from "./screens/TendersScreen";
import { WatchlistsScreen } from "./screens/WatchlistsScreen";
import { bankOptionsFromCatalog, getBankName, linesToText, stringToLines } from "./utils";

const DEFAULT_RECIPIENT_FORM = {
  id: null,
  name: "",
  email: "",
  group_name: "Default",
  provider: "gmail",
  active: true,
};

const DEFAULT_WATCHLIST_FORM = {
  id: null,
  name: "",
  keywordsText: "",
  orgKeywordsText: "",
  strategicKeywordsText: "",
  min_score: 60,
  recipientEmailsText: "",
  active: true,
};

function scopedBankNames(activeBankName, selectedBankNames = []) {
  if (activeBankName && activeBankName !== ALL_BANKS_VALUE) {
    return [activeBankName];
  }
  return selectedBankNames;
}

export default function App() {
  const [activeTab, setActiveTab] = useState("dashboard");
  const [activeBankName, setActiveBankName] = useState(ALL_BANKS_VALUE);
  const [bootstrap, setBootstrap] = useState(null);
  const [tenders, setTenders] = useState([]);
  const [databaseState, setDatabaseState] = useState({ items: [], total: 0, page: 1, page_size: 75, total_pages: 1 });
  const [selectedTenderId, setSelectedTenderId] = useState(null);
  const [selectedTender, setSelectedTender] = useState(null);
  const [detailModalOpen, setDetailModalOpen] = useState(false);
  const [documentModalOpen, setDocumentModalOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [databaseLoading, setDatabaseLoading] = useState(false);
  const [workflowSaving, setWorkflowSaving] = useState(false);
  const [search, setSearch] = useState("");
  const [filters, setFilters] = useState({
    priority: "All",
    status: "All",
    watchlist: "All",
    documentState: "All",
    updatedOnly: false,
  });
  const [databaseFilters, setDatabaseFilters] = useState({
    source: "All",
    scope: "All",
    priority: "All",
    status: "All",
    documentState: "All",
    opportunityType: "All",
    keyword: "",
    pageSize: 75,
  });
  const [databasePage, setDatabasePage] = useState(1);
  const [settingsForm, setSettingsForm] = useState(null);
  const [scheduleForm, setScheduleForm] = useState(null);
  const [manualSendAfterRun, setManualSendAfterRun] = useState(false);
  const [dispatchPreview, setDispatchPreview] = useState(null);
  const [dispatchPreviewLoading, setDispatchPreviewLoading] = useState(false);
  const [recipientForm, setRecipientForm] = useState(DEFAULT_RECIPIENT_FORM);
  const [watchlistForm, setWatchlistForm] = useState(DEFAULT_WATCHLIST_FORM);
  const deferredSearch = useDeferredValue(search);
  const { toast, show } = useToast();

  const loadAll = async ({ keepSelection = true } = {}) => {
    try {
      const [bootstrapData, tenderData] = await Promise.all([api.bootstrap(), api.tenders()]);
      setBootstrap(bootstrapData);
      setTenders(tenderData.items || []);
      setSettingsForm({
        ...bootstrapData.settings,
        bank_keywords_text: linesToText(bootstrapData.settings.bank_keywords),
        bank_org_keywords_text: linesToText(bootstrapData.settings.bank_org_keywords),
        strategic_keywords_text: linesToText(bootstrapData.settings.strategic_keywords),
      });
      setScheduleForm(bootstrapData.schedule);

      if (!keepSelection || !selectedTenderId) {
        setSelectedTenderId((tenderData.items || [])[0]?.id || null);
      }
    } catch (error) {
      show(error.message);
    } finally {
      setLoading(false);
    }
  };

  const loadDatabasePage = async () => {
    setDatabaseLoading(true);
    try {
      const payload = await api.databaseTenders({
        page: databasePage,
        page_size: databaseFilters.pageSize,
        search: deferredSearch,
        source: databaseFilters.source,
        scope: databaseFilters.scope,
        bank_name: activeBankName === ALL_BANKS_VALUE ? "" : activeBankName,
        priority: databaseFilters.priority,
        status: databaseFilters.status,
        document_state: databaseFilters.documentState,
        opportunity_type: databaseFilters.opportunityType,
        keyword: databaseFilters.keyword,
      });
      setDatabaseState(payload);
    } catch (error) {
      show(error.message);
    } finally {
      setDatabaseLoading(false);
    }
  };

  useEffect(() => {
    loadAll({ keepSelection: false });
  }, []);

  useEffect(() => {
    loadAll();
  }, [activeTab]);

  useEffect(() => {
    if (!selectedTenderId) {
      setSelectedTender(null);
      return;
    }
    api
      .tender(selectedTenderId)
      .then((payload) => setSelectedTender(payload))
      .catch((error) => show(error.message));
  }, [selectedTenderId]);

  useEffect(() => {
    if (!bootstrap?.scrape_state?.running) {
      return undefined;
    }
    const timer = window.setInterval(() => loadAll(), 12000);
    return () => window.clearInterval(timer);
  }, [bootstrap?.scrape_state?.running]);

  const bankOptions = useMemo(() => bankOptionsFromCatalog(bootstrap?.bank_catalog || []), [bootstrap?.bank_catalog]);
  useEffect(() => {
    if (bankOptions.some((option) => option.value === activeBankName)) {
      return;
    }
    setActiveBankName(ALL_BANKS_VALUE);
  }, [activeBankName, bankOptions]);

  const watchlistOptions = bootstrap?.watchlists?.map((item) => item.name) || [];
  const activeStatuses = bootstrap?.settings?.status_options || ["New", "Reviewed", "Interested", "Not Relevant", "Submitted", "Archived"];
  const bankMappedTenders = useMemo(() => tenders.filter((tender) => tender?.metadata?.bank_name), [tenders]);
  const databaseItems = databaseState.items || [];

  const filteredTenders = useMemo(() => {
    const term = deferredSearch.trim().toLowerCase();
    return bankMappedTenders.filter((tender) => {
      if (activeBankName !== ALL_BANKS_VALUE && getBankName(tender) !== activeBankName) {
        return false;
      }
      if (filters.priority !== "All" && tender.priority !== filters.priority) {
        return false;
      }
      if (filters.status !== "All" && tender.status !== filters.status) {
        return false;
      }
      if (filters.watchlist !== "All" && !(tender.matched_watchlists || []).includes(filters.watchlist)) {
        return false;
      }
      if (filters.documentState === "Parsed PDFs" && !(tender.parsed_document_count > 0)) {
        return false;
      }
      if (filters.documentState === "Downloaded Only" && !(tender.document_count > 0)) {
        return false;
      }
      if (filters.documentState === "Needs PDF Review" && (tender.parsed_document_count > 0 || tender.document_status === "linked")) {
        return false;
      }
      if (filters.updatedOnly && !tender.is_updated) {
        return false;
      }
      if (!term) {
        return true;
      }
      return [
        tender.title,
        getBankName(tender),
        tender.organization,
        tender.tender_ref_no,
        tender.summary_short,
        tender.summary_business,
        (tender.matched_watchlists || []).join(" "),
      ]
        .join(" ")
        .toLowerCase()
        .includes(term);
    });
  }, [activeBankName, bankMappedTenders, deferredSearch, filters]);

  useEffect(() => {
    setDatabasePage(1);
  }, [
    activeBankName,
    deferredSearch,
    activeTab,
    databaseFilters.source,
    databaseFilters.scope,
    databaseFilters.priority,
    databaseFilters.status,
    databaseFilters.documentState,
    databaseFilters.opportunityType,
    databaseFilters.keyword,
    databaseFilters.pageSize,
  ]);

  useEffect(() => {
    if (activeTab !== "database") {
      return;
    }
    loadDatabasePage();
  }, [
    activeTab,
    activeBankName,
    databaseFilters.documentState,
    databaseFilters.keyword,
    databaseFilters.opportunityType,
    databaseFilters.pageSize,
    databaseFilters.priority,
    databaseFilters.scope,
    databaseFilters.source,
    databaseFilters.status,
    databasePage,
    deferredSearch,
  ]);

  useEffect(() => {
    const currentItems = activeTab === "database" ? databaseItems : filteredTenders;
    if (!currentItems.length) {
      setSelectedTenderId(null);
      return;
    }
    if (!currentItems.some((item) => item.id === selectedTenderId)) {
      setSelectedTenderId(currentItems[0].id);
    }
  }, [activeTab, databaseItems, filteredTenders, selectedTenderId]);

  const digestBankNames = scopedBankNames(activeBankName, settingsForm?.selected_bank_names || []);
  const digestScopeTenders = useMemo(() => {
    const activeItems = bankMappedTenders.filter((item) => item.status !== "Archived");
    const bankScopedItems = !digestBankNames.length
      ? activeItems
      : activeItems.filter((item) => new Set(digestBankNames).has(getBankName(item)));
    const shortlisted = bankScopedItems.filter((item) => item.digest_selected);
    return shortlisted.length ? shortlisted : bankScopedItems;
  }, [bankMappedTenders, digestBankNames]);
  const digestScopeKey = useMemo(() => digestBankNames.join("|"), [digestBankNames]);

  const loadDispatchPreview = async (selectedBankNames = digestBankNames) => {
    setDispatchPreviewLoading(true);
    try {
      const preview = await api.getDispatchPreview({ selected_bank_names: selectedBankNames });
      setDispatchPreview(preview);
    } catch (error) {
      show(error.message);
    } finally {
      setDispatchPreviewLoading(false);
    }
  };

  useEffect(() => {
    if (activeTab !== "mail") {
      return;
    }
    loadDispatchPreview(digestBankNames);
  }, [activeTab, digestScopeKey, tenders, scheduleForm?.attach_documents]);

  const bankScopeLabel = useMemo(() => {
    if (activeBankName !== ALL_BANKS_VALUE) {
      return activeBankName;
    }
    if ((settingsForm?.selected_bank_names || []).length) {
      return `${settingsForm.selected_bank_names.length} scheduled banks`;
    }
    return "All Indian banks";
  }, [activeBankName, settingsForm?.selected_bank_names]);

  const previewUrl = bootstrap?.scrape_state?.preview_updated_at ? `/api/scrape/preview?ts=${bootstrap.scrape_state.preview_updated_at}` : null;
  const digestWorkbookUrl = useMemo(() => api.digestWorkbookUrl(digestBankNames), [digestBankNames]);

  const handleOpenTender = (tenderId) => {
    if (selectedTenderId !== tenderId) {
      setSelectedTender(null);
    }
    setSelectedTenderId(tenderId);
    setDetailModalOpen(true);
  };

  const handleCloseTenderDialog = () => {
    setDetailModalOpen(false);
    setDocumentModalOpen(false);
  };
  const handleOpenDocumentDialog = () => setDocumentModalOpen(true);
  const handleCloseDocumentDialog = () => setDocumentModalOpen(false);

  const handleRunScrape = async (mode, { resetCheckpoint = false, browserVisible = null, sendEmailAfter = manualSendAfterRun } = {}) => {
    setBusy(true);
    try {
      const payload = {
        mode,
        reset_checkpoint: resetCheckpoint,
        browser_visible: browserVisible,
        selected_bank_names: activeBankName === ALL_BANKS_VALUE ? [] : [activeBankName],
        send_email_after: !!sendEmailAfter,
      };
      await api.runScrape(payload);
      if (mode === "central-batch") {
        show(
          `Quick central refresh started${browserVisible ? " with a visible Selenium browser." : "."} It will scan the CPPP central listing from page 1, stop after stale known pages, and then refresh bank detail coverage for ${activeBankName === ALL_BANKS_VALUE ? bankScopeLabel : activeBankName}.${sendEmailAfter ? " A notification digest will be attempted after the run completes." : ""}`
        );
      } else if (mode === "central-full") {
        show(`Full central rescan started${browserVisible ? " with a visible Selenium browser." : "."} It will scan every available CPPP page before refreshing bank detail coverage for ${activeBankName === ALL_BANKS_VALUE ? bankScopeLabel : activeBankName}.${sendEmailAfter ? " A notification digest will be attempted after the run completes." : ""}`);
      } else {
        show(`Bank detail refresh started for ${activeBankName === ALL_BANKS_VALUE ? "all configured banks" : activeBankName}.${sendEmailAfter ? " A notification digest will be attempted after the run completes." : ""}`);
      }
      await loadAll();
    } catch (error) {
      show(error.message);
    } finally {
      setBusy(false);
    }
  };

  const handleSendDigest = async () => {
    setBusy(true);
    try {
      await api.sendDigest({
        include_attachments: scheduleForm?.attach_documents,
        selected_bank_names: digestBankNames,
      });
      show("Notification email sent.");
      await loadAll();
    } catch (error) {
      show(error.message);
    } finally {
      setBusy(false);
    }
  };

  const handleClearDigestShortlist = async () => {
    setBusy(true);
    try {
      await api.saveSettings({ digest_selected_uids: [] });
      show("Digest shortlist cleared. Automatic dispatch rules are active again.");
      await loadAll();
      if (activeTab === "database") {
        await loadDatabasePage();
      }
    } catch (error) {
      show(error.message);
    } finally {
      setBusy(false);
    }
  };

  const handleWorkflowSave = async (status, notes) => {
    if (!selectedTenderId) {
      return;
    }
    setWorkflowSaving(true);
    try {
      const updated = await api.updateTender(selectedTenderId, { status, notes });
      setSelectedTender(updated);
      show("Tender workflow updated.");
      await loadAll();
      if (activeTab === "database") {
        await loadDatabasePage();
      }
    } catch (error) {
      show(error.message);
    } finally {
      setWorkflowSaving(false);
    }
  };

  const handleDigestToggle = async (selected) => {
    if (!selectedTenderId) {
      return;
    }
    setWorkflowSaving(true);
    try {
      const updated = await api.updateTender(selectedTenderId, { digest_selected: selected });
      setSelectedTender(updated);
      show(selected ? "Tender added to the digest shortlist." : "Tender removed from the digest shortlist.");
      await loadAll();
      if (activeTab === "database") {
        await loadDatabasePage();
      }
    } catch (error) {
      show(error.message);
    } finally {
      setWorkflowSaving(false);
    }
  };

  const handleSettingsSave = async () => {
    setBusy(true);
    try {
      await api.saveSettings({
        lookback_days: Number(settingsForm.lookback_days),
        max_pages: Number(settingsForm.max_pages),
        minimum_relevance_score: Number(settingsForm.minimum_relevance_score),
        pre_filter_score: Number(settingsForm.pre_filter_score),
        central_batch_size: Number(settingsForm.central_batch_size),
        central_browser_visible: !!settingsForm.central_browser_visible,
        bank_keywords: stringToLines(settingsForm.bank_keywords_text || ""),
        bank_org_keywords: stringToLines(settingsForm.bank_org_keywords_text || ""),
        strategic_keywords: stringToLines(settingsForm.strategic_keywords_text || ""),
        custom_bank_catalog: settingsForm.custom_bank_catalog || [],
        mail_provider: settingsForm.mail_provider || "gmail",
        sender_email: settingsForm.sender_email,
        smtp_host: (settingsForm.smtp_host || "").trim(),
        smtp_port: Number(settingsForm.smtp_port) || 587,
        summary_provider: settingsForm.summary_provider || "extractive",
        ollama_base_url: (settingsForm.ollama_base_url || "").trim(),
        ollama_model: (settingsForm.ollama_model || "").trim(),
        selected_bank_names: settingsForm.selected_bank_names || [],
      });
      show("Settings saved.");
      await loadAll();
    } catch (error) {
      show(error.message);
    } finally {
      setBusy(false);
    }
  };

  const handleScheduleSave = async () => {
    setBusy(true);
    try {
      await api.saveSchedule(scheduleForm);
      show("Schedule saved.");
      await loadAll();
    } catch (error) {
      show(error.message);
    } finally {
      setBusy(false);
    }
  };

  const handleRecipientSave = async () => {
    setBusy(true);
    try {
      await api.saveRecipient(recipientForm);
      setRecipientForm(DEFAULT_RECIPIENT_FORM);
      show("Recipient saved.");
      await loadAll();
    } catch (error) {
      show(error.message);
    } finally {
      setBusy(false);
    }
  };

  const handleRecipientDelete = async (recipientId) => {
    setBusy(true);
    try {
      await api.deleteRecipient(recipientId);
      if (recipientForm.id === recipientId) {
        setRecipientForm(DEFAULT_RECIPIENT_FORM);
      }
      show("Recipient deleted.");
      await loadAll();
    } catch (error) {
      show(error.message);
    } finally {
      setBusy(false);
    }
  };

  const handleWatchlistSave = async () => {
    setBusy(true);
    try {
      await api.saveWatchlist({
        id: watchlistForm.id,
        name: watchlistForm.name,
        keywords: stringToLines(watchlistForm.keywordsText || ""),
        org_keywords: stringToLines(watchlistForm.orgKeywordsText || ""),
        strategic_keywords: stringToLines(watchlistForm.strategicKeywordsText || ""),
        min_score: Number(watchlistForm.min_score),
        recipient_emails: stringToLines(watchlistForm.recipientEmailsText || ""),
        active: watchlistForm.active,
      });
      setWatchlistForm(DEFAULT_WATCHLIST_FORM);
      show("Watchlist saved.");
      await loadAll();
    } catch (error) {
      show(error.message);
    } finally {
      setBusy(false);
    }
  };

  const handleWatchlistDelete = async (watchlistId) => {
    setBusy(true);
    try {
      await api.deleteWatchlist(watchlistId);
      if (watchlistForm.id === watchlistId) {
        setWatchlistForm(DEFAULT_WATCHLIST_FORM);
      }
      show("Watchlist deleted.");
      await loadAll();
    } catch (error) {
      show(error.message);
    } finally {
      setBusy(false);
    }
  };

  const renderPage = () => {
    if (activeTab === "dashboard") {
      return (
        <DashboardScreen
          bootstrap={bootstrap}
          tenders={filteredTenders}
          selectedTenderId={selectedTenderId}
          onSelectTender={handleOpenTender}
          bankScopeLabel={bankScopeLabel}
        />
      );
    }
    if (activeTab === "scrape") {
      return (
        <ScrapeCenterScreen
          latestRun={bootstrap?.latest_run}
          bankScopeLabel={bankScopeLabel}
          scrapeState={bootstrap?.scrape_state}
          databaseOverview={bootstrap?.database_overview}
          settings={settingsForm}
          busy={busy}
          sendEmailAfterRun={manualSendAfterRun}
          onToggleSendEmailAfterRun={setManualSendAfterRun}
          mailStatus={bootstrap?.mail_status}
          onRunCentralScrape={() => handleRunScrape("central-batch")}
          onRunCentralScrapeLive={() => handleRunScrape("central-batch", { browserVisible: true })}
          onRunFullCentralScrape={() => handleRunScrape("central-full", { resetCheckpoint: true })}
          onRunFullCentralScrapeLive={() => handleRunScrape("central-full", { resetCheckpoint: true, browserVisible: true })}
          onRunBankEnrichment={() => handleRunScrape("bank-enrichment")}
          previewUrl={previewUrl}
        />
      );
    }
    if (activeTab === "database") {
      return (
        <TenderDatabaseScreen
          tenders={databaseItems}
          filters={databaseFilters}
          setFilters={setDatabaseFilters}
          activeBankName={activeBankName}
          bankOptions={bankOptions}
          onBankChange={(value) => startTransition(() => setActiveBankName(value))}
          page={databaseState.page || databasePage}
          setPage={setDatabasePage}
          total={databaseState.total || 0}
          totalPages={databaseState.total_pages || 1}
          loading={databaseLoading}
          selectedTenderId={selectedTenderId}
          onSelectTender={handleOpenTender}
          statuses={activeStatuses}
          databaseOverview={bootstrap?.database_overview}
          search={search}
          setSearch={setSearch}
        />
      );
    }
    if (activeTab === "tenders") {
      return (
        <TendersScreen
          tenders={filteredTenders}
          filters={filters}
          setFilters={setFilters}
          activeBankName={activeBankName}
          bankOptions={bankOptions}
          onBankChange={(value) => startTransition(() => setActiveBankName(value))}
          watchlistOptions={watchlistOptions}
          selectedTenderId={selectedTenderId}
          onSelectTender={handleOpenTender}
          bankScopeLabel={bankScopeLabel}
        />
      );
    }
    if (activeTab === "pdf") {
      return <PdfScreen selectedTender={selectedTender} />;
    }
    if (activeTab === "watchlists") {
      return (
        <WatchlistsScreen
          watchlists={bootstrap?.watchlists || []}
          tenders={bankMappedTenders}
          watchlistForm={watchlistForm}
          setWatchlistForm={setWatchlistForm}
          busy={busy}
          onSave={handleWatchlistSave}
          onDelete={handleWatchlistDelete}
        />
      );
    }
    if (activeTab === "scheduler") {
      return (
        <SchedulerScreen
          scheduleForm={scheduleForm}
          setScheduleForm={setScheduleForm}
          busy={busy}
          onSave={handleScheduleSave}
          onSendDigest={handleSendDigest}
          settings={settingsForm}
          mailStatus={bootstrap?.mail_status}
        />
      );
    }
    if (activeTab === "mail") {
      return (
        <MailCenterScreen
          tenders={dispatchPreview?.items || digestScopeTenders}
          recipients={bootstrap?.recipients || []}
          includeAttachments={!!scheduleForm?.attach_documents}
          bankScopeLabel={bankScopeLabel}
          busy={busy}
          onSendDigest={handleSendDigest}
          onClearDigestShortlist={handleClearDigestShortlist}
          shortlistMode={Boolean(bootstrap?.database_overview?.digest_shortlist)}
          mailStatus={bootstrap?.mail_status}
          exportWorkbookUrl={digestWorkbookUrl}
          dispatchPreview={dispatchPreview}
          loading={dispatchPreviewLoading}
        />
      );
    }
    if (activeTab === "recipients") {
      return (
        <RecipientsScreen
          recipients={bootstrap?.recipients || []}
          recipientForm={recipientForm}
          setRecipientForm={setRecipientForm}
          busy={busy}
          onSave={handleRecipientSave}
          onDelete={handleRecipientDelete}
        />
      );
    }
    if (activeTab === "logs") {
      return <LogsScreen recentRuns={bootstrap?.recent_runs || []} emailLogs={bootstrap?.email_logs || []} logs={bootstrap?.logs || []} />;
    }
    return (
      <SettingsScreen
        settingsForm={settingsForm}
        setSettingsForm={setSettingsForm}
        bankCatalog={bootstrap?.bank_catalog || []}
        busy={busy}
        onSave={handleSettingsSave}
      />
    );
  };

  if (loading || !bootstrap || !settingsForm || !scheduleForm) {
    return (
      <Box className="boot-shell">
        <CircularProgress size={40} thickness={4.2} />
        <Box className="empty-state">Loading PwC E-Procurement...</Box>
      </Box>
    );
  }

  return (
    <div className="app-shell">
      <div className="workspace">
        <Topbar
          activeTab={activeTab}
          onTabChange={(tab) => startTransition(() => setActiveTab(tab))}
          search={search}
          onSearch={setSearch}
          activeBankName={activeBankName}
          bankOptions={bankOptions}
          onBankChange={(value) => startTransition(() => setActiveBankName(value))}
          scrapeState={bootstrap.scrape_state}
          latestRun={bootstrap.latest_run}
          schedule={bootstrap.schedule}
        />
        <div className="content-shell">
          {renderPage()}
        </div>
        <TenderDetailDialog
          open={detailModalOpen}
          tender={selectedTender}
          statuses={activeStatuses}
          saving={workflowSaving}
          onClose={handleCloseTenderDialog}
          onUpdateWorkflow={handleWorkflowSave}
          onToggleDigest={handleDigestToggle}
          onOpenDocuments={handleOpenDocumentDialog}
        />
        <TenderDocumentDialog open={documentModalOpen} tender={selectedTender} onClose={handleCloseDocumentDialog} />
      </div>
      <Snackbar open={!!toast} autoHideDuration={4200} onClose={() => show("")} anchorOrigin={{ vertical: "bottom", horizontal: "right" }}>
        <Alert severity="info" variant="filled" onClose={() => show("")} sx={{ width: "100%" }}>
          {toast}
        </Alert>
      </Snackbar>
    </div>
  );
}
