"""`python -m agentops.migrate`: apply services/agentops/migrations/*.sql to the app DB."""

from __future__ import annotations

from pathlib import Path

from agentops.config import get_settings
from common.migrate import apply

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"

if __name__ == "__main__":
    for name in apply(get_settings().app_database_url, MIGRATIONS):
        print(f"applied {name}")
