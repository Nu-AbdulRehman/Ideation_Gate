# M11 Verdict Engine: spec and test rules

Moved from the root `CLAUDE.md` so it loads only when work touches this folder. The root file's HARD rules still apply.

## Engine (root §3)

- **Verdict Engine order is fixed (D§5.2–5.3, Figure 4).** Gates first, in this order:
  evidence (≥3 sources, ≥2 platforms, else INSUFFICIENT EVIDENCE) → feasibility (effort
  fits hours, else NO-GO with the hours gap) → risk (no legal/safety blocker, else NO-GO
  naming it) → duplicate (no same-user clone unless Differentiation ≥ 3, else NO-GO
  naming the product). Then weighted score = Σ(weight × score) / 5, weights summing to
  100, giving 0–100. Then confidence = 0.7 × mean dimension confidence + 0.3 ×
  min(1, sources / 5); below 0.5 → INSUFFICIENT EVIDENCE. Then GO if score ≥ `T_go` and
  no score below the floor on the first five dimensions; otherwise PIVOT (naming the
  weakest dimension) if score ≥ `T_no` (this includes a score ≥ `T_go` with a floor
  breach); otherwise NO-GO (Figure 4). Then sensitivity:
  each weight ±20 % (difference shared among the others in proportion) and the least
  confident score ±1; any flip → BORDERLINE with what flips it. Then what would make
  this GO: the smallest change that changes the verdict. Starting values `T_go 70`,
  `T_no 50`, floor `1.5`, and the goal presets in D§5.3, all from the ConfigMap.
- **Challenge (D§5.3).** Each objection the critic accepts as evidence-backed lowers the
  matching score by 0.5 (at most 1.0 per dimension) and its confidence by 0.1.
  Unsupported objections are discarded. This adjustment is code, not a model decision.

## Tests and tuning (root §4)

- **M11 unit tests (D§4 M11):** every gate (pass and fail), every threshold edge
  (exactly `T_go`, exactly `T_no`, exactly the floor, confidence exactly 0.5), each
  sensitivity case, and what-if. The D§5.4 worked example is a test: 70.5 → GO; lowering
  Feasibility weight 25 → 20 gives ≈ 69.9 → BORDERLINE; raising Competition 2.0 → 3.0
  gives 73.5 and ≈ 73.1 under the same change → stable GO. Determinism: the same input
  twice gives byte-identical output.
- **Verdict tuning (G§10):** a labelled set of ideas with profiles and human verdicts
  (clear GOs, clear NO-GOs, borderline, thin-evidence), labelled independently by both
  members where possible, with who labelled what recorded. Before and after confusion
  matrices go in the report. Final values go in the ConfigMap.
