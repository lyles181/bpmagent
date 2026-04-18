from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, ConfigDict


TaskStatus = Literal["draft", "todo", "in_progress", "blocked", "done", "ignored"]
Priority = Literal["low", "medium", "high", "critical", "unknown"]


class ProjectCreate(BaseModel):
    name: str
    description: str | None = None


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None = None
    created_at: datetime


class EvidenceRef(BaseModel):
    source_item_id: str
    locator: str
    quote: str | None = None


class SourceItemCreate(BaseModel):
    source_type: str
    author: str | None = None
    content: str
    source_url: str | None = None
    external_source_id: str | None = None


class SourceItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    source_type: str
    author: str | None = None
    content: str
    source_url: str | None = None
    external_source_id: str | None = None
    processing_status: str
    created_at: datetime
    updated_at: datetime


class ExtractionJobRequest(BaseModel):
    source_item_ids: list[str] = Field(default_factory=list)
    force_reprocess: bool = False


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    job_type: str
    status: str
    source_item_ids: list[str]
    result_payload: dict[str, Any]
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class ActionItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    source_item_id: str
    title: str
    owner: str | None = None
    owner_open_id: str | None = None
    due_at: datetime | None = None
    priority: Priority
    status: TaskStatus
    confidence: float
    owner_confidence: float
    due_confidence: float
    action_intent_confidence: float
    dependency_ids: list[str]
    dependency_titles: list[str]
    evidence_refs: list[EvidenceRef]
    sync_status: str
    sync_system: str | None = None
    external_id: str | None = None
    last_synced_at: datetime | None = None
    needs_review: bool
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class ActionItemConfirmRequest(BaseModel):
    action: Literal["confirm", "ignore"] = "confirm"
    title: str | None = None
    owner: str | None = None
    owner_open_id: str | None = None
    due_at: datetime | None = None
    priority: Priority | None = None
    status: Literal["todo", "in_progress", "blocked", "done"] = "todo"
    dependency_ids: list[str] | None = None
    dependency_titles: list[str] | None = None
    notes: str | None = None


class DecisionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    source_item_id: str
    summary: str
    evidence_refs: list[EvidenceRef]
    created_at: datetime


class SyncRequest(BaseModel):
    task_ids: list[str] = Field(default_factory=list)
    force: bool = False


class SyncRecordRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: str
    project_id: str
    target: str
    external_id: str | None = None
    sync_status: str
    error_message: str | None = None
    payload: dict[str, Any]
    last_synced_at: datetime


class DashboardStats(BaseModel):
    total_tasks: int
    pending_confirmation: int
    overdue_count: int
    blocker_count: int
    synced_count: int
    failed_sync_count: int


class ReportBullet(BaseModel):
    text: str
    citations: list[str] = Field(default_factory=list)


class WeeklyDigestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    summary: str
    done: list[ReportBullet]
    in_progress: list[ReportBullet]
    blockers: list[ReportBullet]
    next_actions: list[ReportBullet]
    risk_tips: list[ReportBullet]
    citations: list[str]
    pushed_to_lark: bool
    created_at: datetime


class WeeklyReportRequest(BaseModel):
    pass


class WeeklyPushRequest(BaseModel):
    report_id: str | None = None


class DashboardResponse(BaseModel):
    project: ProjectRead
    stats: DashboardStats
    overdue_tasks: list[ActionItemRead]
    blocker_tasks: list[ActionItemRead]
    recent_tasks: list[ActionItemRead]
    latest_report: WeeklyDigestRead | None = None


class ModelSettingsRead(BaseModel):
    active_provider: str
    active_model_name: str
    active_api_base: str
    active_api_key_masked: str
    backup_provider: str
    backup_model_name: str
    backup_api_base: str
    backup_api_key_masked: str
    updated_at: datetime


class ModelSettingsUpdate(BaseModel):
    active_provider: str
    active_model_name: str
    active_api_base: str
    active_api_key: str | None = None
    backup_provider: str
    backup_model_name: str
    backup_api_base: str
    backup_api_key: str | None = None


class LarkWebhookEnvelope(BaseModel):
    challenge: str | None = None
    token: str | None = None
    header: dict[str, Any] | None = None
    event: dict[str, Any] | None = None
