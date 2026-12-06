// U5 clarifying question and U4 approval, shown while a run is paused.
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, ApiError, type Approval, type Question } from "../api";

export function QuestionPanel({ runId, q, onSent }: { runId: string; q: Question; onSent: () => void }) {
  const [answer, setAnswer] = useState("");
  const [error, setError] = useState("");
  async function send(e: FormEvent) {
    e.preventDefault();
    setError("");
    try { await api.answer(runId, q.id, answer.trim()); setAnswer(""); onSent(); }
    catch (err) { setError(err instanceof ApiError ? err.message : "Can't reach the server"); }
  }
  return (
    <form className="panel" onSubmit={send} aria-label="clarifying question">
      <label>{q.text}
        <input value={answer} maxLength={500} autoFocus onChange={(e) => setAnswer(e.target.value)} />
      </label>
      {error && <p role="alert" className="error">{error}</p>}
      <button disabled={!answer.trim()}>Answer</button>
    </form>
  );
}

// The user decides before a deep search spends pages, or before a run goes over its budget (U4):
// the cost is stated, never hidden. A native <dialog> keeps focus inside, and Escape declines.
export function ApprovalModal({ runId, a, onSent }: { runId: string; a: Approval; onSent: () => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d || d.open) return;
    if (typeof d.showModal === "function") d.showModal(); else d.setAttribute("open", "");
  }, []);
  async function decide(decision: "approve" | "decline") {
    if (busy) return;
    setError("");
    setBusy(true);
    try { await api.approve(runId, a.id, decision); onSent(); }
    catch (err) { setError(err instanceof ApiError ? err.message : "Can't reach the server"); }
    finally { setBusy(false); }
  }
  const budget = a.action === "continue_over_budget";
  // Without an estimate the user can't judge the cost, so a search can only be declined.
  const unknownCost = !budget && a.estimate?.pages === undefined;
  return (
    <dialog ref={ref} aria-label="approval needed" className="modal"
      onCancel={(e) => { e.preventDefault(); void decide("decline"); }}>
      <div className="panel">
        {budget ? (
          <>
            <h2>This run reached its budget</h2>
            <p>{a.reason || "It has used what it was given."} Going on spends more, and you decide.</p>
          </>
        ) : (
          <>
            <h2>Search deeper?</h2>
            <p>
              There isn't enough evidence yet. A deeper search would fetch about{" "}
              <strong>{a.estimate?.pages ?? "?"} pages</strong>
              {a.estimate?.tokens !== undefined && <>, about {a.estimate.tokens} tokens</>}
              {a.estimate?.usd !== undefined && <>, about ${a.estimate.usd.toFixed(3)}</>}
              {a.remaining?.pages !== undefined && <> ({a.remaining.pages} left in this run's budget)</>}.
            </p>
            {a.reason && <p className="muted">{a.reason}</p>}
          </>
        )}
        {error && <p role="alert" className="error">{error}</p>}
        <div className="row">
          <button autoFocus disabled={busy || unknownCost} onClick={() => decide("approve")}>
            {budget ? "Continue" : "Approve"}
          </button>
          <button disabled={busy} onClick={() => decide("decline")}>{budget ? "Stop here" : "Continue without"}</button>
        </div>
      </div>
    </dialog>
  );
}
