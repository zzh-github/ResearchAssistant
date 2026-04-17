from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from research_assistant.models import StoredPaper, SummaryResult


SUMMARY_REQUIRED_COLUMNS = {
    "summary_fields_json": "TEXT DEFAULT '{}'",
    "dimension_snapshot_json": "TEXT DEFAULT '[]'",
    "dimension_snapshot_path": "TEXT DEFAULT ''",
    "run_meta_path": "TEXT DEFAULT ''",
    "title": "TEXT",
    "year": "TEXT",
    "research_problem": "TEXT",
    "method": "TEXT",
    "experiment_setup": "TEXT",
    "main_results": "TEXT",
    "innovations": "TEXT",
    "limitations": "TEXT",
    "reproducibility": "TEXT",
    "keywords": "TEXT",
    "one_paragraph_summary": "TEXT",
}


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
                    status TEXT NOT NULL,
                    error_message TEXT,
                    markdown_path TEXT,
                    summary_json_path TEXT,
                    dimension_snapshot_path TEXT DEFAULT '',
                    run_meta_path TEXT DEFAULT '',
                    extraction_source TEXT,
                    quality_score REAL DEFAULT 0,
                    page_count INTEGER DEFAULT 0,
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
                    summary_fields_json TEXT DEFAULT '{}',
                    dimension_snapshot_json TEXT DEFAULT '[]',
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
            self._migrate_summaries_table(conn)

    def _migrate_summaries_table(self, conn: sqlite3.Connection) -> None:
        existing_columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(summaries)").fetchall()
        }
        for name, ddl in SUMMARY_REQUIRED_COLUMNS.items():
            if name not in existing_columns:
                conn.execute(f"ALTER TABLE summaries ADD COLUMN {name} {ddl}")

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

    def get_paper(self, paper_id: int) -> StoredPaper | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, file_name, original_path, sha256, page_count, created_at FROM papers WHERE id = ?",
                (paper_id,),
            ).fetchone()
        if not row:
            return None
        return StoredPaper(
            paper_id=row["id"],
            file_name=row["file_name"],
            original_path=Path(row["original_path"]),
            sha256=row["sha256"],
            page_count=row["page_count"],
            created_at=row["created_at"],
        )

    def save_summary(self, paper_id: int, summary: SummaryResult) -> None:
        record = summary.as_record()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO summaries (
                    paper_id, status, error_message, markdown_path, summary_json_path,
                    dimension_snapshot_path, run_meta_path, extraction_source, quality_score,
                    page_count, summary_fields_json, dimension_snapshot_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(paper_id) DO UPDATE SET
                    status = excluded.status,
                    error_message = excluded.error_message,
                    markdown_path = excluded.markdown_path,
                    summary_json_path = excluded.summary_json_path,
                    dimension_snapshot_path = excluded.dimension_snapshot_path,
                    run_meta_path = excluded.run_meta_path,
                    extraction_source = excluded.extraction_source,
                    quality_score = excluded.quality_score,
                    page_count = excluded.page_count,
                    summary_fields_json = excluded.summary_fields_json,
                    dimension_snapshot_json = excluded.dimension_snapshot_json,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    paper_id,
                    record["status"],
                    record["error_message"],
                    record["markdown_path"],
                    record["summary_json_path"],
                    record["dimension_snapshot_path"],
                    record["run_meta_path"],
                    record["extraction_source"],
                    record["quality_score"],
                    record["page_count"],
                    json.dumps(record["summary_fields_json"], ensure_ascii=False),
                    json.dumps(record["dimension_snapshot_json"], ensure_ascii=False),
                    record["created_at"],
                ),
            )

    def save_artifact(self, paper_id: int, kind: str, path: Path, metadata: dict[str, Any] | None = None) -> None:
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM artifacts WHERE paper_id = ? AND kind = ?",
                (paper_id, kind),
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE artifacts SET path = ?, metadata_json = ?, created_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (str(path), json.dumps(metadata or {}, ensure_ascii=False), existing["id"]),
                )
            else:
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
                    papers.sha256,
                    papers.page_count AS original_page_count,
                    papers.created_at AS paper_created_at,
                    summaries.status,
                    summaries.error_message,
                    summaries.markdown_path,
                    summaries.summary_json_path,
                    summaries.dimension_snapshot_path,
                    summaries.run_meta_path,
                    summaries.extraction_source,
                    summaries.quality_score,
                    summaries.page_count,
                    summaries.summary_fields_json,
                    summaries.dimension_snapshot_json,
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
                    summaries.created_at,
                    summaries.updated_at
                FROM papers
                LEFT JOIN summaries ON summaries.paper_id = papers.id
                ORDER BY papers.created_at DESC, papers.id DESC
                """
            ).fetchall()
        return [self._deserialize_result(dict(row)) for row in rows]

    def _deserialize_result(self, record: dict[str, Any]) -> dict[str, Any]:
        summary_fields = record.get("summary_fields_json")
        dimension_snapshot = record.get("dimension_snapshot_json")
        parsed_fields = self._load_json(summary_fields, {})
        if not parsed_fields:
            parsed_fields = {
                key: record.get(key, "") or ""
                for key in (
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
                )
                if record.get(key) not in (None, "")
            }
        record["summary_fields"] = parsed_fields
        record["dimension_snapshot"] = self._load_json(dimension_snapshot, [])
        return record

    @staticmethod
    def _load_json(payload: Any, fallback: Any) -> Any:
        if payload in (None, ""):
            return fallback
        if isinstance(payload, (dict, list)):
            return payload
        try:
            return json.loads(payload)
        except json.JSONDecodeError:
            return fallback
