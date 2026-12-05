// U9: history (ideas with versions) and a six-dimension comparison of two versions.
import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api, ApiError, DIMENSIONS, type CompareSide } from "../api";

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
  const q = useQuery({ queryKey: ["versions", ideaId], queryFn: () => api.versions(ideaId) });
  if (q.isLoading) return <p>Loading…</p>;
  if (q.error) return <p role="alert" className="error">{(q.error as Error).message}</p>;
  return (
    <div className="panel">
      <h1>{ideaId}</h1>
      {/* Member 2: the verdict card (U6, U10), challenge (U8) and what-if (U7) go here. */}
      <ul>
        {q.data!.map((v) => (
          <li key={v.version}>
            v{v.version}{v.parent_version ? ` (from v${v.parent_version})` : ""}: {v.verdict ?? "no verdict"}
            {v.score !== null && ` · ${v.score}`} — {v.text.slice(0, 160)}
          </li>
        ))}
      </ul>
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
