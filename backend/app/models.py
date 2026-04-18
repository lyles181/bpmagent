from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Column, JSON, Text
from sqlmodel import Field, SQLModel


def json_column(default_factory):
    return Field(default_factory=default_factory, sa_column=Column(JSON))


class Project(SQLModel, table=True):
    id: str = Field(primary_key=True, max_length=64)
    name: str = Field(max_length=128)
    description: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime


class SourceItem(SQLModel, table=True):
    id: str = Field(primary_key=True, max_length=64)
    project_id: str = Field(index=True, max_length=64)
    source_type: str = Field(max_length=64)
    author: str | None = Field(default=None, max_length=128)
    content: str = Field(sa_column=Column(Text))
    source_url: str | None = Field(default=None, sa_column=Column(Text))
    external_source_id: str | None = Field(default=None, index=True, max_length=255)
    processing_status: str = Field(default="new", max_length=32)
    created_at: datetime
    updated_at: datetime


class ActionItem(SQLModel, table=True):
    id: str = Field(primary_key=True, max_length=64)
    project_id: str = Field(index=True, max_length=64)
    source_item_id: str = Field(index=True, max_length=64)
    title: str = Field(max_length=500)
    canonical_title: str = Field(index=True, max_length=500)
    owner: str | None = Field(default=None, max_length=128)
    owner_open_id: str | None = Field(default=None, max_length=128)
    due_at: datetime | None = Field(default=None)
    priority: str = Field(default="medium", max_length=32)
    status: str = Field(default="draft", max_length=32)
    confidence: float = Field(default=0.0)
    owner_confidence: float = Field(default=0.0)
    due_confidence: float = Field(default=0.0)
    action_intent_confidence: float = Field(default=0.0)
    dependency_ids: list[str] = json_column(list)
    dependency_titles: list[str] = json_column(list)
    evidence_refs: list[dict[str, Any]] = json_column(list)
    sync_status: str = Field(default="pending", max_length=32)
    sync_system: str | None = Field(default=None, max_length=64)
    external_id: str | None = Field(default=None, max_length=255)
    last_synced_at: datetime | None = Field(default=None)
    needs_review: bool = Field(default=False)
    notes: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime
    updated_at: datetime


class DecisionItem(SQLModel, table=True):
    id: str = Field(primary_key=True, max_length=64)
    project_id: str = Field(index=True, max_length=64)
    source_item_id: str = Field(index=True, max_length=64)
    summary: str = Field(sa_column=Column(Text))
    evidence_refs: list[dict[str, Any]] = json_column(list)
    created_at: datetime


class SyncRecord(SQLModel, table=True):
    id: str = Field(primary_key=True, max_length=64)
    task_id: str = Field(index=True, max_length=64)
    project_id: str = Field(index=True, max_length=64)
    target: str = Field(default="lark_todo", max_length=64)
    external_id: str | None = Field(default=None, max_length=255)
    sync_status: str = Field(default="pending", max_length=32)
    error_message: str | None = Field(default=None, sa_column=Column(Text))
    payload: dict[str, Any] = json_column(dict)
    last_synced_at: datetime


class WeeklyDigestRecord(SQLModel, table=True):
    id: str = Field(primary_key=True, max_length=64)
    project_id: str = Field(index=True, max_length=64)
    summary: str = Field(sa_column=Column(Text))
    done: list[dict[str, Any]] = json_column(list)
    in_progress: list[dict[str, Any]] = json_column(list)
    blockers: list[dict[str, Any]] = json_column(list)
    next_actions: list[dict[str, Any]] = json_column(list)
    risk_tips: list[dict[str, Any]] = json_column(list)
    citations: list[str] = json_column(list)
    pushed_to_lark: bool = Field(default=False)
    created_at: datetime


class JobRun(SQLModel, table=True):
    id: str = Field(primary_key=True, max_length=64)
    project_id: str = Field(index=True, max_length=64)
    job_type: str = Field(max_length=64)
    status: str = Field(default="queued", max_length=32)
    source_item_ids: list[str] = json_column(list)
    result_payload: dict[str, Any] = json_column(dict)
    error_message: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime
    updated_at: datetime


class ModelSetting(SQLModel, table=True):
    id: str = Field(primary_key=True, max_length=64)
    active_provider: str = Field(default="qwen", max_length=32)
    active_model_name: str = Field(default="qwen-plus", max_length=128)
    active_api_base: str = Field(default="", max_length=255)
    active_api_key: str | None = Field(default=None, max_length=255)
    backup_provider: str = Field(default="doubao", max_length=32)
    backup_model_name: str = Field(default="doubao-1.5-pro-32k", max_length=128)
    backup_api_base: str = Field(default="", max_length=255)
    backup_api_key: str | None = Field(default=None, max_length=255)
    updated_at: datetime
