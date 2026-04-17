from __future__ import annotations

import hashlib
from pathlib import Path

from pypdf import PdfReader

from research_assistant.models import ExtractionResult


def sha256_of_bytes(content: bytes) -> str:
    digest = hashlib.sha256()
    digest.update(content)
    return digest.hexdigest()


def count_pages(pdf_path: Path) -> int:
    reader = PdfReader(str(pdf_path))
    return len(reader.pages)


def extract_text_markdown(pdf_path: Path) -> ExtractionResult:
    reader = PdfReader(str(pdf_path))
    sections: list[str] = []
    non_empty_pages = 0

    for index, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            non_empty_pages += 1
        sections.append(f"## Page {index}\n\n{text or '[No extractable text]'}")

    markdown = "\n\n".join(sections).strip()
    quality_score = 0.0
    if reader.pages:
        quality_score = round(non_empty_pages / len(reader.pages), 3)

    warnings: list[str] = []
    if not markdown:
        warnings.append("No extractable text was found in the PDF.")
    elif quality_score < 0.5:
        warnings.append("Direct extraction quality is low; OCR fallback is recommended.")

    return ExtractionResult(
        markdown=markdown,
        source_type="text",
        quality_score=quality_score,
        page_count=len(reader.pages),
        warnings=warnings,
    )
