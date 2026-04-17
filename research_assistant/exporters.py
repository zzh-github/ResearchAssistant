from __future__ import annotations

from pathlib import Path

import pandas as pd


EXPORT_COLUMNS = [
    "file_name",
    "title",
    "year",
    "research_problem",
    "method",
    "experiment_setup",
    "main_results",
    "innovations",
    "limitations",
    "reproducibility",
    "keywords",
    "one_paragraph_summary",
    "status",
    "error_message",
]


def build_dataframe(records: list[dict]) -> pd.DataFrame:
    frame = pd.DataFrame(records)
    for column in EXPORT_COLUMNS + ["markdown_path", "summary_json_path", "paper_id"]:
        if column not in frame.columns:
            frame[column] = ""
    if frame.empty:
        frame = pd.DataFrame(columns=EXPORT_COLUMNS + ["markdown_path", "summary_json_path", "paper_id"])
    return frame


def export_table(frame: pd.DataFrame, output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "paper_summaries.csv"
    xlsx_path = output_dir / "paper_summaries.xlsx"
    export_frame = frame[EXPORT_COLUMNS]
    export_frame.to_csv(csv_path, index=False, encoding="utf-8-sig")
    export_frame.to_excel(xlsx_path, index=False)
    return csv_path, xlsx_path


def export_markdown_bundle(records: list[dict], output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    md_path = output_dir / "paper_summaries.md"
    lines = ["# Paper Summaries", ""]
    for record in records:
        lines.append(f"## {record.get('title') or record.get('file_name')}")
        lines.append("")
        for key in EXPORT_COLUMNS:
            value = record.get(key, "")
            lines.append(f"**{key}**: {value}")
            lines.append("")
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return md_path
