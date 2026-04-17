from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from research_assistant.config import AppConfig
from research_assistant.exporters import EXPORT_COLUMNS, build_dataframe, export_markdown_bundle, export_table
from research_assistant.logging_utils import read_recent_logs, setup_logging
from research_assistant.models import ProcessingSettings
from research_assistant.service import PaperProcessingService
from research_assistant.storage import Storage


TABLE_LABELS = {
    "file_name": "文件名",
    "title": "标题",
    "year": "年份",
    "research_problem": "研究问题",
    "method": "核心方法",
    "experiment_setup": "实验设置",
    "main_results": "主要结果",
    "innovations": "创新点",
    "limitations": "局限性",
    "reproducibility": "可复现性",
    "keywords": "关键词",
    "one_paragraph_summary": "一句话总结",
    "status": "状态",
    "error_message": "错误信息",
}


def run_app() -> None:
    root = Path.cwd()
    config = AppConfig.from_root(root)
    config.ensure_directories()
    setup_logging(config.log_path)

    storage = Storage(config.database_path)
    service = PaperProcessingService(storage, config.uploads_dir, config.artifacts_dir)

    st.set_page_config(page_title="AI 科研助手", layout="wide")
    st.title("AI 科研助手")
    st.caption("批量上传论文 PDF，抽取文本或 OCR 后生成结构化总结，并以表格形式集中查看。")

    with st.sidebar:
        st.subheader("配置")
        st.caption(f"日志文件: {config.log_path}")
        api_base = st.text_input("API Base URL", value="https://ark.cn-beijing.volces.com/api/v3")
        api_key = st.text_input("API Key", type="password")
        model_name = st.text_input("Model Name", value="xxx")
        extraction_mode = st.selectbox(
            "PDF 解析策略",
            options=["auto", "text_only", "ocr_only"],
            format_func=lambda value: {
                "auto": "自动选择",
                "text_only": "仅文本抽取",
                "ocr_only": "仅 OCR",
            }[value],
        )
        output_dir_text = st.text_input("导出目录", value=str(config.exports_dir))
        uploaded_files = st.file_uploader("上传 PDF 文件", type=["pdf"], accept_multiple_files=True)
        run_button = st.button("开始处理", type="primary", use_container_width=True)

    if run_button:
        if not uploaded_files:
            st.warning("请先上传至少一个 PDF 文件。")
        elif not api_key:
            st.warning("请填写 API Key。")
        else:
            settings = ProcessingSettings(
                api_base=api_base.strip(),
                api_key=api_key.strip(),
                model_name=model_name.strip(),
                extraction_mode=extraction_mode,
                output_dir=Path(output_dir_text).expanduser(),
            )
            with st.spinner("正在处理论文，请稍候..."):
                service.process_uploads(uploaded_files, settings)
            st.success("本批论文处理完成，结果已写入表格。")

    all_records = storage.list_results()
    frame = build_dataframe(all_records)

    st.subheader("论文结果总表")
    filter_col1, filter_col2, filter_col3 = st.columns([2, 1, 1])
    search_text = filter_col1.text_input("搜索标题/关键词/方法", value="")
    year_filter = filter_col2.text_input("按年份筛选", value="")
    status_options = ["全部"] + sorted([status for status in frame["status"].dropna().unique().tolist() if status])
    status_filter = filter_col3.selectbox("按状态筛选", options=status_options)

    filtered_frame = _filter_dataframe(frame, search_text, year_filter, status_filter)

    display_columns = [column for column in EXPORT_COLUMNS if column != "error_message"]
    display_frame = filtered_frame[display_columns].rename(columns=TABLE_LABELS)
    st.dataframe(display_frame, use_container_width=True, hide_index=True, height=520)

    failed_rows = filtered_frame[filtered_frame["status"].fillna("") == "failed"]
    if not failed_rows.empty:
        st.error(f"当前视图中有 {len(failed_rows)} 篇论文处理失败。完整堆栈请查看日志文件。")
        with st.expander("最近日志", expanded=False):
            recent_logs = read_recent_logs(config.log_path)
            if recent_logs:
                st.code(recent_logs, language="text")
            else:
                st.info("当前还没有日志内容。")

    export_col1, export_col2, export_col3 = st.columns([1, 1, 2])
    if export_col1.button("导出 CSV/XLSX", use_container_width=True):
        csv_path, xlsx_path = export_table(filtered_frame, Path(output_dir_text).expanduser())
        st.success(f"已导出到 {csv_path} 和 {xlsx_path}")
    if export_col2.button("导出 Markdown", use_container_width=True):
        markdown_path = export_markdown_bundle(filtered_frame.to_dict(orient="records"), Path(output_dir_text).expanduser())
        st.success(f"已导出到 {markdown_path}")

    st.subheader("单篇详情")
    if filtered_frame.empty:
        st.info("当前没有可展示的论文结果。")
        return

    options = {
        f"{row['file_name']} | {row.get('title') or '未提取标题'} | {row.get('status') or 'unknown'}": row
        for _, row in filtered_frame.iterrows()
    }
    selected_label = st.selectbox("选择论文", options=list(options.keys()))
    selected_row = options[selected_label]

    detail_left, detail_right = st.columns(2)
    with detail_left:
        st.markdown("### 结构化总结")
        for column in EXPORT_COLUMNS:
            st.markdown(f"**{TABLE_LABELS.get(column, column)}**")
            st.write(selected_row.get(column, ""))
    with detail_right:
        st.markdown("### Markdown 原文")
        markdown_path = selected_row.get("markdown_path")
        if markdown_path and Path(markdown_path).exists():
            st.code(Path(markdown_path).read_text(encoding="utf-8"), language="markdown")
        else:
            st.info("当前没有可用的 Markdown 原文。")


def _filter_dataframe(frame: pd.DataFrame, search_text: str, year_filter: str, status_filter: str) -> pd.DataFrame:
    filtered = frame.copy()
    if search_text:
        needle = search_text.lower()
        mask = (
            filtered["title"].fillna("").str.lower().str.contains(needle)
            | filtered["keywords"].fillna("").str.lower().str.contains(needle)
            | filtered["method"].fillna("").str.lower().str.contains(needle)
        )
        filtered = filtered[mask]
    if year_filter:
        filtered = filtered[filtered["year"].fillna("").astype(str).str.contains(year_filter.strip(), regex=False)]
    if status_filter != "全部":
        filtered = filtered[filtered["status"].fillna("") == status_filter]
    filtered = filtered.reset_index(drop=True)
    return filtered
