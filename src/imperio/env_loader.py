"""Carga ligera de variables desde .env sin dependencias externas."""

from __future__ import annotations

import os
from pathlib import Path


def load_dotenv(env_path: str | Path | None = None) -> Path | None:
    """Carga pares KEY=VALUE de .env hacia os.environ si no están ya definidos."""
    if env_path is None:
        env_override = os.getenv("IMPERIO_ENV_FILE", "").strip()
        candidate = Path(env_override) if env_override else (Path(__file__).resolve().parents[2] / ".env")
    else:
        candidate = Path(env_path)
    if not candidate.exists() or not candidate.is_file():
        return None

    for raw_line in candidate.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val
    return candidate
