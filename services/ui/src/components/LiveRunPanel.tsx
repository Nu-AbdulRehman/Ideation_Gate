// U3: live progress of a run from GET /runs/{id}/events (SSE). EventSource reconnects by
// itself and sends Last-Event-ID, so the gateway resumes the Redis Stream where it stopped.
import { useEffect, useState } from "react";
import { api } from "../api";

type Data = Record<string, unknown>;
interface RunEvent { id: number; type: string; data: Data }

const NAMED = ["step", "tool", "cost", "question", "approval", "done"] as const;
const MAX_EVENTS = 500; // ponytail: long runs drop the oldest lines; virtualise if that bites

interface Props {
  runId: string;
  onQuestion?: (q: Data) => void;  // Member 2: clarifying-question panel (U5)
  onApproval?: (a: Data) => void;  // Member 2: approval modal with the stated cost (U4)
  onDone?: (d: Data) => void;
}

const num = (v: unknown) => (typeof v === "number" ? v : undefined);
const str = (v: unknown) => (v === undefined || v === null ? "" : String(v));

export function LiveRunPanel({ runId, onQuestion, onApproval, onDone }: Props) {
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [cost, setCost] = useState<{ spent?: number; budget?: number }>({});
  const [status, setStatus] = useState<"live" | "done" | "error" | "reconnecting">("live");

  useEffect(() => {
    const es = new EventSource(api.eventsUrl(runId), { withCredentials: true });
    let seq = 0;
    const push = (type: string, data: Data) =>
      setEvents((prev) => [...prev, { id: seq++, type, data }].slice(-MAX_EVENTS));
    const parse = (e: MessageEvent): Data => {
      try { return JSON.parse(e.data) as Data; } catch { return { text: e.data }; }
    };
    for (const type of NAMED) {
      es.addEventListener(type, (e) => {
        const data = parse(e as MessageEvent);
        setStatus("live");
        push(type, data);
        if (type === "cost") setCost({ spent: num(data.spent_usd), budget: num(data.budget_usd) });
        if (type === "question") onQuestion?.(data);
        if (type === "approval") onApproval?.(data);
        if (type === "done") { setStatus("done"); es.close(); onDone?.(data); }
      });
    }
    // "error" is both a server event (with data) and the browser's connection error (without).
    es.addEventListener("error", (e) => {
      const data = (e as MessageEvent).data;
      if (data) { push("error", parse(e as MessageEvent)); setStatus("error"); es.close(); }
      else setStatus("reconnecting");
    });
    return () => es.close();
  }, [runId, onQuestion, onApproval, onDone]);

  return (
    <section className="panel" aria-label="live run">
      <header className="row">
        <strong>Run {runId}</strong>
        <span className={`chip ${status}`}>{status}</span>
        {cost.spent !== undefined && (
          <span data-testid="cost">
            ${cost.spent.toFixed(4)}{cost.budget !== undefined && <> of ${cost.budget.toFixed(2)} budget</>}
          </span>
        )}
      </header>
      <ol className="timeline">
        {events.map((ev) => (
          <li key={ev.id} className={`ev ${ev.type}`}>
            <span className="type">{ev.type}</span>{" "}
            {ev.type === "tool" ? (
              <>
                {str(ev.data.agent)} → <code>{str(ev.data.tool)}</code>
                {num(ev.data.latency_ms) !== undefined && <> · {Math.round(num(ev.data.latency_ms)!)} ms</>}
                {ev.data.cache_hit === true && <span className="chip cache">cache hit</span>}
              </>
            ) : ev.type === "step" ? (
              <>{str(ev.data.agent)} {str(ev.data.state)}</>
            ) : ev.type === "cost" ? (
              <>spent ${num(ev.data.spent_usd)?.toFixed(4) ?? "?"}</>
            ) : (
              <>{str(ev.data.message ?? ev.data.text ?? ev.data.error ?? "")}</>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
