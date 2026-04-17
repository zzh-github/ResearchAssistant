from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class AppConfig:
    data_dir: Path
    uploads_dir: Path
    artifacts_dir: Path
    exports_dir: Path
    config_dir: Path
    logs_dir: Path
    database_path: Path
    log_path: Path
    summary_dimensions_path: Path

    @classmethod
    def from_root(cls, root: Path) -> "AppConfig":
        data_dir = root / "data"
        uploads_dir = data_dir / "uploads"
        artifacts_dir = data_dir / "artifacts"
        exports_dir = data_dir / "exports"
        config_dir = data_dir / "config"
        logs_dir = data_dir / "logs"
        database_path = data_dir / "research_assistant.db"
        log_path = logs_dir / "app.log"
        summary_dimensions_path = config_dir / "summary_dimensions.json"
        return cls(
            data_dir=data_dir,
            uploads_dir=uploads_dir,
            artifacts_dir=artifacts_dir,
            exports_dir=exports_dir,
            config_dir=config_dir,
            logs_dir=logs_dir,
            database_path=database_path,
            log_path=log_path,
            summary_dimensions_path=summary_dimensions_path,
        )

    def ensure_directories(self) -> None:
        for path in (
            self.data_dir,
            self.uploads_dir,
            self.artifacts_dir,
            self.exports_dir,
            self.config_dir,
            self.logs_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)
