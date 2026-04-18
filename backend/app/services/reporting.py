from __future__ import annotations

from uuid import uuid4

from sqlmodel import Session, select

from app.db import now_local
from app.integrations.lark import LarkClient
from app.models import ModelSetting, WeeklyDigestRecord
from app.schemas import WeeklyDigestRead
from app.services.agent_runtime import ReporterAgent, build_runtime
from app.services.workflow import ReportingQueryService


class ReportingService:
    def __init__(self) -> None:
        self.query_service = ReportingQueryService()

    def generate(self, session: Session, project_id: str) -> WeeklyDigestRead:
        model_setting = session.get(ModelSetting, "default")
        runtime = build_runtime(model_setting)
        payload = self.query_service.build_report_context(session, project_id)
        digest = ReporterAgent(runtime).build_digest(payload)
        record = WeeklyDigestRecord(
            id=str(uuid4()),
            project_id=project_id,
            summary=digest.summary,
            done=[item.model_dump() for item in digest.done],
            in_progress=[item.model_dump() for item in digest.in_progress],
            blockers=[item.model_dump() for item in digest.blockers],
            next_actions=[item.model_dump() for item in digest.next_actions],
            risk_tips=[item.model_dump() for item in digest.risk_tips],
            citations=digest.citations,
            pushed_to_lark=False,
            created_at=now_local(),
        )
        session.add(record)
        session.commit()
        session.refresh(record)
        return WeeklyDigestRead.model_validate(record)

    def push(self, session: Session, project_id: str, report_id: str | None = None) -> WeeklyDigestRead:
        if report_id:
            report = session.get(WeeklyDigestRecord, report_id)
        else:
            report = session.exec(
                select(WeeklyDigestRecord)
                .where(WeeklyDigestRecord.project_id == project_id)
                .order_by(WeeklyDigestRecord.created_at.desc())
            ).first()
        if not report:
            raise ValueError("Weekly report not found")
        digest = WeeklyDigestRead.model_validate(report)
        LarkClient().push_report(digest)
        report.pushed_to_lark = True
        session.add(report)
        session.commit()
        session.refresh(report)
        return WeeklyDigestRead.model_validate(report)
