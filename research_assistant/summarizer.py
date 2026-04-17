from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from openai import OpenAI

from research_assistant.models import SummaryDimension, SummaryResult


class OpenAICompatibleSummarizer:
    def __init__(self, api_base: str, api_key: str, model_name: str) -> None:
        self.client = OpenAI(base_url=api_base, api_key=api_key)
        self.model_name = model_name

    def summarize(self, file_name: str, markdown: str, dimensions: list[SummaryDimension]) -> SummaryResult:
        chunks = self._chunk_markdown(markdown)
        chunk_summaries = [self._summarize_chunk(index, chunk, dimensions) for index, chunk in enumerate(chunks, start=1)]
        summary_fields = self._merge_chunks(file_name, chunk_summaries, dimensions)
        return SummaryResult(
            file_name=file_name,
            summary_fields=summary_fields,
            dimension_snapshot=[dimension.as_dict() for dimension in dimensions],
            status="success",
        )

    def _chunk_markdown(self, markdown: str, chunk_size: int = 12000) -> list[str]:
        if len(markdown) <= chunk_size:
            return [markdown]
        chunks: list[str] = []
        current: list[str] = []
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

    def _summarize_chunk(self, index: int, chunk: str, dimensions: list[SummaryDimension]) -> dict[str, str]:
        prompt = self._build_chunk_prompt(index, chunk, dimensions)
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
        return self._parse_summary_fields(content, dimensions)

    def _merge_chunks(
        self,
        file_name: str,
        chunk_summaries: list[dict[str, str]],
        dimensions: list[SummaryDimension],
    ) -> dict[str, str]:
        merged_input = json.dumps(chunk_summaries, ensure_ascii=False, indent=2)
        prompt = self._build_merge_prompt(file_name, merged_input, dimensions)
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
        return self._parse_summary_fields(content, dimensions)

    def _build_chunk_prompt(self, index: int, chunk: str, dimensions: list[SummaryDimension]) -> str:
        lines = [
            "You are reading one chunk of an academic paper converted to markdown.",
            "Extract only information supported by the text.",
            "Return valid JSON with these keys exactly.",
            "",
        ]
        lines.extend(self._dimension_prompt_lines(dimensions))
        lines.extend(
            [
                "",
                "Use empty strings for unknown fields. Keep values concise.",
                f"Chunk index: {index}",
                "",
                "Markdown:",
                chunk,
            ]
        )
        return "\n".join(lines)

    def _build_merge_prompt(self, file_name: str, merged_input: str, dimensions: list[SummaryDimension]) -> str:
        lines = [
            "Merge the following chunk-level academic paper summaries into one paper-level summary.",
            "Return valid JSON with these keys exactly.",
            "",
        ]
        lines.extend(self._dimension_prompt_lines(dimensions))
        lines.extend(
            [
                "",
                "Prefer the most complete and specific information. Use empty strings for unknown fields.",
                f"File name: {file_name}",
                "",
                "Chunk summaries:",
                merged_input,
            ]
        )
        return "\n".join(lines)

    def _dimension_prompt_lines(self, dimensions: list[SummaryDimension]) -> list[str]:
        return [f"- {dimension.key}: {dimension.description}" for dimension in dimensions]

    def _parse_summary_fields(self, content: str, dimensions: list[SummaryDimension]) -> dict[str, str]:
        try:
            payload = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Model did not return valid JSON: {exc}") from exc
        if not isinstance(payload, dict):
            raise ValueError("Model response must be a JSON object.")

        parsed: dict[str, str] = {}
        for dimension in dimensions:
            value = payload.get(dimension.key, "")
            if value is None:
                parsed[dimension.key] = ""
            elif isinstance(value, str):
                parsed[dimension.key] = value.strip()
            else:
                parsed[dimension.key] = str(value).strip()
        return parsed


def write_json(path: Path, payload: dict[str, Any] | list[dict[str, Any]]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
