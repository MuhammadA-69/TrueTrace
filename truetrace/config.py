from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("TRUETRACE_APP_NAME", "TrueTrace")
    data_dir: Path = Path(os.getenv("TRUETRACE_DATA_DIR", PROJECT_ROOT / "data")).resolve()
    demo_mode: bool = os.getenv("TRUETRACE_DEMO_MODE", "true").lower() == "true"
    chunk_size: int = 8 * 1024 * 1024

    @property
    def database_path(self) -> Path:
        return self.data_dir / "truetrace.db"

    @property
    def evidence_dir(self) -> Path:
        return self.data_dir / "evidence"

    @property
    def key_dir(self) -> Path:
        return self.data_dir / "keys"

    @property
    def report_dir(self) -> Path:
        return self.data_dir / "reports"

    def ensure_directories(self) -> None:
        for path in (self.data_dir, self.evidence_dir, self.key_dir, self.report_dir):
            path.mkdir(parents=True, exist_ok=True)


settings = Settings()
