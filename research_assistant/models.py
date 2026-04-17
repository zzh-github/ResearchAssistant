from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class ExtractionResult:
    markdown: str
    source_type: str
    quality_score: float
    page_count: int
    warnings: list[str] = field(default_factory=list)


@dataclass(slots=True)
class PaperSummary:
    file_name: str
    title: str = ""
    year: str = ""
    research_problem: str = ""
    method: str = ""
    experiment_setup: str = ""
    main_results: str = ""
    innovations: str = ""
    limitations: str = ""
    reproducibility: str = ""
    keywords: str = ""
    one_paragraph_summary: str = ""
    status: str = "pending"
    error_message: str = ""
    markdown_path: str = ""
    summary_json_path: str = ""
    extraction_source: str = ""
    quality_score: float = 0.0
    page_count: int = 0
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def as_record(self) -> dict[str, Any]:
        return {
            "file_name": self.file_name,
            "title": self.title,
            "year": self.year,
            "research_problem": self.research_problem,
            "method": self.method,
            "experiment_setup": self.experiment_setup,
            "main_results": self.main_results,
            "innovations": self.innovations,
            "limitations": self.limitations,
            "reproducibility": self.reproducibility,
            "keywords": self.keywords,
            "one_paragraph_summary": self.one_paragraph_summary,
            "status": self.status,
            "error_message": self.error_message,
            "markdown_path": self.markdown_path,
            "summary_json_path": self.summary_json_path,
            "extraction_source": self.extraction_source,
            "quality_score": self.quality_score,
            "page_count": self.page_count,
            "created_at": self.created_at,
        }


@dataclass(slots=True)
class StoredPaper:
    paper_id: int
    file_name: str
    original_path: Path
    sha256: str
    page_count: int
    created_at: str


@dataclass(slots=True)
class ProcessingSettings:
    api_base: str
    api_key: str
    model_name: str
    extraction_mode: str
    output_dir: Path
