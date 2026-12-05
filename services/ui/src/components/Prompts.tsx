// U5 clarifying question and U4 approval, shown while a run is paused.
import { useState, type FormEvent } from "react";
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

// The user decides before a deep search spends pages (U4): the cost is stated, never hidden.
export function ApprovalModal({ runId, a, onSent }: { runId: string; a: Approval; onSent: () => void }) {
  const [error, setError] = useState("");
  async function decide(decision: "approve" | "decline") {
    setError("");
    try { await api.approve(runId, a.id, decision); onSent(); }
    catch (err) { setError(err instanceof ApiError ? err.message : "Can't reach the server"); }
  }
  return (
    <div role="dialog" aria-modal="true" aria-label="approval needed" className="modal">
      <div className="panel">
        <h2>Search deeper?</h2>
        <p>
          There isn't enough evidence yet. A deeper search would fetch about{" "}
          <strong>{a.estimate?.pages ?? "?"} pages</strong>
          {a.remaining?.pages !== undefined && <> ({a.remaining.pages} left in this run's budget)</>}.
        </p>
        {a.reason && <p className="muted">{a.reason}</p>}
        {error && <p role="alert" className="error">{error}</p>}
        <div className="row">
          <button onClick={() => decide("approve")}>Approve</button>
          <button onClick={() => decide("decline")}>Continue without</button>
        </div>
      </div>
    </div>
  );
}
