// U4–U6, U10: validate one idea. Start a run, follow it live, answer a clarifying question,
// approve or decline a deeper search, then read the verdict card.
import { useCallback, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, ApiError, type Approval, type Card, type Question } from "../api";
import { LiveRunPanel } from "../components/LiveRunPanel";
import { ApprovalModal, QuestionPanel } from "../components/Prompts";
import { VerdictCard } from "../components/VerdictCard";

export function Validate() {
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [run, setRun] = useState<{ runId: string; ideaId: string } | null>(null);
  const [question, setQuestion] = useState<Question | null>(null);
  const [approval, setApproval] = useState<Approval | null>(null);
  const [card, setCard] = useState<{ card: Card; version: number } | null>(null);
  const [follow, setFollow] = useState<string | null>(null);  // a challenge or what-if run

  async function start(e: FormEvent) {
    e.preventDefault();
    setError(""); setCard(null); setQuestion(null); setApproval(null); setFollow(null);
    try {
      const r = await api.validate(text.trim());
      setRun({ runId: r.run_id, ideaId: r.idea_id });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Can't reach the server");
    }
  }

  const showCard = useCallback(async (runId: string, ideaId: string) => {
    try {
      const r = await api.run(runId);
      if (r.state !== "DONE" || r.version === null) {
        setError(typeof (r.result as { error?: string } | null)?.error === "string"
          ? (r.result as { error: string }).error : "The run didn't finish.");
        return;
      }
      setCard({ card: await api.card(ideaId, r.version), version: r.version });
    } catch (err) {
      // a 404 is expected until a verdict exists; say so instead of failing silently
      setError(err instanceof ApiError && err.status === 404 ? "No verdict card yet for this run."
        : err instanceof ApiError ? err.message : "Can't reach the server");
    }
  }, []);

  const onQuestion = useCallback((d: Record<string, unknown>) => setQuestion(d as unknown as Question), []);
  const onApproval = useCallback((d: Record<string, unknown>) => setApproval(d as unknown as Approval), []);
  const onDone = useCallback(() => { if (run) void showCard(run.runId, run.ideaId); }, [run, showCard]);
  const onFollowDone = useCallback(() => {
    if (!run || !follow) return;
    // a what-if makes a new version; a challenge re-scores the same one
    void api.run(follow).then(async (r) => {
      if (r.state === "DONE" && r.version !== null) {
        setCard({ card: await api.card(run.ideaId, r.version), version: r.version });
      } else setError("The follow-up run didn't finish.");
    }).catch((err) => setError(err instanceof ApiError ? err.message : "Can't reach the server"));
  }, [run, follow]);

  return (
    <div>
      <form className="panel narrow" onSubmit={start}>
        <h1>Validate an idea</h1>
        <label>Describe it in a few sentences
          <textarea value={text} rows={5} maxLength={2000} onChange={(e) => setText(e.target.value)} />
        </label>
        {error && <p role="alert" className="error">{error}</p>}
        <button disabled={text.trim().length < 10}>Validate</button>
      </form>
      {run && <LiveRunPanel runId={run.runId} onQuestion={onQuestion} onApproval={onApproval} onDone={onDone} />}
      {question && <QuestionPanel runId={run!.runId} q={question} onSent={() => setQuestion(null)} />}
      {approval && <ApprovalModal runId={run!.runId} a={approval} onSent={() => setApproval(null)} />}
      {card && run && (
        <>
          <VerdictCard card={card.card} ideaId={run.ideaId} version={card.version} onRun={setFollow} />
          <p><Link to={`/ideas/${run.ideaId}`}>All versions of this idea</Link></p>
        </>
      )}
      {follow && <LiveRunPanel key={follow} runId={follow} onDone={onFollowDone} />}
    </div>
  );
}
