"""Read the synthetic JSON files back through the data models (the "forms").

Used by the mock MCP servers (Phase 3) and by tests.
"""

import json
from pathlib import Path

from pydantic import TypeAdapter

from rca_agents.models import Incident, LogEntry

# Repo root = two folders up from this file (src/rca_agents/data_loader.py).
DATA_DIR = Path(__file__).resolve().parents[2] / "data"

_INCIDENTS = TypeAdapter(list[Incident])
_LOGS = TypeAdapter(list[LogEntry])


def _read(path: Path) -> str:
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Generate it first: python -m rca_agents.synthetic"
        )
    return path.read_text(encoding="utf-8")


def load_incidents(data_dir: Path = DATA_DIR) -> list[Incident]:
    return _INCIDENTS.validate_json(_read(data_dir / "incidents.json"))


def load_logs(data_dir: Path = DATA_DIR) -> list[LogEntry]:
    return _LOGS.validate_json(_read(data_dir / "logs.json"))


def load_ground_truth(data_dir: Path = DATA_DIR) -> dict[str, str]:
    return json.loads(_read(data_dir / "ground_truth.json"))
