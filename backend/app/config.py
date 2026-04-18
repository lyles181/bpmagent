from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Byte PM Agent"
    database_url: str = "sqlite:///./byte_pm_agent.db"
    timezone: str = "Asia/Shanghai"
    frontend_origins: str = "http://localhost:5173"
    agent_mock_mode: bool = False
    auto_confirm_threshold: float = 0.85

    model_provider: str = "qwen"
    model_name: str = "qwen-plus"
    model_api_base: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    model_api_key: str = ""

    backup_model_provider: str = "doubao"
    backup_model_name: str = "doubao-1.5-pro-32k"
    backup_model_api_base: str = "https://ark.cn-beijing.volces.com/api/v3"
    backup_model_api_key: str = ""

    lark_app_id: str = ""
    lark_app_secret: str = ""
    lark_tenant_access_token: str = ""
    lark_verification_token: str = ""
    lark_task_user_id_type: str = "open_id"
    lark_report_webhook: str = ""

    @property
    def cors_origins(self) -> list[str]:
        return [item.strip() for item in self.frontend_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
