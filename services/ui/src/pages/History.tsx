// U9: history (ideas with versions) and a six-dimension comparison of two versions.
import { useCallback, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api, ApiError, DIMENSIONS, type CompareSide } from "../api";
import { LiveRunPanel } from "../components/LiveRunPanel";
import { VerdictCard } from "../components/VerdictCard";

// A gate or low confidence decides with no sensitivity run, so stability is null (M11).
export function verdictLabel(i: {
  verdict: string | null; verdict_version: number | null; stability: string | null;
}): string {
  if (!i.verdict) return "—";
  return `${i.verdict} (v${i.verdict_version}${i.stability ? `, ${i.stability}` : ""})`;
}

export function History() {
  const q = useQuery({ queryKey: ["ideas"], queryFn: () => api.ideas() });
  if (q.isLoading) return <p>Loading…</p>;
  if (q.error) return <p role="alert" className="error">{(q.error as Error).message}</p>;
  return (
    <table className="panel">
      <thead><tr><th>Idea</th><th>Latest verdict</th><th>Score</th><th>Created</th></tr></thead>
      <tbody>
        {q.data!.map((i) => (
          <tr key={i.id}>
            <td><Link to={`/ideas/${i.id}`}>{i.title}</Link></td>
            <td>{verdictLabel(i)}</td>
            <td>{i.score ?? "—"}</td>
            <td>{new Date(i.created_at).toLocaleDateString()}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function Versions() {
  const { ideaId = "" } = useParams();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["versions", ideaId], queryFn: () => api.versions(ideaId) });
  const [picked, setPicked] = useState<number | null>(null);
  const [follow, setFollow] = useState<string | null>(null);
  const rows = q.data ?? [];
  const version = picked ?? rows.filter((v) => v.verdict).at(-1)?.version ?? null;
  const card = useQuery({
    queryKey: ["card", ideaId, version],
    queryFn: () => api.card(ideaId, version!),
    enabled: version !== null,
    retry: false,
  });
  const done = useCallback(() => {
    // a what-if adds a version and a challenge changes the card: reload both
    void qc.invalidateQueries({ queryKey: ["versions", ideaId] });
    void qc.invalidateQueries({ queryKey: ["card", ideaId] });
    setPicked(null);
  }, [qc, ideaId]);
  if (q.isLoading) return <p>Loading…</p>;
  if (q.error) return <p role="alert" className="error">{(q.error as Error).message}</p>;
  return (
    <div>
      <div className="panel">
        <h1>{ideaId}</h1>
        <ul>
          {rows.map((v) => (
            <li key={v.version}>
              <button className="link" onClick={() => setPicked(v.version)}>v{v.version}</button>
              {v.parent_version ? ` (from v${v.parent_version})` : ""}: {v.verdict ?? "no verdict"}
              {v.score !== null && ` · ${v.score}`} — {v.text.slice(0, 160)}
            </li>
          ))}
        </ul>
      </div>
      {version !== null && card.data && (
        <VerdictCard key={`${ideaId}:${version}`} card={card.data} ideaId={ideaId} version={version}
                     onRun={setFollow} />
      )}
      {version !== null && card.isError && <p className="panel muted">This version has no verdict card yet.</p>}
      {follow && <LiveRunPanel key={follow} runId={follow} onDone={done} />}
    </div>
  );
}

export function CompareTable({ a, b }: { a: CompareSide; b: CompareSide }) {
  const cell = (s: CompareSide, d: (typeof DIMENSIONS)[number]) => {
    const v = s.scores[d];
    if (!v) return "—";
    return v.score === null ? "abstained" : `${v.score} (conf ${v.confidence.toFixed(2)})`;
  };
  return (
    <table className="panel">
      <thead>
        <tr><th>Dimension</th><th>{a.idea_id} v{a.version}</th><th>{b.idea_id} v{b.version}</th></tr>
      </thead>
      <tbody>
        {DIMENSIONS.map((d) => (
          <tr key={d}><td>{d.replace("_", " ")}</td><td>{cell(a, d)}</td><td>{cell(b, d)}</td></tr>
        ))}
      </tbody>
    </table>
  );
}

export function Compare() {
  const [a, setA] = useState("");
  const [b, setB] = useState("");
  const [data, setData] = useState<{ a: CompareSide; b: CompareSide } | null>(null);
  const [error, setError] = useState("");
  async function go(e: FormEvent) {
    e.preventDefault();
    setError("");
    try { setData(await api.compare(a.trim(), b.trim())); }
    catch (err) { setError(err instanceof ApiError ? err.message : "Can't reach the server"); }
  }
  return (
    <div>
      <form className="panel narrow" onSubmit={go}>
        <h1>Compare</h1>
        <label>First (idea_id:version) <input value={a} required pattern="idea_[0-9a-f]+:\d+" onChange={(e) => setA(e.target.value)} /></label>
        <label>Second (idea_id:version) <input value={b} required pattern="idea_[0-9a-f]+:\d+" onChange={(e) => setB(e.target.value)} /></label>
        {error && <p role="alert" className="error">{error}</p>}
        <button>Compare</button>
      </form>
      {data && <CompareTable a={data.a} b={data.b} />}
    </div>
  );
}
