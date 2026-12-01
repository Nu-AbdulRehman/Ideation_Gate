"""`python -m agentops.replay <run_id> --export cassette.json` (G§7).

Exports the recorded model and tool outputs of a stored run as a cassette for M3's replay
mode. Re-running the workflow from the cassette is M3's part (Member 2) and comes later.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from agentops.config import get_settings
from agentops.repositories.files import TraceFiles
from agentops.services.analysis import cassette


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="agentops.replay")
    p.add_argument("run_id")
    p.add_argument("--export", type=Path, required=True, help="cassette JSON to write")
    args = p.parse_args(argv)
    s = get_settings()
    records = TraceFiles(s.traces_dir, s.trace_days).for_run(args.run_id)
    if not records:
        print(f"no trace records for {args.run_id} in the last {s.trace_days} days")
        return 1
    data = cassette(args.run_id, records)
    args.export.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    print(f"wrote {len(data['steps'])} steps to {args.export}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
