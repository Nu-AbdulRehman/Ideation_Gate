"""`python -m gateway.migrate`: apply the app-database migrations (migrate Job, decision 0004)."""

from __future__ import annotations

from common.migrate import apply
from gateway.config import get_settings


def main() -> None:
    s = get_settings()
    applied = apply(s.app_database_url.get_secret_value(), s.migrations_dir)
    print({"applied": applied})


if __name__ == "__main__":
    main()
