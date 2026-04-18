from __future__ import annotations

import os
from pathlib import Path

os.environ["DATABASE_URL"] = f"sqlite:///{(Path(__file__).parent / 'test_app.db').resolve().as_posix()}"
os.environ["AGENT_MOCK_MODE"] = "true"
os.environ["LARK_VERIFICATION_TOKEN"] = "test-token"

from fastapi.testclient import TestClient
from sqlmodel import SQLModel

from app.config import get_settings

get_settings.cache_clear()

from app.db import engine, init_db
from app.main import app


TEST_DB = Path(__file__).parent / "test_app.db"


def setup_function() -> None:
    SQLModel.metadata.drop_all(engine)
    init_db()


def teardown_function() -> None:
    SQLModel.metadata.drop_all(engine)


def test_ingest_extract_confirm_and_report(monkeypatch) -> None:
    def fake_create_todo(self, project_id, item):
        return {"external_id": f"todo-{item.id}", "payload": {"title": item.title}}

    monkeypatch.setattr("app.integrations.lark.LarkClient.create_todo", fake_create_todo)

    with TestClient(app) as client:
        create_resp = client.post("/projects", json={"name": "支付重构项目", "description": "test"})
        assert create_resp.status_code == 200
        project_id = create_resp.json()["id"]

        ingest_resp = client.post(
            f"/projects/{project_id}/ingest",
            json={
                "source_type": "meeting_minutes",
                "author": "张三",
                "content": "1. 张三负责支付链路压测，明天完成。\n2. 李四跟进联调结果并同步飞书群。\n3. 决定下周一回看上线结果。",
            },
        )
        assert ingest_resp.status_code == 200
        source_id = ingest_resp.json()["id"]

        extract_resp = client.post(
            f"/projects/{project_id}/tasks/extract",
            json={"source_item_ids": [source_id], "force_reprocess": True},
        )
        assert extract_resp.status_code == 200
        job_id = extract_resp.json()["id"]

        job_resp = client.get(f"/jobs/{job_id}")
        assert job_resp.status_code == 200
        assert job_resp.json()["status"] == "completed"

        task_resp = client.get(f"/projects/{project_id}/tasks")
        assert task_resp.status_code == 200
        tasks = task_resp.json()
        assert len(tasks) >= 2

        confirm_resp = client.post(
            f"/projects/{project_id}/tasks/{tasks[0]['id']}/confirm",
            json={"action": "confirm", "status": "todo", "owner": tasks[0]["owner"] or "张三"},
        )
        assert confirm_resp.status_code == 200
        assert confirm_resp.json()["status"] == "todo"

        sync_resp = client.post(
            f"/projects/{project_id}/tasks/sync",
            json={"task_ids": [tasks[0]["id"]], "force": False},
        )
        assert sync_resp.status_code == 200
        assert sync_resp.json()[0]["sync_status"] == "synced"

        report_resp = client.post(f"/projects/{project_id}/reports/weekly", json={})
        assert report_resp.status_code == 200
        assert "summary" in report_resp.json()
        assert isinstance(report_resp.json()["citations"], list)


def test_lark_webhook_is_idempotent() -> None:
    with TestClient(app) as client:
        first = client.post(
            "/webhooks/lark",
            json={
                "token": "test-token",
                "header": {"event_id": "evt-1"},
                "event": {
                    "tenant_key": "demo-project",
                    "sender": {"sender_id": {"open_id": "ou_1"}},
                    "message": {"message_id": "msg-1", "content": "张三负责支付链路压测，明天完成。"},
                },
            },
        )
        assert first.status_code == 200

        second = client.post(
            "/webhooks/lark",
            json={
                "token": "test-token",
                "header": {"event_id": "evt-1"},
                "event": {
                    "tenant_key": "demo-project",
                    "sender": {"sender_id": {"open_id": "ou_1"}},
                    "message": {"message_id": "msg-1", "content": "张三负责支付链路压测，明天完成。"},
                },
            },
        )
        assert second.status_code == 200

        sources = client.get("/projects/demo-project/sources")
        assert sources.status_code == 200
        assert len(sources.json()) == 1
