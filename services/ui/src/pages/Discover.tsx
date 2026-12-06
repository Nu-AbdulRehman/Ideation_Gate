// U2: Discover. Starts a run, shows it live (U3), then the ranked ideas from the run result.
import { useCallback, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api";
import { LiveRunPanel } from "../components/LiveRunPanel";

interface Ranked { idea_id?: string; title?: string; verdict?: string; reason?: string; score?: number }

// M3 owns the result shape; accept {ideas: [...]} or a bare list and show what's there.
const rankedIdeas = (result: unknown): Ranked[] => {
  const list = Array.isArray(result) ? result : (result as { ideas?: unknown })?.ideas;
  return Array.isArray(list) ? (list as Ranked[]) : [];
};

// M3 validates at most `discover.max_validate` survivors (config/budgets.yaml), so asking for more
// can't return more (#81).
export const MAX_IDEAS = 3;

export function Discover() {
  const [niche, setNiche] = useState("");
  const [count, setCount] = useState(MAX_IDEAS);
  const [runId, setRunId] = useState<string | null>(null);
  const [ideas, setIdeas] = useState<Ranked[] | null>(null);
  const [error, setError] = useState("");

  async function start(e: FormEvent) {
    e.preventDefault();
    setError("");
    setIdeas(null);
    try {
      setRunId((await api.discover(niche.trim() || null, count)).run_id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Can't reach the server");
    }
  }

  const onDone = useCallback(async () => {
    if (runId) setIdeas(rankedIdeas((await api.run(runId)).result));
  }, [runId]);

  return (
    <div>
      <form className="panel narrow" onSubmit={start}>
        <h1>Discover ideas</h1>
        <label>Niche (optional) <input value={niche} maxLength={200} onChange={(e) => setNiche(e.target.value)} /></label>
        <label>How many (up to {MAX_IDEAS})
          <input type="number" min={1} max={MAX_IDEAS} value={count}
                 onChange={(e) => setCount(Math.min(MAX_IDEAS, Math.max(1, e.target.valueAsNumber || 1)))} />
        </label>
        {error && <p role="alert" className="error">{error}</p>}
        <button>Start</button>
      </form>
      {runId && <LiveRunPanel runId={runId} onDone={onDone} />}
      {ideas && (
        <ol className="panel">
          {ideas.length === 0 && <li>No ideas survived the debate.</li>}
          {ideas.map((i, n) => (
            <li key={i.idea_id ?? n}>
              <span className={`chip ${i.verdict ?? ""}`}>{i.verdict ?? "?"}</span>{" "}
              <strong>{i.title ?? i.idea_id}</strong> — {i.reason}
              {i.idea_id && <> · <Link to={`/ideas/${i.idea_id}`}>open card</Link></>}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
