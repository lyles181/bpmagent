from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from typing import Any, Literal
from zoneinfo import ZoneInfo

import agentscope
from agentscope.model import OpenAIChatModel
from dateutil import parser as date_parser
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.models import ModelSetting, SourceItem


_AGENTSCOPE_INITIALIZED = False


def _ensure_agentscope() -> None:
    global _AGENTSCOPE_INITIALIZED
    if not _AGENTSCOPE_INITIALIZED:
        agentscope.init(project="byte-pm-agent", name="backend")
        _AGENTSCOPE_INITIALIZED = True


def normalize_title(value: str) -> str:
    compact = re.sub(r"\s+", "", (value or "").lower())
    compact = re.sub(r"[，。！？:：、（）()【】\[\]{}\-_/;]", "", compact)
    return compact.strip()


def similarity(left: str, right: str) -> float:
    return SequenceMatcher(None, normalize_title(left), normalize_title(right)).ratio()


def parse_due_at(value: str | None, timezone_name: str) -> datetime | None:
    if not value:
        return None

    try:
        tzinfo = ZoneInfo(timezone_name)
    except Exception:
        tzinfo = timezone.utc

    now = datetime.now(tzinfo)
    raw = value.strip()

    try:
        parsed = date_parser.parse(raw)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=tzinfo)
        else:
            parsed = parsed.astimezone(tzinfo)
        return parsed.replace(tzinfo=None)
    except Exception:
        pass

    if "今天" in raw:
        return now.replace(hour=18, minute=0, second=0, microsecond=0).replace(tzinfo=None)
    if "明天" in raw:
        return (now + timedelta(days=1)).replace(hour=18, minute=0, second=0, microsecond=0).replace(tzinfo=None)
    if "后天" in raw:
        return (now + timedelta(days=2)).replace(hour=18, minute=0, second=0, microsecond=0).replace(tzinfo=None)

    weekday_map = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
    match = re.search(r"(本周|下周)([一二三四五六日天])", raw)
    if match:
        base = now if match.group(1) == "本周" else now + timedelta(days=7)
        weekday = weekday_map[match.group(2)]
        delta = weekday - base.weekday()
        if delta < 0:
            delta += 7
        return (base + timedelta(days=delta)).replace(hour=18, minute=0, second=0, microsecond=0).replace(
            tzinfo=None
        )

    return None


def clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def contains_cjk(value: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", value or ""))


def build_next_action_text(title: str) -> str:
    if not title:
        return "继续推进当前事项"
    if re.match(r"^(继续|完成|推进|修复|确认|补齐|输出|同步|发布|处理|跟进)", title):
        return title
    return f"继续推进：{title}"


def normalize_report_text(value: str) -> str:
    compact = re.sub(r"\s+", "", (value or "").strip().lower())
    compact = re.sub(r"[，。！？:：、（）()【】\[\]\-_/]", "", compact)
    return compact


class ExtractedTask(BaseModel):
    title: str
    owner: str | None = None
    owner_open_id: str | None = None
    due_at: str | None = None
    priority: Literal["low", "medium", "high", "critical", "unknown"] = "medium"
    confidence: float = 0.0
    owner_confidence: float = 0.0
    due_confidence: float = 0.0
    action_intent_confidence: float = 0.0
    dependency_titles: list[str] = Field(default_factory=list)
    evidence_quotes: list[str] = Field(default_factory=list)
    notes: str | None = None


class ExtractedDecision(BaseModel):
    summary: str
    evidence_quotes: list[str] = Field(default_factory=list)


class ExtractionPayload(BaseModel):
    tasks: list[ExtractedTask] = Field(default_factory=list)
    decisions: list[ExtractedDecision] = Field(default_factory=list)
    blocker_hints: list[str] = Field(default_factory=list)


class ConflictResolution(BaseModel):
    action: Literal["merge", "create_new", "review"] = "merge"
    owner: str | None = None
    due_at: str | None = None
    note: str | None = None


class ReportBulletPayload(BaseModel):
    text: str
    citations: list[str] = Field(default_factory=list)


class WeeklyDigestPayload(BaseModel):
    summary: str
    done: list[ReportBulletPayload] = Field(default_factory=list)
    in_progress: list[ReportBulletPayload] = Field(default_factory=list)
    blockers: list[ReportBulletPayload] = Field(default_factory=list)
    next_actions: list[ReportBulletPayload] = Field(default_factory=list)
    risk_tips: list[ReportBulletPayload] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)


@dataclass
class RuntimeConfig:
    provider: str
    model_name: str
    api_base: str
    api_key: str


class AgentRuntime:
    def __init__(self, model_setting: ModelSetting, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.model_setting = model_setting

    def primary_config(self) -> RuntimeConfig:
        return RuntimeConfig(
            provider=self.model_setting.active_provider,
            model_name=self.model_setting.active_model_name,
            api_base=self.model_setting.active_api_base or self.settings.model_api_base,
            api_key=self.model_setting.active_api_key or self.settings.model_api_key,
        )

    def backup_config(self) -> RuntimeConfig:
        return RuntimeConfig(
            provider=self.model_setting.backup_provider,
            model_name=self.model_setting.backup_model_name,
            api_base=self.model_setting.backup_api_base or self.settings.backup_model_api_base,
            api_key=self.model_setting.backup_api_key or self.settings.backup_model_api_key,
        )

    def _run_structured(
        self,
        config: RuntimeConfig,
        system_prompt: str,
        user_prompt: str,
        response_model: type[BaseModel],
    ) -> BaseModel:
        _ensure_agentscope()
        model = OpenAIChatModel(
            model_name=config.model_name,
            api_key=config.api_key,
            stream=False,
            client_kwargs={"base_url": config.api_base},
            generate_kwargs={"temperature": 0.1},
        )
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        response = asyncio.run(model(messages=messages, structured_model=response_model))
        payload = response.metadata or {}
        return response_model.model_validate(payload)

    def structured_call(self, system_prompt: str, user_prompt: str, response_model: type[BaseModel]) -> BaseModel:
        if self.settings.agent_mock_mode:
            raise RuntimeError("mock mode enabled")

        primary = self.primary_config()
        if primary.api_key:
            try:
                return self._run_structured(primary, system_prompt, user_prompt, response_model)
            except Exception:
                backup = self.backup_config()
                if backup.api_key:
                    return self._run_structured(backup, system_prompt, user_prompt, response_model)
                raise

        backup = self.backup_config()
        if backup.api_key:
            return self._run_structured(backup, system_prompt, user_prompt, response_model)

        raise RuntimeError("No model API key configured")


class MockAgentRuntime:
    owner_pattern = re.compile(r"([A-Za-z\u4e00-\u9fa5]{1,12})(?:负责|跟进|处理|提交|输出|排查|同步)")
    due_pattern = re.compile(r"(今天|明天|后天|本周[一二三四五六日天]|下周[一二三四五六日天]|\d{1,2}月\d{1,2}日)")

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def extract(self, source_item: SourceItem) -> ExtractionPayload:
        lines = [line.strip("-* \t") for line in source_item.content.splitlines() if line.strip()]
        tasks: list[ExtractedTask] = []
        decisions: list[ExtractedDecision] = []
        blockers: list[str] = []

        action_tokens = ["负责", "跟进", "完成", "修复", "提交", "输出", "排查", "同步", "上线"]
        decision_tokens = ["决定", "确认", "结论", "拍板"]
        blocker_tokens = ["阻塞", "依赖", "等待", "卡住", "缺少"]

        for index, line in enumerate(lines, start=1):
            if any(token in line for token in decision_tokens):
                decisions.append(
                    ExtractedDecision(
                        summary=line,
                        evidence_quotes=[f"line-{index}: {line[:80]}"],
                    )
                )

            if any(token in line for token in blocker_tokens):
                blockers.append(line)

            if not any(token in line for token in action_tokens):
                continue

            owner_match = self.owner_pattern.search(line)
            due_match = self.due_pattern.search(line)
            dependency_titles: list[str] = []
            if "依赖" in line or "等待" in line:
                parts = re.split(r"依赖|等待", line)
                if len(parts) > 1:
                    dependency_titles = [parts[-1].strip(" ，。；;")]

            priority = "high" if any(token in line for token in ["紧急", "马上", "今天", "今晚"]) else "medium"
            owner_confidence = 0.35 if owner_match else 0.0
            due_confidence = 0.28 if due_match else 0.0
            action_confidence = 0.72
            confidence = clamp(0.58 + owner_confidence * 0.3 + due_confidence * 0.2)

            tasks.append(
                ExtractedTask(
                    title=line[:120],
                    owner=owner_match.group(1) if owner_match else None,
                    due_at=due_match.group(1) if due_match else None,
                    priority=priority,
                    confidence=confidence,
                    owner_confidence=owner_confidence,
                    due_confidence=due_confidence,
                    action_intent_confidence=action_confidence,
                    dependency_titles=dependency_titles,
                    evidence_quotes=[f"line-{index}: {line[:120]}"],
                    notes="mock extraction",
                )
            )

        return ExtractionPayload(tasks=tasks, decisions=decisions, blocker_hints=blockers)

    def resolve_conflict(self, existing_title: str, incoming_title: str) -> ConflictResolution:
        score = similarity(existing_title, incoming_title)
        if score >= 0.92:
            return ConflictResolution(action="merge", note="high title similarity")
        if score >= 0.82:
            return ConflictResolution(action="review", note="possible duplicate")
        return ConflictResolution(action="create_new", note="distinct task")

    def generate_report(self, payload: dict[str, Any]) -> WeeklyDigestPayload:
        def bullet(text: str, citations: list[str]) -> ReportBulletPayload:
            return ReportBulletPayload(text=text, citations=citations)

        done = [bullet(item["title"], item["citations"]) for item in payload["done"][:5]]
        in_progress = [bullet(item["title"], item["citations"]) for item in payload["in_progress"][:5]]
        blockers = [bullet(item["title"], item["citations"]) for item in payload["blockers"][:5]]
        next_actions = [
            bullet(build_next_action_text(item["title"]), item["citations"])
            for item in payload["next_actions"][:5]
        ]
        risks = [bullet(item["text"], item["citations"]) for item in payload["risk_tips"][:5]]
        citations = sorted({*payload["all_citations"]})
        summary = f"本周已完成 {len(done)} 项，进行中 {len(in_progress)} 项，阻塞 {len(blockers)} 项。"
        return WeeklyDigestPayload(
            summary=summary,
            done=done,
            in_progress=in_progress,
            blockers=blockers,
            next_actions=next_actions,
            risk_tips=risks,
            citations=citations,
        )


class TaskExtractionAgent:
    def __init__(self, runtime: AgentRuntime | MockAgentRuntime, timezone: str) -> None:
        self.runtime = runtime
        self.timezone = timezone
        self.fallback = MockAgentRuntime(get_settings())

    def extract(self, source_item: SourceItem, project_name: str, recent_titles: list[str]) -> ExtractionPayload:
        if isinstance(self.runtime, MockAgentRuntime):
            return self.runtime.extract(source_item)

        try:
            tzinfo = ZoneInfo(self.timezone)
        except Exception:
            tzinfo = timezone.utc

        today = datetime.now(tzinfo).strftime("%Y-%m-%d")
        system_prompt = (
            "You are TaskExtractionAgent for a Chinese software delivery team. "
            "Read the source, extract actionable tasks and decisions, and keep only what is supported by evidence. "
            "Return due_at in ISO-8601 when possible, otherwise null."
        )
        user_prompt = (
            f"Project: {project_name}\n"
            f"Today: {today}\n"
            f"Recent task titles: {recent_titles[:20]}\n"
            f"Source content:\n{source_item.content}\n"
            "Rules:\n"
            "- Extract only concrete tasks with a likely owner or action.\n"
            "- Evidence quotes must be short and copied from the source.\n"
            "- blocker_hints should contain only direct blockers.\n"
        )
        result = self.runtime.structured_call(system_prompt, user_prompt, ExtractionPayload)
        if not result.tasks and not result.decisions and not result.blocker_hints:
            return self.fallback.extract(source_item)
        return result


class SupervisorAgent:
    def __init__(self, runtime: AgentRuntime | MockAgentRuntime) -> None:
        self.runtime = runtime

    def resolve(self, existing_title: str, incoming_title: str) -> ConflictResolution:
        if isinstance(self.runtime, MockAgentRuntime):
            return self.runtime.resolve_conflict(existing_title, incoming_title)

        system_prompt = (
            "You are SupervisorAgent. Decide whether the incoming task should merge into an existing task, "
            "create a new task, or be sent to review."
        )
        user_prompt = (
            f"Existing task title: {existing_title}\n"
            f"Incoming task title: {incoming_title}\n"
            "Merge only when the work item is clearly the same."
        )
        return self.runtime.structured_call(system_prompt, user_prompt, ConflictResolution)


class ReporterAgent:
    def __init__(self, runtime: AgentRuntime | MockAgentRuntime) -> None:
        self.runtime = runtime
        self.fallback = MockAgentRuntime(get_settings())

    def _dedupe_bullets(
        self,
        items: list[ReportBulletPayload],
        excluded_texts: set[str] | None = None,
    ) -> list[ReportBulletPayload]:
        excluded_texts = excluded_texts or set()
        seen: set[str] = set()
        deduped: list[ReportBulletPayload] = []
        for item in items:
            normalized = normalize_report_text(item.text)
            if not normalized or normalized in excluded_texts or normalized in seen:
                continue
            seen.add(normalized)
            deduped.append(item)
        return deduped

    def _normalize_digest(self, digest: WeeklyDigestPayload, payload: dict[str, Any]) -> WeeklyDigestPayload:
        digest.done = self._dedupe_bullets(digest.done)
        digest.in_progress = self._dedupe_bullets(digest.in_progress)
        digest.blockers = self._dedupe_bullets(digest.blockers)

        in_progress_texts = {normalize_report_text(item.text) for item in digest.in_progress}
        digest.next_actions = self._dedupe_bullets(digest.next_actions, excluded_texts=in_progress_texts)
        if not digest.next_actions:
            digest.next_actions = [
                ReportBulletPayload(
                    text=build_next_action_text(item["title"]),
                    citations=item["citations"],
                )
                for item in payload.get("next_actions", [])[:5]
            ]
            digest.next_actions = self._dedupe_bullets(digest.next_actions, excluded_texts=in_progress_texts)

        digest.risk_tips = self._dedupe_bullets(digest.risk_tips)
        digest.citations = sorted(set((digest.citations or []) + payload.get("all_citations", [])))
        return digest

    def build_digest(self, payload: dict[str, Any]) -> WeeklyDigestPayload:
        if isinstance(self.runtime, MockAgentRuntime):
            return self.runtime.generate_report(payload)

        system_prompt = (
            "你是研发项目周报助手。请基于已确认任务生成中文周报。"
            "摘要、进行中、阻塞项、下周行动都要简洁清晰。"
            "阻塞项和下周行动必须带引用。"
            "下周行动不能与进行中逐字重复，如果是同一事项延续，请改写成行动表达。"
        )
        user_prompt = (
            "请仅基于下面这份已验证项目状态生成周报，不要虚构任务、负责人或阻塞。\n"
            f"{payload}\n"
            "要求：\n"
            "- 全部输出使用简体中文。\n"
            "- 摘要不要出现 source id、UUID 或英文解释句。\n"
            "- 下周行动与进行中不要重复原句。\n"
        )
        result = self.runtime.structured_call(system_prompt, user_prompt, WeeklyDigestPayload)
        if not result.summary.strip() or not contains_cjk(result.summary):
            return self.fallback.generate_report(payload)
        return self._normalize_digest(result, payload)


def build_runtime(model_setting: ModelSetting, settings: Settings | None = None) -> AgentRuntime | MockAgentRuntime:
    settings = settings or get_settings()
    if settings.agent_mock_mode:
        return MockAgentRuntime(settings)
    return AgentRuntime(model_setting, settings)
