# M9 Validation agents — Design

Status: DRAFT v1 · Sources: D§3.2, D§4 M9, D§5.1, G§2.2, G§10 · Owner: **Member 2** (`MTH99910`)

## 1. Purpose
Four scorers run in parallel, each with its own rubric, tools and output schema. Each
combines computed features (code) with the fine-tuned model's judgment (M10). Every score
cites evidence ids, otherwise the scorer abstains.

## 2. Scorers → six dimensions (decision record)
| Scorer | Dimensions | Features computed in code | Extra outputs |
|---|---|---|---|
| Demand & Pain | `demand_pain` | n_sources, n_platforms, complaint_count, trend_growth (M7) | – |
| Competition & Differentiation | `competition`, `differentiation` | n_competitors (M6 `/similar` ≥ 0.75), max_similarity, nearest_product, niche saturation | `duplicate_candidate {card_id, name, similarity, same_customer}` |
| Feasibility for this student | `feasibility`, `learning` | effort_hours (Σ component sizes, from `components[]`), available_hours, hours_margin = 1 − effort/available, skills_needed, skill_overlap, profile.compute | `components[{name,size}]`, `skills_to_learn[]` |
| Risk | `risk` | regulated-domain keyword hits, platform dependency count | `risk_flags[{flag, evidence_ids, note}]` (taxonomy: legal, privacy, safety, platform_tos, regulated_domain) |

Effort table: `config/effort.yaml` (S = 8 h, M = 20 h, L = 45 h, XL = 90 h; × 1.3 integration
overhead). available_hours = hours_per_week × weeks_available × team_size.
Feasibility has two steps (decision 0008): a model lists the plan's `components` with a size
(`prompts/components@v1.yaml`), then code computes effort_hours and hours_margin, which the
scoring model receives as FEATURES. The model never estimates hours; the same effort_hours
feeds the M11 gate.

## 3. Flow per scorer (`POST /score/{scorer}`)
1. Pull scorer-specific evidence (M6 search with scorer query templates, k = 8).
2. Compute features.
3. For each dimension: call M10 `/score` with `{rubric_version, idea, profile summary, features, evidence blocks}`.
4. Validate DimensionScore; drop ids not in the given evidence set; if none remain → abstain
   (`score: null, confidence: 0, reason: "no evidence"`).
5. Attach `features`, `rubric_version`, `model`, return. Results cached by the M3 scorer key.

## 4. Rubrics
`rubrics/<dimension>@v1.yaml` for all six: anchors for 0–5, at least one worked example per
level, features list, output schema (G§10). Versioned; never edited in place.

## 5. API
`POST /score/{demand|compdiff|feasibility|risk}` → `{scores: DimensionScore[], extras}`.
