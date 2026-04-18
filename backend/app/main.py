from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session

from app.config import get_settings
from app.db import get_session, init_db
from app.schemas import (
    ActionItemConfirmRequest,
    ActionItemRead,
    DashboardResponse,
    ExtractionJobRequest,
    JobRead,
    LarkWebhookEnvelope,
    ModelSettingsRead,
    ModelSettingsUpdate,
    ProjectCreate,
    ProjectRead,
    SourceItemCreate,
    SourceItemRead,
    SyncRecordRead,
    SyncRequest,
    WeeklyDigestRead,
    WeeklyPushRequest,
    WeeklyReportRequest,
)
from app.services.reporting import ReportingService
from app.services.sync import SyncAgent
from app.services.workflow import (
    DashboardService,
    ExtractionService,
    ModelSettingsService,
    ProjectService,
    SourceService,
    TaskService,
)


settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/projects", response_model=list[ProjectRead])
def list_projects(session: Session = Depends(get_session)) -> list[ProjectRead]:
    return ProjectService().list_projects(session)


@app.post("/projects", response_model=ProjectRead)
def create_project(payload: ProjectCreate, session: Session = Depends(get_session)) -> ProjectRead:
    return ProjectService().create_project(session, payload)


@app.get("/projects/{project_id}/sources", response_model=list[SourceItemRead])
def list_sources(project_id: str, session: Session = Depends(get_session)) -> list[SourceItemRead]:
    return SourceService().list_sources(session, project_id)


@app.post("/projects/{project_id}/ingest", response_model=SourceItemRead)
def ingest_source(project_id: str, payload: SourceItemCreate, session: Session = Depends(get_session)) -> SourceItemRead:
    try:
        ProjectService().get_project(session, project_id)
        return SourceService().ingest(session, project_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/projects/{project_id}/tasks/extract", response_model=JobRead)
def extract_tasks(
    project_id: str,
    payload: ExtractionJobRequest,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
) -> JobRead:
    try:
        ProjectService().get_project(session, project_id)
        job = ExtractionService().queue_job(session, project_id, payload.source_item_ids, payload.force_reprocess)
        background_tasks.add_task(ExtractionService().run_job, job.id)
        return job
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/jobs/{job_id}", response_model=JobRead)
def get_job(job_id: str, session: Session = Depends(get_session)) -> JobRead:
    try:
        return ExtractionService().get_job(session, job_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/projects/{project_id}/tasks", response_model=list[ActionItemRead])
def list_tasks(
    project_id: str,
    status: str | None = Query(default=None),
    needs_review: bool | None = Query(default=None),
    session: Session = Depends(get_session),
) -> list[ActionItemRead]:
    return TaskService().list_tasks(session, project_id, status=status, needs_review=needs_review)


@app.post("/projects/{project_id}/tasks/{task_id}/confirm", response_model=ActionItemRead)
def confirm_task(
    project_id: str,
    task_id: str,
    payload: ActionItemConfirmRequest,
    session: Session = Depends(get_session),
) -> ActionItemRead:
    try:
        return TaskService().confirm_task(session, project_id, task_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/projects/{project_id}/tasks/sync", response_model=list[SyncRecordRead])
def sync_tasks(project_id: str, payload: SyncRequest, session: Session = Depends(get_session)) -> list[SyncRecordRead]:
    return SyncAgent().sync_tasks(session, project_id, payload.task_ids, payload.force)


@app.get("/projects/{project_id}/sync-records", response_model=list[SyncRecordRead])
def list_sync_records(project_id: str, session: Session = Depends(get_session)) -> list[SyncRecordRead]:
    return SyncAgent().list_records(session, project_id)


@app.get("/projects/{project_id}/dashboard", response_model=DashboardResponse)
def get_dashboard(project_id: str, session: Session = Depends(get_session)) -> DashboardResponse:
    try:
        return DashboardService().get_dashboard(session, project_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/projects/{project_id}/reports/weekly", response_model=WeeklyDigestRead)
def generate_weekly_report(
    project_id: str,
    _: WeeklyReportRequest,
    session: Session = Depends(get_session),
) -> WeeklyDigestRead:
    return ReportingService().generate(session, project_id)


@app.post("/projects/{project_id}/reports/weekly/push", response_model=WeeklyDigestRead)
def push_weekly_report(
    project_id: str,
    payload: WeeklyPushRequest,
    session: Session = Depends(get_session),
) -> WeeklyDigestRead:
    try:
        return ReportingService().push(session, project_id, payload.report_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/settings/model", response_model=ModelSettingsRead)
def get_model_settings(session: Session = Depends(get_session)) -> ModelSettingsRead:
    try:
        return ModelSettingsService().get(session)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.put("/settings/model", response_model=ModelSettingsRead)
def update_model_settings(payload: ModelSettingsUpdate, session: Session = Depends(get_session)) -> ModelSettingsRead:
    try:
        return ModelSettingsService().update(session, payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/webhooks/lark")
def lark_webhook(
    payload: LarkWebhookEnvelope,
    background_tasks: BackgroundTasks,
    x_lark_request_timestamp: str | None = Header(default=None),
    session: Session = Depends(get_session),
) -> dict[str, str]:
    if payload.challenge:
        return {"challenge": payload.challenge}

    if settings.lark_verification_token and payload.token and payload.token != settings.lark_verification_token:
        raise HTTPException(status_code=403, detail="Invalid Lark verification token")

    event = payload.event or {}
    message = event.get("message") or {}
    sender = (event.get("sender") or {}).get("sender_id") or {}
    content = message.get("content") or ""
    source = SourceService().ingest(
        session,
        event.get("tenant_key", "demo-project"),
        SourceItemCreate(
            source_type="lark_webhook",
            author=sender.get("open_id") or sender.get("user_id"),
            content=content if isinstance(content, str) else str(content),
            external_source_id=(payload.header or {}).get("event_id") or message.get("message_id") or x_lark_request_timestamp,
        ),
    )
    job = ExtractionService().queue_job(session, source.project_id, [source.id], False)
    background_tasks.add_task(ExtractionService().run_job, job.id)
    return {"ok": "true", "source_item_id": source.id, "job_id": job.id}
