"""Validate rubric files (G§10, CLAUDE.md §1.4 and §1.12).

Checks every `rubrics/<dimension>@v<N>.yaml`:
- name, `dimension`, `version` and `id` agree, and all six dimensions have a rubric;
- an anchor for every level 0-5;
- at least one worked example per level 0-5 and one abstain example;
- each example's expected score equals its level (null for abstain), confidence is in 0-1;
- evidence rule: cited ids exist in that example's evidence, a score cites at least one id,
  an abstention cites none; risk flags use the taxonomy and cite real ids;
- example evidence ids are unique within the file;
- examples at a level with numeric anchor bounds (FEATURE_RULES) have features inside them,
  so a worked example can't contradict its own anchor.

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


Feats = dict[str, Any]
EFFORT = yaml.safe_load(
    (Path(__file__).resolve().parents[1] / "config" / "effort.yaml").read_text()
)


def _effort(components: list[str]) -> float:
    """Hours of "name:SIZE" components, the way config/effort.yaml defines them."""
    return sum(EFFORT["sizes"][c.rsplit(":", 1)[1]] for c in components) * EFFORT["overhead"]


def _overlap(needed: list[str], to_learn: list[str]) -> float:
    return 1.0 if not needed else 1 - len(to_learn) / len(needed)


DIRECT = 0.75  # M7's competitor line, config/analyst.yaml `competitor_cosine`


# (dimension, level) -> [(rule text, feature keys it reads, predicate)]. Mirrors the numbers in
# the anchors; an example with any of the keys null is skipped (that is what abstain is for).
FEATURE_RULES: dict[tuple[str, int], list[tuple[str, tuple[str, ...], Any]]] = {
    ("competition", 5): [
        (
            "n_competitors 0 and max_similarity < 0.6",
            ("n_competitors", "max_similarity"),
            lambda f: f["n_competitors"] == 0 and f["max_similarity"] < 0.6,
        )
    ],
    ("competition", 4): [
        (
            "no direct competitor but similarity 0.6-0.75, or 1-2 direct ones (>= 0.75)",
            ("n_competitors", "max_similarity"),
            lambda f: (
                (f["n_competitors"] == 0 and 0.6 <= f["max_similarity"] < DIRECT)
                or (1 <= f["n_competitors"] <= 2 and f["max_similarity"] >= DIRECT)
            ),
        )
    ],
    ("risk", 5): [
        (
            "no personal data, regulated keywords or platform dependency",
            ("personal_data_kinds", "regulated_keyword_hits", "platform_dependency_count"),
            lambda f: (
                not f["personal_data_kinds"]
                and f["regulated_keyword_hits"] == 0
                and f["platform_dependency_count"] == 0
            ),
        )
    ],
    # Feasibility (decision 0008): the lowest level any criterion hits, so an example at level
    # L needs the margin and skill counts of L or better.
    ("feasibility", 5): [
        ("hours_margin >= 0.5", ("hours_margin",), lambda f: f["hours_margin"] >= 0.5),
        ("no skills_to_learn", ("skills_to_learn",), lambda f: len(f["skills_to_learn"]) == 0),
    ],
    ("feasibility", 4): [
        ("hours_margin >= 0.25", ("hours_margin",), lambda f: f["hours_margin"] >= 0.25),
        (
            "at most one skill to learn",
            ("skills_to_learn",),
            lambda f: len(f["skills_to_learn"]) <= 1,
        ),
    ],
    ("feasibility", 3): [
        ("hours_margin >= 0", ("hours_margin",), lambda f: f["hours_margin"] >= 0),
        (
            "at most two skills to learn",
            ("skills_to_learn",),
            lambda f: len(f["skills_to_learn"]) <= 2,
        ),
    ],
    ("feasibility", 2): [
        ("hours_margin >= 0 (effort fits)", ("hours_margin",), lambda f: f["hours_margin"] >= 0)
    ],
    ("feasibility", 1): [
        ("hours_margin >= -0.5", ("hours_margin",), lambda f: f["hours_margin"] >= -0.5)
    ],
    ("demand_pain", 5): [
        (
            "n_sources >= 5, n_platforms >= 2, trend_growth > 0.2",
            ("n_sources", "n_platforms", "trend_growth"),
            lambda f: f["n_sources"] >= 5 and f["n_platforms"] >= 2 and f["trend_growth"] > 0.2,
        )
    ],
    ("demand_pain", 4): [
        (
            "n_sources >= 4 and n_platforms >= 2",
            ("n_sources", "n_platforms"),
            lambda f: f["n_sources"] >= 4 and f["n_platforms"] >= 2,
        )
    ],
    ("learning", 5): [
        ("3+ skills_to_learn", ("skills_to_learn",), lambda f: len(f["skills_to_learn"]) >= 3)
    ],
    ("learning", 2): [
        ("skill_overlap >= 0.9", ("skill_overlap",), lambda f: f["skill_overlap"] >= 0.9)
    ],
}


# Rules for every level of a dimension. M7 counts a competitor at cosine >= 0.75
# (config/analyst.yaml competitor_cosine), so the two features must agree.
_COUNT_MATCHES_SIMILARITY = (
    "n_competitors > 0 exactly when max_similarity >= 0.75 (M7 competitor_cosine)",
    ("n_competitors", "max_similarity"),
    lambda f: (f["n_competitors"] > 0) == (f["max_similarity"] >= DIRECT),
)
DIMENSION_RULES: dict[str, list[tuple[str, tuple[str, ...], Any]]] = {
    "competition": [_COUNT_MATCHES_SIMILARITY],
    "differentiation": [_COUNT_MATCHES_SIMILARITY],
    "feasibility": [
        (
            "hours_margin = 1 - effort_hours / available_hours",
            ("hours_margin", "effort_hours", "available_hours"),
            lambda f: (
                abs(f["hours_margin"] - (1 - f["effort_hours"] / f["available_hours"])) <= 0.01
            ),
        ),
        (
            "effort_hours = sum of component sizes x overhead (config/effort.yaml)",
            ("components", "effort_hours"),
            lambda f: abs(_effort(f["components"]) - f["effort_hours"]) <= 0.05,
        ),
        (
            "skills_to_learn within skills_needed; skill_overlap = 1 - to_learn / needed",
            ("skills_needed", "skills_to_learn", "skill_overlap"),
            lambda f: (
                set(f["skills_to_learn"]) <= set(f["skills_needed"])
                and abs(f["skill_overlap"] - _overlap(f["skills_needed"], f["skills_to_learn"]))
                <= 0.01
            ),
        ),
    ],
    "learning": [
        (
            "skills_to_learn is empty exactly when skill_overlap is 1.0",
            ("skills_to_learn", "skill_overlap"),
            lambda f: (len(f["skills_to_learn"]) == 0) == (f["skill_overlap"] == 1.0),
        )
    ],
}


def check_features(ex: dict[str, Any], where: str, dim: str) -> list[str]:
    feats = (ex.get("input") or {}).get("features") or {}
    if not isinstance(feats, dict):
        return [f"{where}: input.features must be a mapping"]
    errs = []
    rules = FEATURE_RULES.get((dim, ex.get("level")), [])  # type: ignore[arg-type]
    for text, keys, ok in [*rules, *DIMENSION_RULES.get(dim, [])]:
        if any(feats.get(k) is None for k in keys):
            continue
        try:
            passed = ok(feats)
        except (TypeError, ValueError, ZeroDivisionError, KeyError, IndexError):
            passed = False
        if not passed:
            errs.append(f"{where}: features break the level-{ex.get('level')} rule ({text})")
    return errs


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
    if not isinstance(exp, dict) or not isinstance(ex.get("input") or {}, dict):
        return [f"{where}: input and expected must be mappings"]
    evidence = (ex.get("input") or {}).get("evidence")
    if evidence is None:
        return [f"{where}: input.evidence missing (use [] for none)"]
    if not isinstance(evidence, list):
        return [f"{where}: input.evidence must be a list"]
    if any(not isinstance(e, dict) or not e.get("id") for e in evidence):
        return [f"{where}: every evidence item needs an id"]
    ids = [e["id"] for e in evidence]
    cited = exp.get("evidence_ids")
    if cited is None:
        return [f"{where}: expected.evidence_ids missing"]
    if not isinstance(cited, list) or not all(isinstance(i, str) for i in cited):
        return [f"{where}: expected.evidence_ids must be a list of ids"]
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
            if not isinstance(fl, dict) or not isinstance(fl.get("evidence_ids"), list):
                errs.append(f"{where}: each risk flag needs a flag and a list of evidence_ids")
                continue
            if fl.get("flag") not in RISK_FLAGS:
                errs.append(f"{where}: unknown risk flag {fl.get('flag')!r}")
            if not fl.get("evidence_ids") or any(i not in ids for i in fl["evidence_ids"]):
                errs.append(f"{where}: risk flag {fl.get('flag')!r} needs ids from its evidence")
    return errs + check_features(ex, where, dim)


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
    if not isinstance(anchors, dict):
        return [*errs, f"{path.name}: anchors must be a mapping of level -> text"]
    for lv in LEVELS:
        if not str(anchors.get(lv, "")).strip():
            errs.append(f"{path.name}: no anchor for level {lv}")
    if set(anchors) - set(LEVELS):
        errs.append(f"{path.name}: anchors outside 0-5: {sorted(set(anchors) - set(LEVELS))}")
    examples = doc["examples"] or []
    if not isinstance(examples, list) or not all(isinstance(ex, dict) for ex in examples):
        return [*errs, f"{path.name}: examples must be a list of mappings"]
    bad = [
        ex.get("level")
        for ex in examples
        if isinstance(ex.get("level"), (list, dict)) or ex.get("level") not in (*LEVELS, "abstain")
    ]
    if bad:
        return [*errs, f"{path.name}: example levels must be 0-5 or 'abstain', got {bad}"]
    have = {ex.get("level") for ex in examples}
    for want in (*LEVELS, "abstain"):
        if want not in have:
            errs.append(f"{path.name}: no worked example for level {want}")
    seen: set[str] = set()
    for n, ex in enumerate(examples):
        where = f"{path.name} example {n} (level {ex.get('level')})"
        errs += check_example(ex, where, dim)
        inp = ex.get("input")
        evidence = inp.get("evidence") if isinstance(inp, dict) else None
        for e in evidence if isinstance(evidence, list) else []:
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
