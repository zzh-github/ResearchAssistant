from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from pypinyin import lazy_pinyin

from research_assistant.models import SummaryDimension, SummaryProfile


DEFAULT_DIMENSIONS: list[SummaryDimension] = [
    SummaryDimension("title", "标题", "提取论文标题。", True, True),
    SummaryDimension("year", "年份", "提取论文年份，无法确定时留空。", True, True),
    SummaryDimension("research_problem", "研究问题", "总结论文试图解决的核心问题。", True, True),
    SummaryDimension("method", "核心方法", "总结论文提出或采用的核心方法。", True, True),
    SummaryDimension("experiment_setup", "实验设置", "总结数据集、实验任务、评测设置和基线。", True, True),
    SummaryDimension("main_results", "主要结果", "总结实验结果和关键结论。", True, True),
    SummaryDimension("innovations", "创新点", "总结论文最主要的创新贡献。", True, True),
    SummaryDimension("limitations", "局限性", "总结论文中提到或文本可支持的局限性。", True, True),
    SummaryDimension("reproducibility", "可复现性", "总结实现、数据、代码和复现相关信息。", True, True),
    SummaryDimension("keywords", "关键词", "提取 3-8 个关键词，使用逗号分隔。", True, True),
    SummaryDimension("one_paragraph_summary", "一句话总结", "用一小段话总结论文核心内容。", True, True),
]


def default_summary_profile() -> SummaryProfile:
    return SummaryProfile(dimensions=[SummaryDimension(**dimension.as_dict()) for dimension in DEFAULT_DIMENSIONS])


def load_summary_profile(path: Path) -> SummaryProfile:
    if not path.exists():
        return default_summary_profile()
    payload = json.loads(path.read_text(encoding="utf-8"))
    dimensions = [SummaryDimension(**item) for item in payload.get("dimensions", [])]
    if not dimensions:
        return default_summary_profile()
    return SummaryProfile(dimensions=dimensions, updated_at=payload.get("updated_at", datetime.utcnow().isoformat()))


def save_summary_profile(path: Path, profile: SummaryProfile) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    profile.updated_at = datetime.utcnow().isoformat()
    path.write_text(json.dumps(profile.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


def reset_summary_profile(path: Path) -> SummaryProfile:
    profile = default_summary_profile()
    save_summary_profile(path, profile)
    return profile


def generate_dimension_key(label: str, existing_keys: set[str]) -> str:
    base_parts = lazy_pinyin(label.strip())
    base = "_".join(part for part in base_parts if part).lower()
    base = re.sub(r"[^a-z0-9_]+", "_", base)
    base = re.sub(r"_+", "_", base).strip("_")
    if not base:
        base = "field"
    if base[0].isdigit():
        base = f"field_{base}"

    candidate = base
    index = 2
    while candidate in existing_keys:
        candidate = f"{base}_{index}"
        index += 1
    return candidate
