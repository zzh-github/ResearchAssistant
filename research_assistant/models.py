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
class SummaryDimension:
    key: str
    label: str
    description: str
    enabled: bool = True
    is_default: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "description": self.description,
            "enabled": self.enabled,
            "is_default": self.is_default,
        }


@dataclass(slots=True)
class SummaryProfile:
    dimensions: list[SummaryDimension]
    updated_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def enabled_dimensions(self) -> list[SummaryDimension]:
        return [dimension for dimension in self.dimensions if dimension.enabled]

    def as_dict(self) -> dict[str, Any]:
        return {
            "updated_at": self.updated_at,
            "dimensions": [dimension.as_dict() for dimension in self.dimensions],
        }


@dataclass(slots=True)
class SummaryResult:
    file_name: str
    summary_fields: dict[str, str] = field(default_factory=dict)
    dimension_snapshot: list[dict[str, Any]] = field(default_factory=list)
    status: str = "pending"
    error_message: str = ""
    markdown_path: str = ""
    summary_json_path: str = ""
    dimension_snapshot_path: str = ""
    run_meta_path: str = ""
    extraction_source: str = ""
    quality_score: float = 0.0
    page_count: int = 0
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def as_record(self) -> dict[str, Any]:
        return {
            "file_name": self.file_name,
            "summary_fields_json": self.summary_fields,
            "dimension_snapshot_json": self.dimension_snapshot,
            "status": self.status,
            "error_message": self.error_message,
            "markdown_path": self.markdown_path,
            "summary_json_path": self.summary_json_path,
            "dimension_snapshot_path": self.dimension_snapshot_path,
            "run_meta_path": self.run_meta_path,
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
