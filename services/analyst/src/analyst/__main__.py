"""python -m analyst build   (CronJob `analyst-build` and manual rebuilds)"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict

from analyst.config import get_settings, load_config
from analyst.services.build import BuildBusy, build
from common.logs import setup_logging


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="analyst")
    p.add_argument("cmd", choices=["build"])
    p.parse_args(argv)
    s = get_settings()
    setup_logging("analyst", s.log_level)
    try:
        summary = build(s.kb_database_url, load_config(s.analyst_config))
    except BuildBusy as exc:
        print(json.dumps({"skipped": str(exc)}))
        return 0
    print(json.dumps(asdict(summary)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
