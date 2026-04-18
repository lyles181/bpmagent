from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent


SOURCE_TYPES = [
    ("meeting_minutes", "会议纪要"),
    ("feishu_im", "飞书 IM"),
    ("email_body", "邮件正文"),
    ("prd_summary", "需求摘要"),
]

OWNERS = ["张三", "李四", "王五", "赵敏", "陈晨", "周宁"]
TOPICS = [
    "支付链路压测",
    "用户中心迁移",
    "风控规则回归",
    "结算账单修复",
    "搜索接口降耗",
    "日志平台治理",
    "活动报名页上线",
    "会员权益排查",
    "埋点方案补齐",
    "灰度发布预案",
    "告警策略更新",
    "成本分析周会",
]


def build_samples() -> dict[str, list[dict]]:
    train: list[dict] = []
    dev: list[dict] = []
    demo: list[dict] = []

    index = 0
    for source_type, source_name in SOURCE_TYPES:
        for topic in TOPICS:
            owner = OWNERS[index % len(OWNERS)]
            reviewer = OWNERS[(index + 1) % len(OWNERS)]
            due = f"2026-04-{(index % 12) + 18:02d}T18:00:00+08:00"
            sample = {
                "id": f"{source_type}-{index + 1:02d}",
                "source_type": source_type,
                "source_name": source_name,
                "difficulty": "explicit" if index % 5 else "ambiguous",
                "content": (
                    f"{source_name}：\n"
                    f"1. {owner}负责{topic}，本周五前完成。\n"
                    f"2. {reviewer}跟进联调结果并同步飞书群。\n"
                    f"3. 如依赖测试环境，需等待测试同学完成数据准备。\n"
                    f"4. 决定下周一回看上线结果。"
                ),
                "gold_tasks": [
                    {
                        "title": f"{owner}负责{topic}，本周五前完成。",
                        "owner": owner,
                        "due_at": due,
                        "priority": "medium" if index % 3 else "high",
                        "dependencies": ["等待测试同学完成数据准备"] if index % 4 == 0 else [],
                    },
                    {
                        "title": f"{reviewer}跟进联调结果并同步飞书群。",
                        "owner": reviewer,
                        "due_at": None,
                        "priority": "medium",
                        "dependencies": [],
                    },
                ],
                "gold_decisions": ["决定下周一回看上线结果。"],
                "gold_blockers": ["需等待测试同学完成数据准备。"] if index % 4 == 0 else [],
                "source_spans": [
                    "1. owner task",
                    "2. follow-up task",
                    "4. decision",
                ],
            }
            if len(train) < 32:
                train.append(sample)
            elif len(dev) < 8:
                dev.append(sample)
            else:
                demo.append(sample)
            index += 1
            if len(demo) == 8:
                return {"train": train, "dev": dev, "demo": demo}
    return {"train": train, "dev": dev, "demo": demo}


def main() -> None:
    data = build_samples()
    for split, items in data.items():
        path = ROOT / f"{split}.json"
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"wrote {len(items)} samples to {path}")


if __name__ == "__main__":
    main()
