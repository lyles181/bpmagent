from __future__ import annotations

from uuid import uuid4

from sqlmodel import Session, select

from app.db import now_local
from app.integrations.lark import LarkClient
from app.models import ActionItem, SyncRecord
from app.schemas import ActionItemRead, SyncRecordRead


class SyncAgent:
    def __init__(self) -> None:
        self.client = LarkClient()

    def sync_tasks(self, session: Session, project_id: str, task_ids: list[str], force: bool) -> list[SyncRecordRead]:
        query = select(ActionItem).where(ActionItem.project_id == project_id)
        tasks = session.exec(query).all()
        if task_ids:
            wanted = set(task_ids)
            tasks = [task for task in tasks if task.id in wanted]
        else:
            tasks = [
                task for task in tasks
                if task.status in {"todo", "in_progress", "blocked", "done"} and not task.needs_review
            ]

        records: list[SyncRecordRead] = []
        for task in tasks:
            if task.sync_status == "synced" and not force:
                continue
            if task.status not in {"todo", "in_progress", "blocked", "done"} or task.needs_review:
                continue
            try:
                response = self.client.create_todo(project_id, ActionItemRead.model_validate(task))
                task.sync_status = "synced"
                task.sync_system = "lark_todo"
                task.external_id = response["external_id"]
                task.last_synced_at = now_local()
                task.updated_at = now_local()
                record = SyncRecord(
                    id=str(uuid4()),
                    task_id=task.id,
                    project_id=project_id,
                    target="lark_todo",
                    external_id=response["external_id"],
                    sync_status="synced",
                    error_message=None,
                    payload=response["payload"],
                    last_synced_at=now_local(),
                )
            except Exception as exc:
                task.sync_status = "failed"
                task.updated_at = now_local()
                record = SyncRecord(
                    id=str(uuid4()),
                    task_id=task.id,
                    project_id=project_id,
                    target="lark_todo",
                    external_id=task.external_id,
                    sync_status="failed",
                    error_message=str(exc),
                    payload={"title": task.title},
                    last_synced_at=now_local(),
                )
            session.add(task)
            session.add(record)
            session.commit()
            session.refresh(record)
            records.append(SyncRecordRead.model_validate(record))
        return records

    def list_records(self, session: Session, project_id: str) -> list[SyncRecordRead]:
        rows = session.exec(
            select(SyncRecord).where(SyncRecord.project_id == project_id).order_by(SyncRecord.last_synced_at.desc())
        ).all()
        return [SyncRecordRead.model_validate(item) for item in rows]
