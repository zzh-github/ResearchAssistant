from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from research_assistant.config import AppConfig
from research_assistant.dimensions import (
    generate_dimension_key,
    load_summary_profile,
    reset_summary_profile,
    save_summary_profile,
)
from research_assistant.exporters import build_dataframe, export_markdown_bundle, export_table
from research_assistant.logging_utils import read_recent_logs, setup_logging
from research_assistant.models import ProcessingSettings, SummaryDimension, SummaryProfile
from research_assistant.service import PaperProcessingService
from research_assistant.storage import Storage


def run_app() -> None:
    root = Path.cwd()
    config = AppConfig.from_root(root)
    config.ensure_directories()
    setup_logging(config.log_path)

    if not config.summary_dimensions_path.exists():
        save_summary_profile(config.summary_dimensions_path, load_summary_profile(config.summary_dimensions_path))

    storage = Storage(config.database_path)
    service = PaperProcessingService(storage, config.uploads_dir, config.artifacts_dir)

    st.set_page_config(page_title="AI 科研助手", layout="wide")
    st.markdown(
        """
        <style>
        div[data-testid="stVerticalBlock"]:has(> div > div > div[data-testid="dimension-panel-anchor"]) p,
        div[data-testid="stVerticalBlock"]:has(> div > div > div[data-testid="dimension-panel-anchor"]) label,
        div[data-testid="stVerticalBlock"]:has(> div > div > div[data-testid="dimension-panel-anchor"]) button,
        div[data-testid="stVerticalBlock"]:has(> div > div > div[data-testid="dimension-panel-anchor"]) input,
        div[data-testid="stVerticalBlock"]:has(> div > div > div[data-testid="dimension-panel-anchor"]) textarea,
        div[data-testid="stVerticalBlock"]:has(> div > div > div[data-testid="dimension-panel-anchor"]) [data-testid="stMarkdownContainer"] {
            font-size: 0.92rem !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div > div > div[data-testid="dimension-panel-anchor"]) h3 {
            font-size: 1rem !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div > div > div[data-testid="dimension-panel-anchor"]) .stCaption {
            font-size: 0.82rem !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.title("AI 科研助手")
    st.caption("批量上传论文 PDF，首次生成 Markdown 后长期复用；后续重新生成仅覆盖总结结果。")

    profile = load_summary_profile(config.summary_dimensions_path)
    _sync_dimension_state(profile)

    settings, uploaded_files, run_button = _render_sidebar(config)

    current_profile = SummaryProfile(dimensions=_state_dimensions())
    active_dimensions = current_profile.enabled_dimensions()
    records = storage.list_results()
    frame = build_dataframe(records, active_dimensions)

    main_col, right_col = st.columns([3.1, 0.9], gap="large")

    with main_col:
        _render_center_panel(frame, active_dimensions, config, service, settings, uploaded_files, run_button)

    with right_col:
        right_panel = st.container(height=980, border=False)
        with right_panel:
            _render_right_panel(config)


def _render_sidebar(config: AppConfig) -> tuple[ProcessingSettings, list[object], bool]:
    with st.sidebar:
        st.subheader("处理配置")
        st.caption(f"日志文件：{config.log_path}")
        api_base = st.text_input("API Base URL", value="https://ark.cn-beijing.volces.com/api/v3")
        api_key = st.text_input("API Key", type="password", value="45434935-1a37-4bdb-a976-cfa2cd11bbc4")
        model_name = st.text_input("Model Name", value="doubao-seed-1-6-flash-250828")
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
        st.info("已存在的 `paper.md` 不会因重新生成总结或修改 OCR 策略而重建。")

    settings = ProcessingSettings(
        api_base=api_base.strip(),
        api_key=api_key.strip(),
        model_name=model_name.strip(),
        extraction_mode=extraction_mode,
        output_dir=Path(output_dir_text).expanduser(),
    )
    return settings, uploaded_files, run_button


def _render_center_panel(
    frame: pd.DataFrame,
    active_dimensions: list[SummaryDimension],
    config: AppConfig,
    service: PaperProcessingService,
    settings: ProcessingSettings,
    uploaded_files: list[object],
    run_button: bool,
) -> None:
    if run_button:
        if not uploaded_files:
            st.warning("请先上传至少一个 PDF 文件。")
        elif not settings.api_key:
            st.warning("请填写 API Key。")
        elif not active_dimensions:
            st.warning("请至少添加一个当前维度。")
        else:
            with st.spinner("正在处理论文，请稍候..."):
                service.process_uploads(uploaded_files, settings, active_dimensions)
            st.success("本批论文处理完成，结果已刷新。")
            st.rerun()

    st.subheader("论文结果总表")
    filter_col1, filter_col2 = st.columns([2, 1])
    search_text = filter_col1.text_input("搜索文件名 / 总结内容", value="")
    status_options = ["全部"] + sorted([status for status in frame["status"].dropna().unique().tolist() if status])
    status_filter = filter_col2.selectbox("按状态筛选", options=status_options)
    filtered_frame = _filter_dataframe(frame, search_text, status_filter, active_dimensions)

    display_columns = ["file_name", "status"] + [dimension.key for dimension in active_dimensions]
    display_frame = filtered_frame[display_columns].rename(
        columns={
            "file_name": "文件名",
            "status": "状态",
            **{dimension.key: dimension.label for dimension in active_dimensions},
        }
    )
    st.dataframe(display_frame, use_container_width=True, hide_index=True, height=420)

    failed_rows = filtered_frame[filtered_frame["status"].fillna("") == "failed"]
    if not failed_rows.empty:
        st.error(f"当前视图中有 {len(failed_rows)} 篇论文处理失败。")
        with st.expander("最近日志", expanded=False):
            recent_logs = read_recent_logs(config.log_path)
            if recent_logs:
                st.code(recent_logs, language="text")
            else:
                st.info("当前还没有日志内容。")

    export_col1, export_col2 = st.columns([1, 1])
    if export_col1.button("导出 CSV/XLSX", use_container_width=True):
        csv_path, xlsx_path = export_table(filtered_frame, active_dimensions, settings.output_dir)
        st.success(f"已导出到 {csv_path} 和 {xlsx_path}")
    if export_col2.button("导出 Markdown", use_container_width=True):
        markdown_path = export_markdown_bundle(filtered_frame.to_dict(orient="records"), active_dimensions, settings.output_dir)
        st.success(f"已导出到 {markdown_path}")

    st.subheader("单篇详情")
    if filtered_frame.empty:
        st.info("当前没有可展示的论文结果。")
        return

    options = {
        f"{row['file_name']} | {row.get('status') or 'unknown'}": row
        for _, row in filtered_frame.iterrows()
    }
    selected_label = st.selectbox("选择论文", options=list(options.keys()))
    selected_row = options[selected_label]

    action_col1, action_col2 = st.columns([1, 2])
    if action_col1.button("重新生成当前论文", use_container_width=True):
        if not settings.api_key:
            st.warning("重新生成前请填写 API Key。")
        elif not active_dimensions:
            st.warning("请至少添加一个当前维度。")
        else:
            with st.spinner("正在重新生成总结，请稍候..."):
                service.regenerate_summary_for_paper(int(selected_row["paper_id"]), settings, active_dimensions)
            st.success("当前论文已重新生成，Markdown 已复用。")
            st.rerun()

    detail_left, detail_right = st.columns(2, gap="large")
    with detail_left:
        st.markdown("### 总结结果")
        for dimension in active_dimensions:
            st.markdown(f"**{dimension.label}**")
            st.write(selected_row.get(dimension.key, ""))
        if selected_row.get("error_message"):
            st.markdown("### 最近错误")
            st.error(selected_row.get("error_message", ""))
        st.markdown("### 当前维度快照")
        for item in selected_row.get("dimension_snapshot", []):
            st.write(f"{item.get('label', '')} ({item.get('key', '')})")
    with detail_right:
        st.markdown("### Markdown 原文")
        markdown_path = selected_row.get("markdown_path")
        if markdown_path and Path(markdown_path).exists():
            st.code(Path(markdown_path).read_text(encoding="utf-8"), language="markdown")
        else:
            st.info("当前还没有可用的 Markdown 原文。")


def _render_right_panel(config: AppConfig) -> None:
    st.markdown('<div data-testid="dimension-panel-anchor"></div>', unsafe_allow_html=True)
    st.subheader("总结维度")
    st.caption("只有“当前维度”会参与总结；保存配置后，对新处理或重新生成生效。")

    with st.container(border=True):
        st.markdown("### 创建新总结维度")
        create_col1, create_col2 = st.columns([1, 1])
        new_label = create_col1.text_input("维度名称")
        new_description = create_col2.text_input("维度描述")
        action_col1, action_col2 = st.columns([1, 1])
        if action_col1.button("创建维度", use_container_width=True):
            if not new_label.strip():
                st.warning("请输入维度名称。")
            else:
                dimensions = st.session_state["dimension_editor"]
                existing_keys = {item["key"] for item in dimensions}
                dimensions.append(
                    {
                        "key": generate_dimension_key(new_label, existing_keys),
                        "label": new_label.strip(),
                        "description": new_description.strip() or "请根据论文内容总结该维度。",
                        "enabled": True,
                        "is_default": False,
                    }
                )
                st.success("新维度已创建，并已加入当前维度。")
                st.rerun()
        if action_col2.button("保存配置", use_container_width=True):
            save_summary_profile(config.summary_dimensions_path, SummaryProfile(dimensions=_state_dimensions()))
            st.success("维度配置已保存。")

        reset_col1, reset_col2 = st.columns([1, 1])
        if reset_col1.button("恢复默认", use_container_width=True):
            profile = reset_summary_profile(config.summary_dimensions_path)
            st.session_state["dimension_editor"] = [dimension.as_dict() for dimension in profile.dimensions]
            st.success("已恢复默认维度配置。")
            st.rerun()
        reset_col2.caption("恢复默认不会删除已有论文结果。")

    active_items = [item for item in st.session_state["dimension_editor"] if item["enabled"]]
    inactive_items = [item for item in st.session_state["dimension_editor"] if not item["enabled"]]

    with st.container(border=True):
        st.markdown("### 当前维度")
        st.caption("这些维度会参与 prompt 和结果表展示。")
        if not active_items:
            st.info("当前还没有启用维度。")
        for item in active_items:
            _render_dimension_row(item, activate=False)

    with st.container(border=True):
        st.markdown("### 添加维度")
        st.caption("这些维度已存在，但当前不参与总结。")
        if not inactive_items:
            st.info("当前没有可添加维度。")
        for item in inactive_items:
            _render_dimension_row(item, activate=True)


def _render_dimension_row(item: dict, activate: bool) -> None:
    row_col1, row_col2, row_col3 = st.columns([0.85, 3.2, 1.55], gap="small")
    button_label = "＋" if activate else "－"
    button_help = "添加到当前维度" if activate else "从当前维度移除"
    if row_col1.button(button_label, key=f"toggle_{item['key']}_{'add' if activate else 'remove'}", help=button_help, use_container_width=True):
        _set_dimension_enabled(item["key"], activate)
        st.rerun()
    row_col2.markdown(
        (
            "<div style='padding-top:0.35rem; white-space:nowrap; overflow:hidden; "
            "text-overflow:ellipsis;' title='{title}'>{label}</div>"
        ).format(title=item["label"], label=item["label"]),
        unsafe_allow_html=True,
    )
    with row_col3.popover("设置", use_container_width=True):
        st.text_input("显示名称", value=item["label"], key=f"edit_label_{item['key']}")
        st.text_area("维度描述", value=item["description"], key=f"edit_desc_{item['key']}", height=120)
        st.caption(f"内部 key：`{item['key']}`")
        if st.button("应用修改", key=f"apply_edit_{item['key']}", use_container_width=True):
            _update_dimension_text(item["key"])
            st.rerun()


def _set_dimension_enabled(key: str, enabled: bool) -> None:
    for item in st.session_state["dimension_editor"]:
        if item["key"] == key:
            item["enabled"] = enabled
            return


def _update_dimension_text(key: str) -> None:
    label_value = st.session_state.get(f"edit_label_{key}", "").strip()
    desc_value = st.session_state.get(f"edit_desc_{key}", "").strip()
    for item in st.session_state["dimension_editor"]:
        if item["key"] == key:
            item["label"] = label_value or item["key"]
            item["description"] = desc_value or "请根据论文内容总结该维度。"
            return


def _sync_dimension_state(profile: SummaryProfile) -> None:
    if "dimension_editor" not in st.session_state:
        st.session_state["dimension_editor"] = [dimension.as_dict() for dimension in profile.dimensions]


def _state_dimensions() -> list[SummaryDimension]:
    return [
        SummaryDimension(
            key=item["key"],
            label=item["label"].strip() or item["key"],
            description=item["description"].strip() or "请根据论文内容总结该维度。",
            enabled=bool(item["enabled"]),
            is_default=bool(item["is_default"]),
        )
        for item in st.session_state["dimension_editor"]
    ]


def _filter_dataframe(
    frame: pd.DataFrame,
    search_text: str,
    status_filter: str,
    dimensions: list[SummaryDimension],
) -> pd.DataFrame:
    filtered = frame.copy()
    if search_text:
        needle = search_text.lower()
        mask = filtered["file_name"].fillna("").str.lower().str.contains(needle)
        for dimension in dimensions:
            mask = mask | filtered[dimension.key].fillna("").astype(str).str.lower().str.contains(needle)
        filtered = filtered[mask]
    if status_filter != "全部":
        filtered = filtered[filtered["status"].fillna("") == status_filter]
    return filtered.reset_index(drop=True)
