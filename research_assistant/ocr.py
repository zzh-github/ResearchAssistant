from __future__ import annotations

from pathlib import Path

from research_assistant.models import ExtractionResult


class OcrAdapter:
    def extract(self, pdf_path: Path) -> ExtractionResult:
        raise NotImplementedError


class PlaceholderOcrAdapter(OcrAdapter):
    def extract(self, pdf_path: Path) -> ExtractionResult:
        return ExtractionResult(
            markdown=(
                "# OCR Placeholder\n\n"
                f"The PDF `{pdf_path.name}` appears to require OCR, but no OCR backend is configured.\n\n"
                "Replace `PlaceholderOcrAdapter` with a real OCR service adapter to process scanned PDFs."
            ),
            source_type="ocr",
            quality_score=0.0,
            page_count=0,
            warnings=["OCR backend is not configured."],
        )
