from __future__ import annotations

from collections import Counter
from datetime import datetime
from uuid import uuid4

from sqlmodel import Session, select

from app.config import get_settings
from app.db import engine, now_local
from app.models import (
    ActionItem,
    DecisionItem,
    JobRun,
    ModelSetting,
    Project,
    SourceItem,
    WeeklyDigestRecord,
)
from app.schemas import (
    ActionItemConfirmRequest,
    ActionItemRead,
    DashboardResponse,
    DashboardStats,
    EvidenceRef,
    JobRead,
    ModelSettingsRead,
    ModelSettingsUpdate,
    ProjectCreate,
    ProjectRead,
    SourceItemCreate,
    SourceItemRead,
    WeeklyDigestRead,
)
from app.services.agent_runtime import (
    ReporterAgent,
    SupervisorAgent,
    TaskExtractionAgent,
    build_next_action_text,
    build_runtime,
    normalize_title,
    parse_due_at,
    similarity,
)


def _mask_key(value: str | None) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}{'*' * (len(value) - 8)}{value[-4:]}"


class ProjectService:
    def list_projects(self, session: Session) -> list[ProjectRead]:
        projects = session.exec(select(Project).order_by(Project.created_at.desc())).all()
        return [ProjectRead.model_validate(item) for item in projects]

    def create_project(self, session: Session, payload: ProjectCreate) -> ProjectRead:
        base_slug = normalize_title(payload.name)[:24] or "project"
        project_id = base_slug
        suffix = 1
        while session.get(Project, project_id):
            suffix += 1
            project_id = f"{base_slug}-{suffix}"
        project = Project(
            id=project_id,
            name=payload.name,
            description=payload.description,
            created_at=now_local(),
        )
        session.add(project)
        session.commit()
        session.refresh(project)
        return ProjectRead.model_validate(project)

    def get_project(self, session: Session, project_id: str) -> Project:
        project = session.get(Project, project_id)
        if not project:
            raise ValueError("Project not found")
        return project


class SourceService:
    def ingest(self, session: Session, project_id: str, payload: SourceItemCreate) -> SourceItemRead:
        if payload.external_source_id:
            existing = session.exec(
                select(SourceItem).where(
                    SourceItem.project_id == project_id,
                    SourceItem.external_source_id == payload.external_source_id,
                )
            ).first()
            if existing:
                return SourceItemRead.model_validate(existing)
        source = SourceItem(
            id=str(uuid4()),
            project_id=project_id,
            source_type=payload.source_type,
            author=payload.author,
            content=payload.content,
            source_url=payload.source_url,
            external_source_id=payload.external_source_id,
            processing_status="new",
            created_at=now_local(),
            updated_at=now_local(),
        )
        session.add(source)
        session.commit()
        session.refresh(source)
        return SourceItemRead.model_validate(source)

    def list_sources(self, session: Session, project_id: str) -> list[SourceItemRead]:
        rows = session.exec(
            select(SourceItem).where(SourceItem.project_id == project_id).order_by(SourceItem.created_at.desc())
        ).all()
        return [SourceItemRead.model_validate(item) for item in rows]


class ExtractionService:
    def queue_job(
        self,
        session: Session,
        project_id: str,
        source_item_ids: list[str],
        force_reprocess: bool,
    ) -> JobRead:
        if not source_item_ids:
            rows = session.exec(
                select(SourceItem).where(SourceItem.project_id == project_id).order_by(SourceItem.created_at.desc())
            ).all()
            source_item_ids = [item.id for item in rows if force_reprocess or item.processing_status != "processed"]
        job = JobRun(
            id=str(uuid4()),
            project_id=project_id,
            job_type="extract_tasks",
            status="queued",
            source_item_ids=source_item_ids,
            result_payload={},
            created_at=now_local(),
            updated_at=now_local(),
        )
        session.add(job)
        session.commit()
        session.refresh(job)
        return JobRead.model_validate(job)

    def run_job(self, job_id: str) -> None:
        settings = get_settings()
        with Session(engine) as session:
            job = session.get(JobRun, job_id)
            if not job:
                return
            job.status = "running"
            job.updated_at = now_local()
            session.add(job)
            session.commit()
            try:
                project = session.get(Project, job.project_id)
                model_setting = session.get(ModelSetting, "default")
                runtime = build_runtime(model_setting, settings)
                extractor = TaskExtractionAgent(runtime, settings.timezone)
                supervisor = SupervisorAgent(runtime)

                created = 0
                merged = 0
                decisions_saved = 0
                task_ids: list[str] = []
                existing_tasks = session.exec(
                    select(ActionItem).where(ActionItem.project_id == job.project_id)
                ).all()
                recent_titles = [item.title for item in existing_tasks][-20:]

                for source_id in job.source_item_ids:
                    source = session.get(SourceItem, source_id)
                    if not source:
                        continue
                    source.processing_status = "processing"
                    source.updated_at = now_local()
                    session.add(source)
                    session.commit()

                    payload = extractor.extract(source, project.name, recent_titles)
                    for draft in payload.tasks:
                        candidate = self._find_duplicate(existing_tasks, draft.title)
                        due_at = parse_due_at(draft.due_at, settings.timezone)
                        needs_review = (
                            draft.confidence < settings.auto_confirm_threshold
                            or draft.owner_confidence < 0.30
                            or draft.action_intent_confidence < 0.60
                        )
                        if candidate:
                            resolution = supervisor.resolve(candidate.title, draft.title)
                            if resolution.action == "merge":
                                self._merge_task(candidate, draft, due_at)
                                candidate.updated_at = now_local()
                                candidate.needs_review = candidate.needs_review or needs_review
                                candidate.status = "draft" if candidate.needs_review else candidate.status
                                session.add(candidate)
                                task_ids.append(candidate.id)
                                merged += 1
                                continue
                            if resolution.action == "review":
                                needs_review = True

                        task = ActionItem(
                            id=str(uuid4()),
                            project_id=job.project_id,
                            source_item_id=source.id,
                            title=draft.title,
                            canonical_title=normalize_title(draft.title),
                            owner=draft.owner,
                            owner_open_id=draft.owner_open_id,
                            due_at=due_at,
                            priority=draft.priority,
                            status="draft",
                            confidence=draft.confidence,
                            owner_confidence=draft.owner_confidence,
                            due_confidence=draft.due_confidence,
                            action_intent_confidence=draft.action_intent_confidence,
                            dependency_ids=[],
                            dependency_titles=draft.dependency_titles,
                            evidence_refs=self._build_evidence(source.id, draft.evidence_quotes),
                            sync_status="pending",
                            sync_system="lark_todo",
                            external_id=None,
                            last_synced_at=None,
                            needs_review=needs_review,
                            notes=draft.notes,
                            created_at=now_local(),
                            updated_at=now_local(),
                        )
                        session.add(task)
                        session.flush()
                        existing_tasks.append(task)
                        task_ids.append(task.id)
                        created += 1

                    for decision in payload.decisions:
                        session.add(
                            DecisionItem(
                                id=str(uuid4()),
                                project_id=job.project_id,
                                source_item_id=source.id,
                                summary=decision.summary,
                                evidence_refs=self._build_evidence(source.id, decision.evidence_quotes),
                                created_at=now_local(),
                            )
                        )
                        decisions_saved += 1

                    source.processing_status = "processed"
                    source.updated_at = now_local()
                    session.add(source)
                    session.commit()

                self._resolve_dependency_ids(session, job.project_id)
                job.status = "completed"
                job.result_payload = {
                    "created": created,
                    "merged": merged,
                    "decisions": decisions_saved,
                    "task_ids": task_ids,
                }
                job.updated_at = now_local()
                session.add(job)
                session.commit()
            except Exception as exc:
                job.status = "failed"
                job.error_message = str(exc)
                job.updated_at = now_local()
                session.add(job)
                session.commit()
                raise

    def get_job(self, session: Session, job_id: str) -> JobRead:
        job = session.get(JobRun, job_id)
        if not job:
            raise ValueError("Job not found")
        return JobRead.model_validate(job)

    def _find_duplicate(self, existing_tasks: list[ActionItem], title: str) -> ActionItem | None:
        best: ActionItem | None = None
        best_score = 0.0
        for item in existing_tasks:
            score = similarity(item.title, title)
            if score > best_score:
                best_score = score
                best = item
        if best_score >= 0.84:
            return best
        return None

    def _build_evidence(self, source_item_id: str, quotes: list[str]) -> list[dict]:
        evidence: list[dict] = []
        for index, quote in enumerate(quotes or [], start=1):
            evidence.append({"source_item_id": source_item_id, "locator": f"line-{index}", "quote": quote[:160]})
        if not evidence:
            evidence.append({"source_item_id": source_item_id, "locator": "line-1", "quote": None})
        return evidence

    def _merge_task(self, target: ActionItem, draft, due_at: datetime | None) -> None:
        if draft.owner and not target.owner:
            target.owner = draft.owner
        if draft.owner_open_id and not target.owner_open_id:
            target.owner_open_id = draft.owner_open_id
        if due_at and not target.due_at:
            target.due_at = due_at
        if draft.priority and draft.priority != "unknown":
            target.priority = draft.priority
        target.confidence = max(target.confidence, draft.confidence)
        target.owner_confidence = max(target.owner_confidence, draft.owner_confidence)
        target.due_confidence = max(target.due_confidence, draft.due_confidence)
        target.action_intent_confidence = max(target.action_intent_confidence, draft.action_intent_confidence)
        target.dependency_titles = sorted(set([*target.dependency_titles, *draft.dependency_titles]))
        target.evidence_refs = self._merge_dict_lists(target.evidence_refs, self._build_evidence(target.source_item_id, draft.evidence_quotes))
        if draft.notes and draft.notes not in (target.notes or ""):
            target.notes = "\n".join(filter(None, [target.notes, draft.notes]))

    def _merge_dict_lists(self, left: list[dict], right: list[dict]) -> list[dict]:
        seen = set()
        merged: list[dict] = []
        for item in [*left, *right]:
            key = (item.get("source_item_id"), item.get("locator"), item.get("quote"))
            if key in seen:
                continue
            seen.add(key)
            merged.append(item)
        return merged

    def _resolve_dependency_ids(self, session: Session, project_id: str) -> None:
        tasks = session.exec(select(ActionItem).where(ActionItem.project_id == project_id)).all()
        by_canonical = {task.canonical_title: task.id for task in tasks}
        for task in tasks:
            dependency_ids: list[str] = []
            for title in task.dependency_titles:
                dep_id = by_canonical.get(normalize_title(title))
                if dep_id and dep_id != task.id:
                    dependency_ids.append(dep_id)
            task.dependency_ids = sorted(set(dependency_ids))
            session.add(task)
        session.commit()


class TaskService:
    def list_tasks(
        self,
        session: Session,
        project_id: str,
        status: str | None = None,
        needs_review: bool | None = None,
    ) -> list[ActionItemRead]:
        statement = select(ActionItem).where(ActionItem.project_id == project_id).order_by(ActionItem.updated_at.desc())
        rows = session.exec(statement).all()
        items = []
        for row in rows:
            if status and row.status != status:
                continue
            if needs_review is not None and row.needs_review != needs_review:
                continue
            items.append(ActionItemRead.model_validate(row))
        return items

    def confirm_task(self, session: Session, project_id: str, task_id: str, payload: ActionItemConfirmRequest) -> ActionItemRead:
        task = session.get(ActionItem, task_id)
        if not task or task.project_id != project_id:
            raise ValueError("Task not found")
        if payload.action == "ignore":
            task.status = "ignored"
            task.needs_review = False
        else:
            task.title = payload.title or task.title
            task.owner = payload.owner if payload.owner is not None else task.owner
            task.owner_open_id = payload.owner_open_id if payload.owner_open_id is not None else task.owner_open_id
            task.due_at = payload.due_at if payload.due_at is not None else task.due_at
            task.priority = payload.priority or task.priority
            task.status = payload.status
            task.dependency_ids = payload.dependency_ids or task.dependency_ids
            task.dependency_titles = payload.dependency_titles or task.dependency_titles
            task.notes = payload.notes if payload.notes is not None else task.notes
            task.needs_review = False
        task.updated_at = now_local()
        session.add(task)
        session.commit()
        session.refresh(task)
        return ActionItemRead.model_validate(task)


class DashboardService:
    def get_dashboard(self, session: Session, project_id: str) -> DashboardResponse:
        project = session.get(Project, project_id)
        if not project:
            raise ValueError("Project not found")
        tasks = session.exec(select(ActionItem).where(ActionItem.project_id == project_id)).all()
        latest_report = session.exec(
            select(WeeklyDigestRecord).where(WeeklyDigestRecord.project_id == project_id).order_by(WeeklyDigestRecord.created_at.desc())
        ).first()

        overdue = [task for task in tasks if task.due_at and task.due_at < now_local() and task.status not in {"done", "ignored"}]
        blockers = [task for task in tasks if task.status == "blocked" or (task.dependency_ids and task.status != "done")]
        stats = DashboardStats(
            total_tasks=len([task for task in tasks if task.status != "ignored"]),
            pending_confirmation=len([task for task in tasks if task.status == "draft"]),
            overdue_count=len(overdue),
            blocker_count=len(blockers),
            synced_count=len([task for task in tasks if task.sync_status == "synced"]),
            failed_sync_count=len([task for task in tasks if task.sync_status == "failed"]),
        )
        recent_tasks = sorted(tasks, key=lambda item: item.updated_at, reverse=True)[:10]
        report = WeeklyDigestRead.model_validate(latest_report) if latest_report else None
        return DashboardResponse(
            project=ProjectRead.model_validate(project),
            stats=stats,
            overdue_tasks=[ActionItemRead.model_validate(item) for item in overdue[:10]],
            blocker_tasks=[ActionItemRead.model_validate(item) for item in blockers[:10]],
            recent_tasks=[ActionItemRead.model_validate(item) for item in recent_tasks],
            latest_report=report,
        )


class ModelSettingsService:
    def get(self, session: Session) -> ModelSettingsRead:
        row = session.get(ModelSetting, "default")
        if not row:
            raise ValueError("Model settings not found")
        return ModelSettingsRead(
            active_provider=row.active_provider,
            active_model_name=row.active_model_name,
            active_api_base=row.active_api_base,
            active_api_key_masked=_mask_key(row.active_api_key),
            backup_provider=row.backup_provider,
            backup_model_name=row.backup_model_name,
            backup_api_base=row.backup_api_base,
            backup_api_key_masked=_mask_key(row.backup_api_key),
            updated_at=row.updated_at,
        )

    def update(self, session: Session, payload: ModelSettingsUpdate) -> ModelSettingsRead:
        row = session.get(ModelSetting, "default")
        if not row:
            raise ValueError("Model settings not found")
        row.active_provider = payload.active_provider
        row.active_model_name = payload.active_model_name
        row.active_api_base = payload.active_api_base
        if payload.active_api_key:
            row.active_api_key = payload.active_api_key
        row.backup_provider = payload.backup_provider
        row.backup_model_name = payload.backup_model_name
        row.backup_api_base = payload.backup_api_base
        if payload.backup_api_key:
            row.backup_api_key = payload.backup_api_key
        row.updated_at = now_local()
        session.add(row)
        session.commit()
        session.refresh(row)
        return self.get(session)


class ReportingQueryService:
    def build_report_context(self, session: Session, project_id: str) -> dict:
        tasks = session.exec(select(ActionItem).where(ActionItem.project_id == project_id)).all()
        confirmed = [task for task in tasks if task.status in {"todo", "in_progress", "blocked", "done"}]
        done = []
        in_progress = []
        blockers = []
        next_actions = []
        risk_tips = []
        all_citations: list[str] = []

        for task in confirmed:
            citations = [f"{ref['source_item_id']}#{ref['locator']}" for ref in task.evidence_refs]
            all_citations.extend(citations)
            record = {"title": task.title, "citations": citations}
            if task.status == "done":
                done.append(record)
            elif task.status in {"todo", "in_progress"}:
                in_progress.append(record)
                next_actions.append({"title": build_next_action_text(task.title), "citations": citations})
            if task.status == "blocked" or (task.dependency_ids and task.status != "done"):
                blockers.append(record)
            if task.due_at and task.due_at < now_local() and task.status != "done":
                risk_tips.append({"text": f"{task.title} 已逾期，请尽快处理。", "citations": citations})
        return {
            "done": done,
            "in_progress": in_progress,
            "blockers": blockers,
            "next_actions": next_actions,
            "risk_tips": risk_tips,
            "all_citations": sorted(set(all_citations)),
        }
