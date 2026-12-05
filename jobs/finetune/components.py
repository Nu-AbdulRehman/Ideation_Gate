"""Component step of the feasibility scorer (decision 0008, M09 design §2).

A model lists a plan's components with a size S/M/L/XL; code turns that into hours with
config/effort.yaml (sizes x overhead). The scoring model never estimates hours: it receives
`effort_hours` and `hours_margin` as FEATURES, and M11's feasibility gate uses the same
`effort_hours`. M9 must use these functions too.
TODO(M9): move into `libs/` with prompt.py and features.py once the validators service exists.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

REPO = Path(__file__).resolve().parents[2]
EFFORT_CONFIG = REPO / "config" / "effort.yaml"
COMPONENTS_PROMPT = REPO / "prompts" / "components@v1.yaml"

Chat = Callable[[list[dict[str, str]], dict[str, Any]], str]
Component = dict[str, str]


def load_effort(path: Path = EFFORT_CONFIG) -> dict[str, Any]:
    cfg: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    for key in ("sizes", "overhead", "max_components"):
        if key not in cfg:
            raise ValueError(f"{path.name}: missing {key!r}")
    return cfg


def effort_hours(components: list[Component], cfg: dict[str, Any]) -> float:
    return round(sum(cfg["sizes"][c["size"]] for c in components) * cfg["overhead"], 1)


def available_hours(profile: dict[str, Any]) -> float:
    return round(
        float(profile.get("hours_per_week", 0))
        * float(profile.get("weeks_available", 0))
        * int(profile.get("team_size", 1))
    )


def hours_margin(effort: float, available: float) -> float | None:
    """1 - effort / available; None when there are no hours at all."""
    return round(1 - effort / available, 2) if available > 0 else None


def as_strings(components: list[Component]) -> list[str]:
    """The compact form that goes into FEATURES: "name:SIZE"."""
    return [f"{c['name']}:{c['size']}" for c in components]


def schema(cfg: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "components": {
                "type": "array",
                "minItems": 1,
                "maxItems": cfg["max_components"],
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "size": {"type": "string", "enum": list(cfg["sizes"])},
                    },
                    "required": ["name", "size"],
                },
            }
        },
        "required": ["components"],
    }


def check(raw: str, cfg: dict[str, Any]) -> list[Component]:
    """Parse and clean a component list. Raises ValueError/TypeError when it can't be used."""
    data = json.loads(raw)
    items = data.get("components") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        raise ValueError("components must be a non-empty list")
    if len(items) > cfg["max_components"]:
        raise ValueError(f"more than {cfg['max_components']} components")
    out: list[Component] = []
    for it in items:
        if not isinstance(it, dict):
            raise TypeError("a component is not an object")
        # No ':' in a name, so "name:SIZE" can be split on the last colon safely.
        name = " ".join(str(it.get("name") or "").replace(":", " ").split())[:60]
        size = str(it.get("size") or "").strip().upper()
        if not name or size not in cfg["sizes"]:
            raise ValueError(f"bad component {it!r}: needs a name and a size {list(cfg['sizes'])}")
        out.append({"name": name, "size": size})
    return out


def list_components(
    idea: dict[str, Any],
    evidence: list[dict[str, Any]],
    chat: Chat,
    prompt: dict[str, Any],
    cfg: dict[str, Any],
) -> list[Component]:
    """Ask the model for the plan's components; one retry with the validator's error."""
    ev = "\n".join(
        f"[{e['id']}] ({e['source']}) {' '.join(str(e['quote']).split())}" for e in evidence
    )
    user = (
        f"IDEA: {' '.join(idea['title'].split())}: {' '.join(idea['summary'].split())}\n"
        f"EVIDENCE:\n{ev or '(none)'}"
    )
    msgs = [{"role": "system", "content": prompt["system"]}, {"role": "user", "content": user}]
    last = ""
    for _attempt in range(2):
        raw = chat(msgs, schema(cfg))
        try:
            return check(raw, cfg)
        except (ValueError, TypeError) as exc:  # JSONDecodeError is a ValueError
            last = f"{type(exc).__name__}: {exc}"
            msgs = [
                *msgs,
                {"role": "assistant", "content": raw[:2000]},
                {"role": "user", "content": prompt["retry_note"].format(error=last)},
            ]
    raise ValueError(last)


def load_prompt(path: Path = COMPONENTS_PROMPT) -> dict[str, Any]:
    doc: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    for key in ("id", "system", "retry_note"):
        if key not in doc:
            raise ValueError(f"{path.name}: missing {key!r}")
    return doc
