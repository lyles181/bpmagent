from __future__ import annotations

import base64
import json

import httpx

from app.config import get_settings
from app.schemas import ActionItemRead, WeeklyDigestRead


class LarkClient:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.base_url = "https://open.feishu.cn/open-apis"

    def _default_origin(self, project_id: str, item: ActionItemRead) -> dict:
        base_url = (self.settings.cors_origins[0] if self.settings.cors_origins else "http://localhost:5173").rstrip("/")
        return {
            "platform_i18n_name": json.dumps(
                {"zh_cn": "Byte PM Agent", "en_us": "Byte PM Agent"},
                ensure_ascii=False,
            ),
            "href": {
                "url": f"{base_url}/tasks",
                "title": f"{project_id}: {item.title[:128]}",
            },
        }

    def get_access_token(self) -> str:
        if self.settings.lark_tenant_access_token:
            return self.settings.lark_tenant_access_token
        if not (self.settings.lark_app_id and self.settings.lark_app_secret):
            raise RuntimeError("Missing Lark credentials")
        with httpx.Client(timeout=10.0) as client:
            response = client.post(
                f"{self.base_url}/auth/v3/tenant_access_token/internal",
                json={
                    "app_id": self.settings.lark_app_id,
                    "app_secret": self.settings.lark_app_secret,
                },
            )
            response.raise_for_status()
            data = response.json()
            token = data.get("tenant_access_token")
            if not token:
                raise RuntimeError(f"Failed to fetch tenant token: {data}")
            return token

    def create_todo(self, project_id: str, item: ActionItemRead) -> dict:
        token = self.get_access_token()
        due = None
        if item.due_at:
            due = {
                "time": str(int(item.due_at.timestamp())),
                "timezone": self.settings.timezone,
                "is_all_day": False,
            }
        extra = base64.b64encode(
            json.dumps({"project_id": project_id, "task_id": item.id}, ensure_ascii=False).encode("utf-8")
        ).decode("utf-8")
        payload = {
            "summary": item.title[:256],
            "description": "\n".join(
                [
                    f"Owner: {item.owner or 'TBD'}",
                    f"Priority: {item.priority}",
                    f"Confidence: {item.confidence:.2f}",
                    f"Evidence: {'; '.join(ref.locator for ref in item.evidence_refs) or 'N/A'}",
                    f"Notes: {item.notes or 'Extracted by agent'}",
                ]
            ),
            "extra": extra,
            "origin": self._default_origin(project_id, item),
            "can_edit": True,
        }
        if due:
            payload["due"] = due
        if item.owner_open_id:
            payload["collaborator_ids"] = [item.owner_open_id]
            payload["follower_ids"] = [item.owner_open_id]

        with httpx.Client(timeout=10.0) as client:
            response = client.post(
                f"{self.base_url}/task/v1/tasks",
                params={"user_id_type": self.settings.lark_task_user_id_type},
                headers={"Authorization": f"Bearer {token}"},
                json=payload,
            )
            body = response.json()
            if response.status_code >= 400:
                raise RuntimeError(f"Lark task create HTTP {response.status_code}: {body}")
            if body.get("code") != 0:
                raise RuntimeError(f"Lark task create failed: {body}")
            task = (body.get("data") or {}).get("task") or {}
            return {
                "external_id": task.get("guid") or task.get("id") or task.get("task_id"),
                "payload": payload,
            }

    def push_report(self, digest: WeeklyDigestRead) -> None:
        if not self.settings.lark_report_webhook:
            raise RuntimeError("Missing Lark report webhook")
        text = "\n".join(
            [
                f"周报摘要：{digest.summary}",
                "",
                "本周完成：",
                *[f"- {item.text}" for item in digest.done],
                "",
                "进行中：",
                *[f"- {item.text}" for item in digest.in_progress],
                "",
                "阻塞项：",
                *[f"- {item.text}" for item in digest.blockers],
                "",
                "下周行动：",
                *[f"- {item.text}" for item in digest.next_actions],
            ]
        )
        with httpx.Client(timeout=10.0) as client:
            response = client.post(
                self.settings.lark_report_webhook,
                json={"msg_type": "text", "content": {"text": text}},
            )
            response.raise_for_status()
