# M11 Verdict Engine — Design

Status: DRAFT v1 · Sources: D§4 M11, D§5 (all), G§2.3, G§10 · Owner: **Member 2** (`MTH99910`)

## 1. Purpose
Turn six scores into a verdict by fixed rules. Plain code, no LLM, no model import, no
network except answering HTTP. Same input → byte-identical output. Rules in a ConfigMap.

## 2. Inputs
`{idea_id, version, run_id, profile{goal, hours_per_week, weeks_available, team_size},
scores[6 DimensionScore], features{n_sources, n_platforms, effort_hours, available_hours,
risk_flags[], duplicate_candidate?}, config_version}`. Config `config/verdict.yaml`:
```yaml
engine_version: m11@v1
weights_version: w1
presets:   # demand, competition, differentiation, feasibility, risk, learning
  startup:        [25, 20, 20, 15, 15, 5]
  portfolio:      [15, 15, 15, 25, 10, 20]
  course_project: [10, 10, 15, 35, 10, 20]
thresholds: {T_go: 70, T_no: 50, floor: 1.5, floor_dims: [demand_pain, competition, differentiation, feasibility, risk]}
confidence: {cutoff: 0.5, w_mean: 0.7, w_sources: 0.3, sources_full: 5}
evidence_gate: {min_sources: 3, min_platforms: 2}
duplicate_gate: {min_differentiation: 3}
blocker_flags: [legal, safety]
challenge: {score_penalty: 0.5, max_penalty: 1.0, conf_penalty: 0.1}
sensitivity: {weight_delta: 0.20, score_delta: 1.0}
whatif: {step: 0.5, max_raise: 2.0}
```

## 3. Algorithm (D§5, fixed order)
1. **Evidence gate**: distinct sources (card ids) ≥ 3 and distinct platforms ≥ 2 across all
   cited ids → else `INSUFFICIENT_EVIDENCE`, `missing: "N sources / M platforms, need 3/2"`.
2. **Feasibility gate**: effort_hours ≤ available_hours → else `NO-GO`, `hours_gap`.
3. **Risk gate**: no flag in `blocker_flags` → else `NO-GO`, blocker named with evidence.
4. **Duplicate gate**: no duplicate_candidate with same_customer, unless differentiation ≥ 3 →
   else `NO-GO`, product named.
5. **Abstentions**: a dimension with `score: null` counts as confidence 0 and score 0 for the
   weighted sum (it is reported; low confidence will usually trigger step 7).
6. **Weighted score** = Σ wᵢ·sᵢ / 5 (weights sum to 100) → 0–100.
7. **Confidence** = 0.7·mean(confᵢ) + 0.3·min(1, sources/5); < 0.5 → `INSUFFICIENT_EVIDENCE`.
8. **Decision**: score ≥ T_go and no floor breach → GO; else score ≥ T_no → PIVOT
   (weakest dimension = lowest weighted contribution among floor_dims; floor breach named);
   else NO-GO.
9. **Sensitivity** (only if passed gates): for each of 6 weights, ×(1±0.2) with the
   difference shared among the other five in proportion (12 runs); least-confident score ±1
   clamped 0–5 (2 runs) → 14 runs. Any verdict change → `BORDERLINE`, list what flips it.
10. **What would make this GO**: if not stable GO, search single-dimension raises in 0.5 steps
    up to +2 (cap 5), then pairs if none; choose the smallest total raise whose result is GO
    **and** stable; return sorted list `{dimension, from, to, new_score, new_verdict, stable}`.
    Text suggestions for each (e.g. "narrow the segment") come from the agents in M3, mapped
    by dimension; the engine only does numbers.
11. **Challenge apply** (`/challenge-apply`): each accepted objection lowers its dimension by
    0.5 (max 1.0 total per dimension) and confidence by 0.1, then recompute.

Rounding: compute in `Decimal`, round score to 1 dp, confidence to 2 dp, at the end only.

## 4. Output
Verdict JSON exactly per G§2.3, plus `gate_details`, `missing` (for U10) and `flips[]`.

## 5. API
`POST /verdict`, `POST /whatif {verdict_input, change}` (recompute with a modified score),
`POST /challenge-apply {verdict_input, accepted_objections[]}`. Config read at startup from the
mounted ConfigMap; `/ready` fails if the config is invalid (weights must sum to 100).

## 6. Worked example (must be a test)
Portfolio weights; scores 3.5, 2.0, 3.0, 4.0, 3.5, 4.5 → 70.5 GO; feasibility weight 25→20 →
69.87 PIVOT → card says GO, BORDERLINE; competition 2.0→3.0 → 73.5, under the same change
≈ 73.1 → stable GO.
