# M8 Idea Generator agents — Design

Status: DRAFT v1 · Sources: D§3.1, D§4 M8, G§12 · Owner: **Member 2** (`MTH99910`)

## 1. Purpose
Three agents (Ideator, Gap Analyst, Skeptic) propose profile-fitting ideas from evidence,
attack them with evidence, and keep only what survives. M3 runs the loop; M8 serves one
agent turn per call.

## 2. Agents
| Agent | Input | Output (JSON) | Prompt |
|---|---|---|---|
| Ideator | profile, niches (M7), gaps with evidence blocks, previous round's survivors + objections | `ideas[{title, one_liner, target_user, core_features[3–5], why_now, gap_evidence_ids[], est_components[{name,size}]}]` (≤ 6) | `prompts/ideator@v1.md` |
| Gap Analyst | ideas + retrieved complaints / feature requests (M6 `kind=pain|feature_request`) | per idea `added_gaps[{text, evidence_ids[]}]`, `missing_features[{text, evidence_ids[]}]` | `prompts/gap_analyst@v1.md` |
| Skeptic | ideas + similar products (M6 `/similar`) + evidence | per idea `objections[{dimension, claim, evidence_ids[], severity(low|med|high)}]` | `prompts/skeptic@v1.md` |

Skeptic is also used by Validate CHALLENGE and the U8 Challenge button (one claim at a time).

## 3. Rules enforced in code (never left to the model)
- Drop any evidence id not in the evidence set given to the agent (`/evidence/batch` check).
- An idea with no valid `gap_evidence_ids` is dropped (D§4 M8).
- "Renamed copy" filter (G§12): M6 `/similar` products_only cosine ≥ `dup_similarity` and
  same target user → dropped.
- Effort filter: Σ component hours (config table) > profile available hours × 1.2 → dropped.
- Objections go to M12 `/check`; an idea is **defeated** if it has an accepted objection with
  severity high on demand_pain, competition or risk. Defeated ideas are dropped (D§3.1).
- Max rounds and max ideas per round from config (3 and 6).

## 4. Prompt structure
System: role, rules (cite only given ids, JSON only, no outside facts). Then
`<profile>…</profile>`, `<evidence id="card_x#c2" source="hackernews">…</evidence>` blocks
**after** the instructions, marked as data. Output schema given as JSON Schema; validated;
one retry with the validation error; then fallback provider.

## 5. Models
Per `config/models.yaml`: dev → Ollama Qwen2.5 14B (Member 2's PC); demo → Groq Llama 3.3 70B
via M5, fallback local Qwen2.5 3B. Temperature: Ideator 0.7, Gap Analyst 0.3, Skeptic 0.2.

## 6. API
`POST /ideate`, `POST /gaps`, `POST /skeptic` (each `{run_id, ...inputs}` → outputs above),
`/health`, `/ready` (checks M6 reachable and model endpoint configured).
