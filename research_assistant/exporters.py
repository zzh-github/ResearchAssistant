from __future__ import annotations

from pathlib import Path

import pandas as pd

from research_assistant.models import SummaryDimension


FIXED_EXPORT_COLUMNS = ["file_name", "status", "error_message"]


def build_dataframe(records: list[dict], dimensions: list[SummaryDimension]) -> pd.DataFrame:
    rows: list[dict] = []
    for record in records:
        row = {
            "paper_id": record.get("paper_id", ""),
            "file_name": record.get("file_name", ""),
            "status": record.get("status", ""),
            "error_message": record.get("error_message", ""),
            "markdown_path": record.get("markdown_path", ""),
            "summary_json_path": record.get("summary_json_path", ""),
            "dimension_snapshot_path": record.get("dimension_snapshot_path", ""),
            "run_meta_path": record.get("run_meta_path", ""),
            "summary_fields": record.get("summary_fields", {}),
            "dimension_snapshot": record.get("dimension_snapshot", []),
        }
        summary_fields = record.get("summary_fields", {}) or {}
        for dimension in dimensions:
            row[dimension.key] = summary_fields.get(dimension.key, "")
        rows.append(row)

    column_order = ["paper_id", "file_name", "status", "error_message"] + [dimension.key for dimension in dimensions]
    if not rows:
        return pd.DataFrame(columns=column_order + ["markdown_path", "summary_json_path", "dimension_snapshot_path", "run_meta_path", "summary_fields", "dimension_snapshot"])
    frame = pd.DataFrame(rows)
    for column in column_order + ["markdown_path", "summary_json_path", "dimension_snapshot_path", "run_meta_path", "summary_fields", "dimension_snapshot"]:
        if column not in frame.columns:
            frame[column] = ""
    return frame


def export_table(frame: pd.DataFrame, dimensions: list[SummaryDimension], output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "paper_summaries.csv"
    xlsx_path = output_dir / "paper_summaries.xlsx"
    export_frame = frame[FIXED_EXPORT_COLUMNS + [dimension.key for dimension in dimensions]].rename(
        columns={dimension.key: dimension.label for dimension in dimensions}
    )
    export_frame = export_frame.rename(columns={"file_name": "文件名", "status": "状态", "error_message": "错误信息"})
    export_frame.to_csv(csv_path, index=False, encoding="utf-8-sig")
    export_frame.to_excel(xlsx_path, index=False)
    return csv_path, xlsx_path


def export_markdown_bundle(records: list[dict], dimensions: list[SummaryDimension], output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    md_path = output_dir / "paper_summaries.md"
    lines = ["# Paper Summaries", ""]
    for record in records:
        lines.append(f"## {record.get('file_name')}")
        lines.append("")
        lines.append(f"**状态**: {record.get('status', '')}")
        lines.append("")
        if record.get("error_message"):
            lines.append(f"**错误信息**: {record.get('error_message', '')}")
            lines.append("")
        for dimension in dimensions:
            lines.append(f"**{dimension.label}**: {record.get(dimension.key, '')}")
            lines.append("")
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return md_path
