from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from research_assistant.models import PaperSummary, StoredPaper


class Storage:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS papers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_name TEXT NOT NULL,
                    original_path TEXT NOT NULL,
                    sha256 TEXT NOT NULL UNIQUE,
                    page_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS summaries (
                    paper_id INTEGER PRIMARY KEY,
                    title TEXT,
                    year TEXT,
                    research_problem TEXT,
                    method TEXT,
                    experiment_setup TEXT,
                    main_results TEXT,
                    innovations TEXT,
                    limitations TEXT,
                    reproducibility TEXT,
                    keywords TEXT,
                    one_paragraph_summary TEXT,
                    status TEXT NOT NULL,
                    error_message TEXT,
                    markdown_path TEXT,
                    summary_json_path TEXT,
                    extraction_source TEXT,
                    quality_score REAL DEFAULT 0,
                    page_count INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (paper_id) REFERENCES papers(id)
                );

                CREATE TABLE IF NOT EXISTS artifacts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    paper_id INTEGER NOT NULL,
                    kind TEXT NOT NULL,
                    path TEXT NOT NULL,
                    metadata_json TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (paper_id) REFERENCES papers(id)
                );
                """
            )

    def upsert_paper(self, file_name: str, original_path: Path, sha256: str, page_count: int) -> StoredPaper:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, file_name, original_path, sha256, page_count, created_at FROM papers WHERE sha256 = ?",
                (sha256,),
            ).fetchone()
            if row:
                conn.execute(
                    "UPDATE papers SET file_name = ?, original_path = ?, page_count = ? WHERE id = ?",
                    (file_name, str(original_path), page_count, row["id"]),
                )
                paper_id = row["id"]
            else:
                cursor = conn.execute(
                    "INSERT INTO papers (file_name, original_path, sha256, page_count) VALUES (?, ?, ?, ?)",
                    (file_name, str(original_path), sha256, page_count),
                )
                paper_id = int(cursor.lastrowid)

            updated = conn.execute(
                "SELECT id, file_name, original_path, sha256, page_count, created_at FROM papers WHERE id = ?",
                (paper_id,),
            ).fetchone()
            return StoredPaper(
                paper_id=updated["id"],
                file_name=updated["file_name"],
                original_path=Path(updated["original_path"]),
                sha256=updated["sha256"],
                page_count=updated["page_count"],
                created_at=updated["created_at"],
            )

    def save_summary(self, paper_id: int, summary: PaperSummary) -> None:
        record = summary.as_record()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO summaries (
                    paper_id, title, year, research_problem, method, experiment_setup,
                    main_results, innovations, limitations, reproducibility, keywords,
                    one_paragraph_summary, status, error_message, markdown_path,
                    summary_json_path, extraction_source, quality_score, page_count, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(paper_id) DO UPDATE SET
                    title = excluded.title,
                    year = excluded.year,
                    research_problem = excluded.research_problem,
                    method = excluded.method,
                    experiment_setup = excluded.experiment_setup,
                    main_results = excluded.main_results,
                    innovations = excluded.innovations,
                    limitations = excluded.limitations,
                    reproducibility = excluded.reproducibility,
                    keywords = excluded.keywords,
                    one_paragraph_summary = excluded.one_paragraph_summary,
                    status = excluded.status,
                    error_message = excluded.error_message,
                    markdown_path = excluded.markdown_path,
                    summary_json_path = excluded.summary_json_path,
                    extraction_source = excluded.extraction_source,
                    quality_score = excluded.quality_score,
                    page_count = excluded.page_count,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    paper_id,
                    record["title"],
                    record["year"],
                    record["research_problem"],
                    record["method"],
                    record["experiment_setup"],
                    record["main_results"],
                    record["innovations"],
                    record["limitations"],
                    record["reproducibility"],
                    record["keywords"],
                    record["one_paragraph_summary"],
                    record["status"],
                    record["error_message"],
                    record["markdown_path"],
                    record["summary_json_path"],
                    record["extraction_source"],
                    record["quality_score"],
                    record["page_count"],
                    record["created_at"],
                ),
            )

    def save_artifact(self, paper_id: int, kind: str, path: Path, metadata: dict[str, Any] | None = None) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO artifacts (paper_id, kind, path, metadata_json) VALUES (?, ?, ?, ?)",
                (paper_id, kind, str(path), json.dumps(metadata or {}, ensure_ascii=False)),
            )

    def list_results(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    papers.id AS paper_id,
                    papers.file_name,
                    papers.original_path,
                    papers.page_count AS original_page_count,
                    papers.created_at AS paper_created_at,
                    summaries.title,
                    summaries.year,
                    summaries.research_problem,
                    summaries.method,
                    summaries.experiment_setup,
                    summaries.main_results,
                    summaries.innovations,
                    summaries.limitations,
                    summaries.reproducibility,
                    summaries.keywords,
                    summaries.one_paragraph_summary,
                    summaries.status,
                    summaries.error_message,
                    summaries.markdown_path,
                    summaries.summary_json_path,
                    summaries.extraction_source,
                    summaries.quality_score,
                    summaries.page_count,
                    summaries.created_at
                FROM papers
                LEFT JOIN summaries ON summaries.paper_id = papers.id
                ORDER BY papers.created_at DESC, papers.id DESC
                """
            ).fetchall()
            return [dict(row) for row in rows]
