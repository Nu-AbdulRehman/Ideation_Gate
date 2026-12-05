import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Profile } from "./api";
import { LiveRunPanel } from "./components/LiveRunPanel";
import { Auth } from "./pages/Auth";
import { CompareTable, verdictLabel } from "./pages/History";
import { ProfileForm, validateProfile } from "./pages/Profile";

const PROFILE: Profile = {
  skills: ["python"], hours_per_week: 10, weeks_available: 12, team_size: 2,
  compute: "laptop", goal: "portfolio", interests: [], version: 3,
};

afterEach(() => vi.unstubAllGlobals());

describe("ProfileForm", () => {
  it("rejects out-of-range values before calling the API", async () => {
    const onSave = vi.fn();
    render(<ProfileForm initial={PROFILE} onSave={onSave} />);
    const hours = screen.getByLabelText("hours_per_week");
    await userEvent.clear(hours);
    await userEvent.type(hours, "500");
    await userEvent.clear(screen.getByLabelText("skills"));
    await userEvent.click(screen.getByText("Save"));
    expect(onSave).not.toHaveBeenCalled();
    expect(screen.getByText("between 1 and 100")).toBeInTheDocument();
    expect(screen.getByText("add at least one skill")).toBeInTheDocument();
  });

  it("saves normalised tags and shows the new version", async () => {
    const onSave = vi.fn(async (p: Profile) => ({ ...p, version: 4 }));
    render(<ProfileForm initial={PROFILE} onSave={onSave} />);
    const skills = screen.getByLabelText("skills");
    await userEvent.clear(skills);
    await userEvent.type(skills, "Python, react, python");
    await userEvent.click(screen.getByText("Save"));
    expect(onSave.mock.calls[0][0].skills).toEqual(["python", "react"]);
    expect(await screen.findByText("Saved, version 4")).toBeInTheDocument();
  });

  it("validateProfile wants whole-number team sizes", () => {
    expect(validateProfile({ ...PROFILE, team_size: 1.5 }).team_size).toMatch(/whole/);
    expect(validateProfile(PROFILE)).toEqual({});
  });
});

class FakeEventSource {
  static last: FakeEventSource;
  listeners: Record<string, ((e: MessageEvent) => void)[]> = {};
  closed = false;
  constructor(public url: string, public init?: EventSourceInit) { FakeEventSource.last = this; }
  addEventListener(type: string, fn: (e: MessageEvent) => void) { (this.listeners[type] ??= []).push(fn); }
  close() { this.closed = true; }
  emit(type: string, data?: unknown) {
    const e = new MessageEvent(type, { data: data === undefined ? undefined : JSON.stringify(data) });
    act(() => this.listeners[type]?.forEach((fn) => fn(e)));
  }
}

describe("LiveRunPanel", () => {
  it("renders tool calls, cache hits and running cost from the stream", () => {
    vi.stubGlobal("EventSource", FakeEventSource);
    render(<LiveRunPanel runId="run_1" />);
    const es = FakeEventSource.last;
    expect(es.url).toBe("/api/runs/run_1/events");
    expect(es.init?.withCredentials).toBe(true);
    es.emit("tool", { agent: "competition_scorer", tool: "search_kb", latency_ms: 930.4, cache_hit: true });
    es.emit("cost", { spent_usd: 0.0123, budget_usd: 0.1 });
    expect(screen.getByText("search_kb")).toBeInTheDocument();
    expect(screen.getByText(/930 ms/)).toBeInTheDocument();
    expect(screen.getByText("cache hit")).toBeInTheDocument();
    expect(screen.getByTestId("cost")).toHaveTextContent("$0.0123 of $0.10 budget");
  });

  it("closes on done and hands questions to the caller", () => {
    vi.stubGlobal("EventSource", FakeEventSource);
    const onQuestion = vi.fn();
    render(<LiveRunPanel runId="run_2" onQuestion={onQuestion} />);
    const es = FakeEventSource.last;
    es.emit("question", { question_id: "q1", text: "Who pays?" });
    es.emit("error"); // connection drop: no data, keep the stream (it reconnects)
    expect(es.closed).toBe(false);
    expect(screen.getByText("reconnecting")).toBeInTheDocument();
    es.emit("done", {});
    expect(onQuestion).toHaveBeenCalledWith({ question_id: "q1", text: "Who pays?" });
    expect(es.closed).toBe(true);
  });
});

describe("Login", () => {
  it("shows the gateway's error message", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(
      JSON.stringify({ error: "invalid_credentials", message: "wrong email or password" }),
      { status: 401 })));
    render(<MemoryRouter><Auth mode="login" /></MemoryRouter>);
    await userEvent.type(screen.getByLabelText("Email"), "a@b.io");
    await userEvent.type(screen.getByLabelText("Password"), "password123");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("wrong email or password");
    const [, init] = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(init.credentials).toBe("include");
  });
});

describe("CompareTable", () => {
  it("shows all six dimensions, abstentions and missing scores", () => {
    render(<CompareTable
      a={{ idea_id: "idea_1", version: 1, scores: { demand_pain: { score: 3.5, confidence: 0.7 },
                                                    risk: { score: null, confidence: 0 } } }}
      b={{ idea_id: "idea_1", version: 2, scores: { demand_pain: { score: 4, confidence: 0.8 } } }} />);
    expect(screen.getAllByRole("row")).toHaveLength(7);
    expect(screen.getByText("3.5 (conf 0.70)")).toBeInTheDocument();
    expect(screen.getByText("abstained")).toBeInTheDocument();
    expect(screen.getAllByText("—").length).toBe(9);
  });
});

describe("verdictLabel", () => {
  it("leaves out stability when a gate decided (null), never prints null", () => {
    expect(verdictLabel({ verdict: "NO-GO", verdict_version: 2, stability: null })).toBe("NO-GO (v2)");
    expect(verdictLabel({ verdict: "GO", verdict_version: 1, stability: "STABLE" })).toBe("GO (v1, STABLE)");
    expect(verdictLabel({ verdict: null, verdict_version: null, stability: null })).toBe("—");
  });
});
