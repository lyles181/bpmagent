from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, SQLModel, create_engine, select

from app.config import get_settings
from app.models import ModelSetting, Project


settings = get_settings()

connect_args: dict[str, object] = {}
if settings.database_url.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine = create_engine(settings.database_url, connect_args=connect_args, echo=False)


def now_local() -> datetime:
    try:
        tzinfo = ZoneInfo(settings.timezone)
    except Exception:
        tzinfo = timezone.utc
    return datetime.now(tzinfo).replace(tzinfo=None)


def init_db() -> None:
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        default_project = session.get(Project, "demo-project")
        if default_project is None:
            session.add(
                Project(
                    id="demo-project",
                    name="Demo Project",
                    description="Default project for the interview demo.",
                    created_at=now_local(),
                )
            )
        model_setting = session.get(ModelSetting, "default")
        if model_setting is None:
            session.add(
                ModelSetting(
                    id="default",
                    active_provider=settings.model_provider,
                    active_model_name=settings.model_name,
                    active_api_base=settings.model_api_base,
                    active_api_key=settings.model_api_key,
                    backup_provider=settings.backup_model_provider,
                    backup_model_name=settings.backup_model_name,
                    backup_api_base=settings.backup_model_api_base,
                    backup_api_key=settings.backup_model_api_key,
                    updated_at=now_local(),
                )
            )
        session.commit()


def get_session():
    with Session(engine) as session:
        yield session
