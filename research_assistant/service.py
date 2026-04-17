from __future__ import annotations

import logging
from pathlib import Path

from research_assistant.logging_utils import LOGGER_NAME
from research_assistant.models import PaperSummary, ProcessingSettings
from research_assistant.ocr import OcrAdapter, PlaceholderOcrAdapter
from research_assistant.pdf_utils import count_pages, extract_text_markdown, sha256_of_bytes
from research_assistant.storage import Storage
from research_assistant.summarizer import OpenAICompatibleSummarizer, write_summary_json


class PaperProcessingService:
    def __init__(self, storage: Storage, uploads_dir: Path, artifacts_dir: Path, ocr_adapter: OcrAdapter | None = None) -> None:
        self.storage = storage
        self.uploads_dir = uploads_dir
        self.artifacts_dir = artifacts_dir
        self.ocr_adapter = ocr_adapter or PlaceholderOcrAdapter()
        self.logger = logging.getLogger(LOGGER_NAME)

    def process_uploads(self, files: list[object], settings: ProcessingSettings) -> list[PaperSummary]:
        settings.output_dir.mkdir(parents=True, exist_ok=True)
        self.logger.info(
            "Starting batch processing: files=%s model=%s extraction_mode=%s output_dir=%s",
            len(files),
            settings.model_name,
            settings.extraction_mode,
            settings.output_dir,
        )
        summarizer = OpenAICompatibleSummarizer(
            api_base=settings.api_base,
            api_key=settings.api_key,
            model_name=settings.model_name,
        )
        results: list[PaperSummary] = []
        for uploaded_file in files:
            results.append(self._process_single(uploaded_file, summarizer, settings))
        return results

    def _process_single(
        self,
        uploaded_file: object,
        summarizer: OpenAICompatibleSummarizer,
        settings: ProcessingSettings,
    ) -> PaperSummary:
        file_name = getattr(uploaded_file, "name")
        file_bytes = uploaded_file.getvalue()
        sha256 = sha256_of_bytes(file_bytes)
        upload_path = self.uploads_dir / f"{sha256}_{file_name}"
        upload_path.write_bytes(file_bytes)
        page_count = count_pages(upload_path)
        stored = self.storage.upsert_paper(file_name, upload_path, sha256, page_count)
        self.logger.info(
            "Processing paper: file_name=%s sha256=%s page_count=%s",
            file_name,
            sha256,
            page_count,
        )

        try:
            extraction = extract_text_markdown(upload_path)
            use_ocr = settings.extraction_mode == "ocr_only"
            if settings.extraction_mode == "auto" and extraction.quality_score < 0.5:
                use_ocr = True
            self.logger.info(
                "Extraction decision: file_name=%s source=%s quality_score=%.3f use_ocr=%s",
                file_name,
                extraction.source_type,
                extraction.quality_score,
                use_ocr,
            )
            if use_ocr:
                extraction = self.ocr_adapter.extract(upload_path)
                if extraction.page_count == 0:
                    extraction.page_count = page_count

            paper_dir = self.artifacts_dir / sha256
            paper_dir.mkdir(parents=True, exist_ok=True)
            markdown_path = paper_dir / "paper.md"
            markdown_path.write_text(extraction.markdown, encoding="utf-8")

            summary = summarizer.summarize(file_name=file_name, markdown=extraction.markdown)
            summary.markdown_path = str(markdown_path)
            summary.summary_json_path = str(paper_dir / "summary.json")
            summary.extraction_source = extraction.source_type
            summary.quality_score = extraction.quality_score
            summary.page_count = extraction.page_count or page_count

            write_summary_json(Path(summary.summary_json_path), summary)
            self.storage.save_summary(stored.paper_id, summary)
            self.storage.save_artifact(stored.paper_id, "markdown", markdown_path, {"source_type": extraction.source_type})
            self.storage.save_artifact(stored.paper_id, "summary_json", Path(summary.summary_json_path))
            self.logger.info(
                "Paper processed successfully: file_name=%s paper_id=%s summary_json=%s",
                file_name,
                stored.paper_id,
                summary.summary_json_path,
            )
            return summary
        except Exception as exc:  # noqa: BLE001
            self.logger.exception(
                "Paper processing failed: file_name=%s sha256=%s paper_id=%s",
                file_name,
                sha256,
                stored.paper_id,
            )
            failure = PaperSummary(
                file_name=file_name,
                status="failed",
                error_message=str(exc),
                page_count=page_count,
            )
            self.storage.save_summary(stored.paper_id, failure)
            return failure
