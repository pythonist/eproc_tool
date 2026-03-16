from __future__ import annotations

from pydantic import BaseModel, Field


class BankCatalogEntry(BaseModel):
    name: str
    group: str = "Custom Bank"
    aliases: list[str] = Field(default_factory=list)


class SettingsUpdate(BaseModel):
    lookback_days: int | None = None
    max_pages: int | None = None
    minimum_relevance_score: int | None = None
    pre_filter_score: int | None = None
    central_batch_size: int | None = None
    central_next_page: int | None = None
    central_total_pages: int | None = None
    central_total_tenders: int | None = None
    central_browser_visible: bool | None = None
    opportunity_focus: str | None = None
    bank_keywords: list[str] | None = None
    bank_org_keywords: list[str] | None = None
    strategic_keywords: list[str] | None = None
    consulting_include_keywords: list[str] | None = None
    consulting_exclude_keywords: list[str] | None = None
    attach_excel_to_email: bool | None = None
    attach_documents_to_email: bool | None = None
    max_email_attachments: int | None = None
    max_email_attachment_mb: int | None = None
    max_single_email_attachment_mb: int | None = None
    send_empty_digest: bool | None = None
    mail_provider: str | None = None
    sender_email: str | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None
    summary_provider: str | None = None
    ollama_base_url: str | None = None
    ollama_model: str | None = None
    dashboard_url: str | None = None
    selected_bank_names: list[str] | None = None
    custom_bank_catalog: list[BankCatalogEntry] | None = None
    digest_selected_uids: list[str] | None = None


class ScheduleUpdate(BaseModel):
    enabled: bool | None = None
    run_time: str | None = None
    frequency: str | None = None
    mode: str | None = None
    auto_send: bool | None = None
    attach_documents: bool | None = None


class RecipientPayload(BaseModel):
    id: int | None = None
    name: str
    email: str
    group_name: str = "Default"
    provider: str = "gmail"
    active: bool = True


class WatchlistPayload(BaseModel):
    id: int | None = None
    name: str
    keywords: list[str] = Field(default_factory=list)
    org_keywords: list[str] = Field(default_factory=list)
    strategic_keywords: list[str] = Field(default_factory=list)
    min_score: int = 60
    recipient_emails: list[str] = Field(default_factory=list)
    active: bool = True


class TenderWorkflowUpdate(BaseModel):
    status: str | None = None
    notes: str | None = None
    digest_selected: bool | None = None


class DigestRequest(BaseModel):
    recipient_ids: list[int] | None = None
    include_attachments: bool | None = None
    selected_bank_names: list[str] | None = None
    skip_unchanged: bool | None = None


class ScrapeRequest(BaseModel):
    selected_bank_names: list[str] | None = None
    send_email_after: bool | None = None
    mode: str | None = None
    reset_checkpoint: bool | None = None
    browser_visible: bool | None = None
