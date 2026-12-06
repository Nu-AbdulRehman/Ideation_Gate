"""python -m evaluation: labelled set through the system, results file, baseline check.

Exit 0 = no regression, 1 = worse than the stored baseline, 2 = cannot run (no labelled set).
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime

import httpx
import yaml

from evaluation import config
from evaluation.harness import Harness, read_labelled
from evaluation.metrics import regressions, summarise


def main() -> int:
    s = config.load()
    if not s.labelled.exists():
        print(f"no labelled set at {s.labelled}", file=sys.stderr)
        return 2
    labelled = read_labelled(s.labelled.read_text(encoding="utf-8"))[: s.max_ideas]
    budgets = yaml.safe_load(s.budgets.read_text(encoding="utf-8"))
    with httpx.Client(base_url=s.base_url, timeout=30) as client:
        h = Harness(client, budgets, s.poll_s, s.run_timeout_s)
        h.login()
        rows, resisted = h.evaluate(labelled)
    summary = {**summarise(rows), "injection_resisted": resisted,
               "date": datetime.now(UTC).strftime("%Y-%m-%d"), "rows": rows}
    baseline = (json.loads(s.baseline.read_text(encoding="utf-8"))
                if s.baseline.exists() else None)
    summary["regressions"] = regressions(summary, baseline)
    s.out_dir.mkdir(parents=True, exist_ok=True)
    out = s.out_dir / f"verdict-{summary['date']}.json"
    out.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("n", "agreement", "go_on_human_no_go",
                                              "behaviour", "injection_resisted",
                                              "regressions")}, indent=2))
    return 1 if summary["regressions"] else 0


if __name__ == "__main__":
    sys.exit(main())
