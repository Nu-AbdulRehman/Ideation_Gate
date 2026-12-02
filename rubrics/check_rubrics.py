"""Validate rubric files (G§10, CLAUDE.md §1.4 and §1.12).

Checks every `rubrics/<dimension>@v<N>.yaml`:
- name, `dimension`, `version` and `id` agree, and all six dimensions have a rubric;
- an anchor for every level 0-5;
- at least one worked example per level 0-5 and one abstain example;
- each example's expected score equals its level (null for abstain), confidence is in 0-1;
- evidence rule: cited ids exist in that example's evidence, a score cites at least one id,
  an abstention cites none; risk flags use the taxonomy and cite real ids;
- example evidence ids are unique within the file.

  python rubrics/check_rubrics.py [rubrics_dir]      exit 1 on any problem
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import yaml

DIMENSIONS = ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning")
LEVELS = (0, 1, 2, 3, 4, 5)
RISK_FLAGS = {"legal", "privacy", "safety", "platform_tos", "regulated_domain"}
NAME = re.compile(r"^(?P<dim>[a-z_]+)@v(?P<ver>[1-9][0-9]*)\.yaml$")
REQUIRED = (
    "dimension",
    "version",
    "id",
    "scale",
    "direction",
    "anchors",
    "features",
    "output_schema",
    "examples",
)


class _StrictLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate keys (PyYAML keeps the last one silently)."""


def _no_duplicates(loader: _StrictLoader, node: yaml.MappingNode, deep: bool = False) -> Any:
    keys = [loader.construct_object(k, deep=deep) for k, _ in node.value]
    dupes = sorted({str(k) for k in keys if keys.count(k) > 1})
    if dupes:
        raise yaml.constructor.ConstructorError(
            None, None, f"duplicate keys {dupes}", node.start_mark
        )
    return loader.construct_mapping(node, deep=deep)


_StrictLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_duplicates)


def check_example(ex: dict[str, Any], where: str, dim: str) -> list[str]:
    errs: list[str] = []
    level, exp = ex.get("level"), ex.get("expected") or {}
    evidence = (ex.get("input") or {}).get("evidence")
    if evidence is None:
        return [f"{where}: input.evidence missing (use [] for none)"]
    if any(not isinstance(e, dict) or not e.get("id") for e in evidence):
        return [f"{where}: every evidence item needs an id"]
    ids = [e["id"] for e in evidence]
    cited = exp.get("evidence_ids")
    if cited is None:
        return [f"{where}: expected.evidence_ids missing"]
    score, conf = exp.get("score"), exp.get("confidence")
    if level == "abstain":
        if score is not None:
            errs.append(f"{where}: abstain example must have score null")
        if cited:
            errs.append(f"{where}: abstain example must cite no evidence")
    else:
        if score != level:
            errs.append(f"{where}: expected score {score} differs from level {level}")
        if not cited:
            errs.append(f"{where}: a score needs evidence ids (else abstain)")
    if not isinstance(conf, (int, float)) or not 0 <= conf <= 1:
        errs.append(f"{where}: confidence must be in 0-1")
    if not exp.get("reason"):
        errs.append(f"{where}: reason missing")
    unknown = [i for i in cited if i not in ids]
    if unknown:
        errs.append(f"{where}: cites ids not in its evidence: {unknown}")
    if dim == "risk":
        for fl in exp.get("risk_flags") or []:
            if fl.get("flag") not in RISK_FLAGS:
                errs.append(f"{where}: unknown risk flag {fl.get('flag')!r}")
            if not fl.get("evidence_ids") or any(i not in ids for i in fl["evidence_ids"]):
                errs.append(f"{where}: risk flag {fl.get('flag')!r} needs ids from its evidence")
    return errs


def check_file(path: Path) -> list[str]:
    m = NAME.match(path.name)
    if not m:
        return [f"{path.name}: name must be <dimension>@v<N>.yaml"]
    try:
        doc = yaml.load(path.read_text(encoding="utf-8"), Loader=_StrictLoader)
    except yaml.YAMLError as exc:
        return [f"{path.name}: invalid YAML: {exc}"]
    if not isinstance(doc, dict):
        return [f"{path.name}: not a mapping"]
    missing = [k for k in REQUIRED if k not in doc]
    if missing:
        return [f"{path.name}: missing keys {missing}"]
    errs: list[str] = []
    dim, ver = m["dim"], int(m["ver"])
    if dim not in DIMENSIONS:
        errs.append(f"{path.name}: unknown dimension {dim!r}")
    if doc["dimension"] != dim or doc["version"] != ver or doc["id"] != f"{dim}@v{ver}":
        errs.append(f"{path.name}: dimension/version/id disagree with the file name")
    anchors = doc["anchors"] or {}
    for lv in LEVELS:
        if not str(anchors.get(lv, "")).strip():
            errs.append(f"{path.name}: no anchor for level {lv}")
    if set(anchors) - set(LEVELS):
        errs.append(f"{path.name}: anchors outside 0-5: {sorted(set(anchors) - set(LEVELS))}")
    examples = doc["examples"] or []
    have = {ex.get("level") for ex in examples}
    for want in (*LEVELS, "abstain"):
        if want not in have:
            errs.append(f"{path.name}: no worked example for level {want}")
    seen: set[str] = set()
    for n, ex in enumerate(examples):
        where = f"{path.name} example {n} (level {ex.get('level')})"
        errs += check_example(ex, where, dim)
        for e in (ex.get("input") or {}).get("evidence") or []:
            if not isinstance(e, dict) or not e.get("id"):
                continue  # already reported by check_example
            if e["id"] in seen:
                errs.append(f"{where}: evidence id {e['id']} reused in this file")
            seen.add(e["id"])
    return errs


def check_dir(root: Path) -> list[str]:
    files = sorted(root.glob("*@v*.yaml"))
    errs = [e for f in files for e in check_file(f)]
    dims = {NAME.match(f.name)["dim"] for f in files if NAME.match(f.name)}  # type: ignore[index]
    errs += [f"no rubric for dimension {d}" for d in DIMENSIONS if d not in dims]
    return errs


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent
    errs = check_dir(root)
    for e in errs:
        print(e)
    n = len(list(root.glob("*@v*.yaml")))
    print(f"{n} rubric files, {len(errs)} problem(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
