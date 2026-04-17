from __future__ import annotations
import logging
from datetime import datetime
from pathlib import Path

from research_assistant.logging_utils import LOGGER_NAME
from research_assistant.models import ExtractionResult, ProcessingSettings, StoredPaper, SummaryDimension, SummaryResult
from research_assistant.ocr import OcrAdapter, PlaceholderOcrAdapter
from research_assistant.pdf_utils import count_pages, extract_text_markdown, sha256_of_bytes
from research_assistant.storage import Storage
from research_assistant.summarizer import OpenAICompatibleSummarizer, write_json


class PaperProcessingService:
    def __init__(self, storage: Storage, uploads_dir: Path, artifacts_dir: Path, ocr_adapter: OcrAdapter | None = None) -> None:
        self.storage = storage
        self.uploads_dir = uploads_dir
        self.artifacts_dir = artifacts_dir
        self.ocr_adapter = ocr_adapter or PlaceholderOcrAdapter()
        self.logger = logging.getLogger(LOGGER_NAME)

    def process_uploads(
        self,
        files: list[object],
        settings: ProcessingSettings,
        dimensions: list[SummaryDimension],
    ) -> list[SummaryResult]:
        settings.output_dir.mkdir(parents=True, exist_ok=True)
        self.logger.info(
            "Starting batch processing: files=%s model=%s extraction_mode=%s output_dir=%s dimensions=%s",
            len(files),
            settings.model_name,
            settings.extraction_mode,
            settings.output_dir,
            len(dimensions),
        )
        summarizer = OpenAICompatibleSummarizer(
            api_base=settings.api_base,
            api_key=settings.api_key,
            model_name=settings.model_name,
        )
        results: list[SummaryResult] = []
        for uploaded_file in files:
            results.append(self._process_uploaded_file(uploaded_file, summarizer, settings, dimensions))
        return results

    def regenerate_summary_for_paper(
        self,
        paper_id: int,
        settings: ProcessingSettings,
        dimensions: list[SummaryDimension],
    ) -> SummaryResult:
        summarizer = OpenAICompatibleSummarizer(
            api_base=settings.api_base,
            api_key=settings.api_key,
            model_name=settings.model_name,
        )
        paper = self.storage.get_paper(paper_id)
        if paper is None:
            raise ValueError(f"Paper {paper_id} was not found.")
        return self._generate_summary_for_paper(paper, summarizer, settings, dimensions)

    def _process_uploaded_file(
        self,
        uploaded_file: object,
        summarizer: OpenAICompatibleSummarizer,
        settings: ProcessingSettings,
        dimensions: list[SummaryDimension],
    ) -> SummaryResult:
        file_name = getattr(uploaded_file, "name")
        file_bytes = uploaded_file.getvalue()
        sha256 = sha256_of_bytes(file_bytes)
        upload_path = self.uploads_dir / f"{sha256}_{file_name}"
        if not upload_path.exists():
            upload_path.write_bytes(file_bytes)
        page_count = count_pages(upload_path)
        paper = self.storage.upsert_paper(file_name, upload_path, sha256, page_count)
        return self._generate_summary_for_paper(paper, summarizer, settings, dimensions)

    def _generate_summary_for_paper(
        self,
        paper: StoredPaper,
        summarizer: OpenAICompatibleSummarizer,
        settings: ProcessingSettings,
        dimensions: list[SummaryDimension],
    ) -> SummaryResult:
        paper_dir = self.artifacts_dir / paper.sha256
        paper_dir.mkdir(parents=True, exist_ok=True)
        markdown_path = paper_dir / "paper.md"
        summary_json_path = paper_dir / "summary.json"
        dimension_snapshot_path = paper_dir / "dimension_snapshot.json"
        run_meta_path = paper_dir / "run_meta.json"
        error_path = paper_dir / "error.txt"

        self.logger.info(
            "Generating summary: file_name=%s paper_id=%s dimensions=%s",
            paper.file_name,
            paper.paper_id,
            len(dimensions),
        )

        try:
            extraction = self._ensure_markdown(paper, markdown_path, settings)
            markdown = markdown_path.read_text(encoding="utf-8")

            summary = summarizer.summarize(file_name=paper.file_name, markdown=markdown, dimensions=dimensions)
            summary.markdown_path = str(markdown_path)
            summary.summary_json_path = str(summary_json_path)
            summary.dimension_snapshot_path = str(dimension_snapshot_path)
            summary.run_meta_path = str(run_meta_path)
            summary.extraction_source = extraction.source_type
            summary.quality_score = extraction.quality_score
            summary.page_count = extraction.page_count or paper.page_count

            write_json(
                summary_json_path,
                {
                    "file_name": summary.file_name,
                    "status": summary.status,
                    "error_message": summary.error_message,
                    "summary_fields": summary.summary_fields,
                    "dimension_snapshot_path": str(dimension_snapshot_path),
                    "markdown_path": str(markdown_path),
                    "extraction_source": summary.extraction_source,
                    "quality_score": summary.quality_score,
                    "page_count": summary.page_count,
                    "created_at": summary.created_at,
                },
            )
            write_json(dimension_snapshot_path, summary.dimension_snapshot)
            write_json(
                run_meta_path,
                {
                    "api_base": settings.api_base,
                    "model_name": settings.model_name,
                    "extraction_mode": settings.extraction_mode,
                    "dimension_count": len(dimensions),
                    "created_at": datetime.utcnow().isoformat(),
                },
            )
            if error_path.exists():
                error_path.unlink()

            self.storage.save_summary(paper.paper_id, summary)
            self.storage.save_artifact(paper.paper_id, "markdown", markdown_path, {"source_type": extraction.source_type})
            self.storage.save_artifact(paper.paper_id, "summary_json", summary_json_path)
            self.storage.save_artifact(paper.paper_id, "dimension_snapshot", dimension_snapshot_path)
            self.storage.save_artifact(paper.paper_id, "run_meta", run_meta_path)
            self.logger.info(
                "Paper processed successfully: file_name=%s paper_id=%s summary_json=%s",
                paper.file_name,
                paper.paper_id,
                summary.summary_json_path,
            )
            return summary
        except Exception as exc:  # noqa: BLE001
            self.logger.exception(
                "Paper processing failed: file_name=%s sha256=%s paper_id=%s",
                paper.file_name,
                paper.sha256,
                paper.paper_id,
            )
            error_path.write_text(f"{type(exc).__name__}: {exc}", encoding="utf-8")
            failure = SummaryResult(
                file_name=paper.file_name,
                status="failed",
                error_message=str(exc),
                markdown_path=str(markdown_path) if markdown_path.exists() else "",
                summary_json_path=str(summary_json_path),
                dimension_snapshot_path=str(dimension_snapshot_path),
                run_meta_path=str(run_meta_path),
                page_count=paper.page_count,
                dimension_snapshot=[dimension.as_dict() for dimension in dimensions],
            )
            self.storage.save_summary(paper.paper_id, failure)
            self.storage.save_artifact(paper.paper_id, "error", error_path)
            return failure

    def _ensure_markdown(self, paper: StoredPaper, markdown_path: Path, settings: ProcessingSettings) -> ExtractionResult:
        if markdown_path.exists() and markdown_path.read_text(encoding="utf-8").strip():
            self.logger.info("Reusing existing markdown: file_name=%s markdown_path=%s", paper.file_name, markdown_path)
            return ExtractionResult(
                markdown=markdown_path.read_text(encoding="utf-8"),
                source_type="cached_markdown",
                quality_score=1.0,
                page_count=paper.page_count,
                warnings=[],
            )

        extraction = extract_text_markdown(paper.original_path)
        use_ocr = settings.extraction_mode == "ocr_only"
        if settings.extraction_mode == "auto" and extraction.quality_score < 0.5:
            use_ocr = True
        self.logger.info(
            "Extraction decision: file_name=%s source=%s quality_score=%.3f use_ocr=%s",
            paper.file_name,
            extraction.source_type,
            extraction.quality_score,
            use_ocr,
        )
        if use_ocr:
            extraction = self.ocr_adapter.extract(paper.original_path)
            if extraction.page_count == 0:
                extraction.page_count = paper.page_count

        markdown_path.write_text(extraction.markdown, encoding="utf-8")
        return extraction
