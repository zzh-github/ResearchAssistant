from __future__ import annotations

import json
from pathlib import Path

from openai import OpenAI
from pydantic import BaseModel, Field, ValidationError

from research_assistant.models import PaperSummary


SUMMARY_COLUMNS = [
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
]


class SummarySchema(BaseModel):
    title: str = Field(default="")
    year: str = Field(default="")
    research_problem: str = Field(default="")
    method: str = Field(default="")
    experiment_setup: str = Field(default="")
    main_results: str = Field(default="")
    innovations: str = Field(default="")
    limitations: str = Field(default="")
    reproducibility: str = Field(default="")
    keywords: str = Field(default="")
    one_paragraph_summary: str = Field(default="")


class OpenAICompatibleSummarizer:
    def __init__(self, api_base: str, api_key: str, model_name: str) -> None:
        self.client = OpenAI(base_url=api_base, api_key=api_key)
        self.model_name = model_name

    def summarize(self, file_name: str, markdown: str) -> PaperSummary:
        chunks = self._chunk_markdown(markdown)
        chunk_summaries = [self._summarize_chunk(index, chunk) for index, chunk in enumerate(chunks, start=1)]
        final_summary = self._merge_chunks(file_name, chunk_summaries)
        return PaperSummary(file_name=file_name, status="success", **final_summary.model_dump())

    def _chunk_markdown(self, markdown: str, chunk_size: int = 12000) -> list[str]:
        if len(markdown) <= chunk_size:
            return [markdown]
        chunks: list[str] = []
        current = []
        current_len = 0
        for block in markdown.split("\n\n"):
            candidate_len = current_len + len(block) + 2
            if current and candidate_len > chunk_size:
                chunks.append("\n\n".join(current))
                current = [block]
                current_len = len(block)
            else:
                current.append(block)
                current_len = candidate_len
        if current:
            chunks.append("\n\n".join(current))
        return chunks

    def _summarize_chunk(self, index: int, chunk: str) -> SummarySchema:
        prompt = (
            "You are reading one chunk of an academic paper converted to markdown.\n"
            "Extract only the information supported by the text.\n"
            "Return valid JSON with these keys exactly: "
            + ", ".join(SUMMARY_COLUMNS)
            + ".\n"
            "Keep values concise. Use empty strings for unknown fields.\n\n"
            f"Chunk index: {index}\n\n"
            f"Markdown:\n{chunk}"
        )
        response = self.client.chat.completions.create(
            model=self.model_name,
            temperature=0.2,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": "You extract structured academic paper notes as JSON."},
                {"role": "user", "content": prompt},
            ],
        )
        content = response.choices[0].message.content or "{}"
        return self._parse_schema(content)

    def _merge_chunks(self, file_name: str, chunk_summaries: list[SummarySchema]) -> SummarySchema:
        merged_input = json.dumps([summary.model_dump() for summary in chunk_summaries], ensure_ascii=False, indent=2)
        prompt = (
            "Merge the following chunk-level academic paper summaries into one paper-level summary.\n"
            "Return valid JSON with these keys exactly: "
            + ", ".join(SUMMARY_COLUMNS)
            + ".\n"
            "Prefer the most complete and specific information. Use empty strings for unknown fields.\n\n"
            f"File name: {file_name}\n\n"
            f"Chunk summaries:\n{merged_input}"
        )
        response = self.client.chat.completions.create(
            model=self.model_name,
            temperature=0.2,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": "You merge structured academic paper notes into one JSON summary."},
                {"role": "user", "content": prompt},
            ],
        )
        content = response.choices[0].message.content or "{}"
        return self._parse_schema(content)

    def _parse_schema(self, content: str) -> SummarySchema:
        try:
            payload = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Model did not return valid JSON: {exc}") from exc
        try:
            return SummarySchema.model_validate(payload)
        except ValidationError as exc:
            raise ValueError(f"Model response did not match the expected schema: {exc}") from exc


def write_summary_json(path: Path, summary: PaperSummary) -> None:
    path.write_text(json.dumps(summary.as_record(), ensure_ascii=False, indent=2), encoding="utf-8")
