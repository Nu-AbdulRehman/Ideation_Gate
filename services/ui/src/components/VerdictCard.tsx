// U6, U10, U7, U8: the verdict card. Every number shown comes from M11 or M9 (code); this file
// only lays it out. A missing score is "—" or "abstained", never a made-up 0.
import { useState } from "react";
import { api, ApiError, DIMENSIONS, type Card, type DimScore, type Dimension } from "../api";

const LABEL: Record<string, string> = {
  demand_pain: "Demand & pain", competition: "Competition", differentiation: "Differentiation",
  feasibility: "Feasibility", risk: "Risk", learning: "Learning value",
};
const VERDICT_TEXT: Record<string, string> = {
  GO: "Go", PIVOT: "Pivot", "NO-GO": "No-go", INSUFFICIENT_EVIDENCE: "Insufficient evidence",
};

// Two decimals: 69.9 and 70.0 must not both read "70" next to a threshold of 70.
export const num = (v: number | null | undefined, digits = 2) =>
  v === null || v === undefined ? "—" : v.toFixed(digits);

interface Props {
  card: Card;
  ideaId: string;
  version: number;
  onRun?: (runId: string) => void;  // a challenge or what-if run was started: follow it
}

export function VerdictCard({ card, ideaId, version, onRun }: Props) {
  const v = card.verdict;
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const byId = new Map(card.evidence.map((e) => [(e.evidence_id ?? e.id) as string, e]));
  const scores = new Map(v.scores.map((s) => [s.dimension, s]));

  async function start(fn: () => Promise<{ run_id: string }>) {
    setError("");
    setBusy(true);
    try { onRun?.((await fn()).run_id); }
    catch (err) { setError(err instanceof ApiError ? err.message : "Can't reach the server"); }
    finally { setBusy(false); }
  }

  return (
    <section className="panel verdict" aria-label="verdict card">
      <header className="row">
        <span className={`chip big ${v.verdict}`} data-testid="verdict">{VERDICT_TEXT[v.verdict]}</span>
        <span>score <strong data-testid="score">{num(v.score)}</strong> / 100</span>
        <span>confidence <strong>{num(v.confidence)}</strong></span>
        <span data-testid="stability">
          {v.stability ? <span className={`chip ${v.stability}`}>{v.stability}</span>
            : <span className="muted">no stability check (a gate or low confidence decided)</span>}
        </span>
        <span className="grow" />
        <span className="muted">v{version} · engine {v.versions.engine}</span>
      </header>
      {card.idea?.title && <h2>{card.idea.title}</h2>}

      {v.verdict === "INSUFFICIENT_EVIDENCE" && (
        <p role="note" className="callout">
          We can't decide yet. {v.missing ?? "There isn't enough evidence."}
        </p>
      )}
      {v.verdict === "PIVOT" && v.abstained.length > 0 && (
        <p role="note" className="callout" data-testid="abstain-note">
          Part of this pivot is missing evidence, not a bad idea: {v.abstained.map((d) => LABEL[d]).join(", ")}
          {" "}had nothing to cite, and a dimension with no score counts as 0.
        </p>
      )}
      {v.weakest_dimension && v.verdict !== "GO" && v.verdict !== "INSUFFICIENT_EVIDENCE" && (
        <p>Weakest dimension: <strong>{LABEL[v.weakest_dimension]}</strong>
          {v.floor_breaches.length > 0 && <> · below the floor ({v.thresholds.floor}): {v.floor_breaches.map((d) => LABEL[d]).join(", ")}</>}
        </p>
      )}

      <div className="row gates" aria-label="gates">
        {Object.entries(v.gates).map(([g, st]) => (
          <span key={g} className={`chip gate-${st}`} title={v.gate_details[g] ?? ""}>
            {g}: {st}
          </span>
        ))}
      </div>
      {Object.entries(v.gate_details).filter(([g]) => v.gates[g] === "fail").map(([g, why]) => (
        <p key={g} className="error">{g} gate: {why}</p>
      ))}

      <table className="dims">
        <thead><tr><th>Dimension</th><th>Score</th><th>Confidence</th><th>Why, with evidence</th><th /></tr></thead>
        <tbody>
          {DIMENSIONS.map((d) => <DimRow key={d} dim={d} s={scores.get(d)} byId={byId} disabled={busy}
            onChallenge={(n) => start(() => api.challenge(ideaId, version, d, n))} />)}
        </tbody>
      </table>

      {card.extras.duplicate_candidate && (
        <p>Closest existing product: <strong>{card.extras.duplicate_candidate.product_name}</strong>
          {" "}({num(card.extras.duplicate_candidate.similarity)} similar
          {card.extras.duplicate_candidate.same_customer ? ", same customer" : ""})</p>
      )}
      {(card.extras.risk_flags ?? []).length > 0 && (
        <p>Risk flags: {card.extras.risk_flags!.map((f) => (
          <span key={f.flag} className="chip risk" title={f.note}>{f.flag}</span>))}</p>
      )}
      {card.extras.effort_hours != null && (
        <p data-testid="effort">
          Effort {num(card.extras.effort_hours, 0)} h of {num(card.extras.available_hours, 0)} h available
          {card.extras.hours_margin != null && <> (margin {num(card.extras.hours_margin)})</>}
          {card.extras.components && <> · {card.extras.components.map((c) => `${c.name}:${c.size}`).join(", ")}</>}
        </p>
      )}

      {v.sensitivity.runs > 0 && (
        <details>
          <summary>Sensitivity: {v.sensitivity.flipped} of {v.sensitivity.runs} runs change the verdict</summary>
          <ul>
            {v.sensitivity.flips.map((f, i) => (
              <li key={i}>{f.change} → <strong>{f.verdict}</strong>{" "}
                <span data-testid="flip-score">(score {num(f.score)})</span></li>
            ))}
            {v.sensitivity.flips.length === 0 && <li>No single change flips it.</li>}
          </ul>
        </details>
      )}

      <WhatIf v={v} disabled={busy} onTry={(i) => start(() => api.whatif(ideaId, version, i))} />
      {error && <p role="alert" className="error">{error}</p>}
    </section>
  );
}

function DimRow({ dim, s, byId, disabled, onChallenge }: {
  dim: Dimension; s: DimScore | undefined; byId: Map<string, Card["evidence"][number]>;
  disabled: boolean; onChallenge: (claimIndex: number) => void;
}) {
  const [claim, setClaim] = useState(0);  // which of the skeptic's objections to test
  const abstained = !s || s.score === null;
  return (
    <tr className={abstained ? "abstained" : ""}>
      <td>{LABEL[dim]}</td>
      <td data-testid={`score-${dim}`}>{abstained ? "abstained" : num(s.score, 1)}</td>
      <td>{s ? num(s.confidence) : "—"}</td>
      <td>
        <div>{s?.reason || (abstained ? "No evidence to cite." : "")}</div>
        {s && s.evidence_ids.length > 0 && (
          <details><summary>{s.evidence_ids.length} source{s.evidence_ids.length > 1 ? "s" : ""}</summary>
            <ul className="quotes">
              {s.evidence_ids.map((id) => {
                const e = byId.get(id);
                return (
                  <li key={id}>
                    <span className="muted">{e?.source ?? "?"}</span>{" "}
                    {e?.url ? <a href={e.url} target="_blank" rel="noreferrer noopener">{e.quote}</a> : e?.quote ?? id}
                  </li>
                );
              })}
            </ul>
          </details>
        )}
      </td>
      <td>
        {!abstained && (
          <>
            <select aria-label={`objection to test for ${LABEL[dim]}`} value={claim} disabled={disabled}
              onChange={(e) => setClaim(Number(e.target.value))}>
              {[0, 1, 2].map((n) => <option key={n} value={n}>objection {n + 1}</option>)}
            </select>{" "}
            <button className="link" disabled={disabled} onClick={() => onChallenge(claim)}>Challenge</button>
          </>
        )}
      </td>
    </tr>
  );
}

function WhatIf({ v, disabled, onTry }: { v: Card["verdict"]; disabled: boolean; onTry: (i: number) => void }) {
  if (v.verdict === "GO" && v.stability === "STABLE" && v.what_would_make_go.length === 0) return null;
  return (
    <div className="whatif">
      <h3>What would make this a GO</h3>
      {v.what_would_make_go_note && <p className="muted">{v.what_would_make_go_note}</p>}
      <ul>
        {v.what_would_make_go.map((o, i) => (
          <li key={i}>
            {o.change}: score {num(o.new_score, 2)} → <strong>{o.new_verdict}</strong>
            {o.stable ? " (stable)" : " (borderline)"}{" "}
            <button disabled={disabled} onClick={() => onTry(i)}>Try this</button>
          </li>
        ))}
      </ul>
    </div>
  );
}
