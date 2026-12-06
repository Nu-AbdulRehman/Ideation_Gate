import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Profile } from "./api";
import { LiveRunPanel } from "./components/LiveRunPanel";
import { Auth } from "./pages/Auth";
import { Discover, MAX_IDEAS } from "./pages/Discover";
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

import { ApprovalModal, QuestionPanel } from "./components/Prompts";
import { VerdictCard, num } from "./components/VerdictCard";
import { api, type Card, type DimScore } from "./api";

const dim = (d: DimScore["dimension"], score: number | null, ids: string[] = ["card_aaaaaaaa#c0"]): DimScore =>
  ({ dimension: d, score, confidence: score === null ? 0 : 0.8, evidence_ids: score === null ? [] : ids,
     reason: score === null ? "no evidence" : "people lose hours booking" });

function makeCard(over: Partial<Card["verdict"]> = {}, extras: Card["extras"] = {}): Card {
  return {
    verdict: {
      verdict: "GO", stability: "STABLE", score: 70.04, confidence: 0.81,
      gates: { evidence: "pass", feasibility: "pass", risk: "pass", duplicate: "pass" }, gate_details: {},
      missing: null, abstained: [], weakest_dimension: "competition", floor_breaches: [],
      what_would_make_go: [], what_would_make_go_note: null,
      thresholds: { T_go: 70, T_no: 50, floor: 1.5 },
      sensitivity: { runs: 14, flipped: 0, flips: [] },
      versions: { engine: "m11@v1", rubrics: "r1", profile_weights: "w1" },
      scores: [dim("demand_pain", 3.5), dim("competition", 2), dim("differentiation", 3),
               dim("feasibility", 4), dim("risk", 3.5), dim("learning", 4.5)],
      ...over,
    },
    evidence: [{ id: "card_aaaaaaaa#c0", source: "hackernews", quote: "I lose hours booking", url: "https://x.example/1" }],
    extras, idea: { title: "LabSlot" },
  };
}

describe("VerdictCard", () => {
  it("shows two decimals so 70.04 is not read as exactly 70", () => {
    render(<VerdictCard card={makeCard()} ideaId="idea_1" version={1} />);
    expect(screen.getByTestId("score")).toHaveTextContent("70.04");
    expect(num(null)).toBe("—");
    expect(screen.getByTestId("stability")).toHaveTextContent("STABLE");
  });

  it("explains a pivot that comes from abstained dimensions", () => {
    const scores = [dim("demand_pain", null), dim("competition", 2), dim("differentiation", 3),
                    dim("feasibility", 4), dim("risk", 3.5), dim("learning", 4.5)];
    render(<VerdictCard card={makeCard({ verdict: "PIVOT", abstained: ["demand_pain"], scores })}
                        ideaId="idea_1" version={1} />);
    expect(screen.getByTestId("abstain-note")).toHaveTextContent(/Demand & pain/);
    expect(screen.getByTestId("score-demand_pain")).toHaveTextContent("abstained");
  });

  it("says what is missing for insufficient evidence and shows no stability", () => {
    render(<VerdictCard card={makeCard({ verdict: "INSUFFICIENT_EVIDENCE", stability: null, score: null,
      missing: "2 sources on 1 platform; need 3 on 2", gates: { evidence: "fail", feasibility: "pass", risk: "pass", duplicate: "pass" },
      gate_details: { evidence: "only 2 sources" } })} ideaId="idea_1" version={1} />);
    expect(screen.getByRole("note")).toHaveTextContent("2 sources on 1 platform");
    expect(screen.getByTestId("score")).toHaveTextContent("—");
    expect(screen.getByTestId("stability")).toHaveTextContent(/no stability check/);
    expect(screen.getByText(/evidence gate: only 2 sources/)).toBeInTheDocument();
  });

  it("shows a null flip score as a dash, not 'null'", () => {
    render(<VerdictCard card={makeCard({ stability: "BORDERLINE", sensitivity: { runs: 14, flipped: 1,
      flips: [{ change: "risk weight +20%", score: null, verdict: "NO-GO" }] } })} ideaId="idea_1" version={1} />);
    expect(screen.getByTestId("flip-score")).toHaveTextContent("score —");
    expect(document.body).not.toHaveTextContent("null");
  });

  it("starts a challenge for one dimension and a what-if for one listed change", async () => {
    const challenge = vi.spyOn(api, "challenge").mockResolvedValue({ run_id: "run_c" });
    const whatif = vi.spyOn(api, "whatif").mockResolvedValue({ run_id: "run_w", new_version: 2 });
    const onRun = vi.fn();
    const card = makeCard({ verdict: "PIVOT", score: 64.1, what_would_make_go: [{
      change: "raise competition 2 → 3", changes: [{ dimension: "competition", from_score: 2, to_score: 3 }],
      total_raise: 1, new_score: 71.2, new_verdict: "GO", stable: false }] });
    render(<VerdictCard card={card} ideaId="idea_1" version={1} onRun={onRun} />);
    await userEvent.selectOptions(screen.getByLabelText("objection to test for Competition"), "2");
    await userEvent.click(screen.getAllByText("Challenge")[1]);  // competition, the third objection
    expect(challenge).toHaveBeenCalledWith("idea_1", 1, "competition", 2);
    await userEvent.click(screen.getByText("Try this"));
    expect(whatif).toHaveBeenCalledWith("idea_1", 1, 0);
    expect(onRun).toHaveBeenNthCalledWith(1, "run_c");
    expect(onRun).toHaveBeenNthCalledWith(2, "run_w");
    expect(screen.getByText(/\(borderline\)/)).toBeInTheDocument();
  });

  it("links evidence quotes to their source", () => {
    render(<VerdictCard card={makeCard()} ideaId="idea_1" version={1} />);
    const link = screen.getAllByRole("link", { name: "I lose hours booking" })[0];
    expect(link).toHaveAttribute("href", "https://x.example/1");
    expect(link).toHaveAttribute("rel", expect.stringContaining("noopener"));
  });
});

describe("clarifying question and approval", () => {
  it("sends the answer with the question id", async () => {
    const answer = vi.spyOn(api, "answer").mockResolvedValue(undefined);
    const onSent = vi.fn();
    render(<QuestionPanel runId="run_1" q={{ id: "run_1-q1", text: "Who is this for?" }} onSent={onSent} />);
    const send = screen.getByText("Answer");
    expect(send).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Who is this for?"), " lab managers ");
    await userEvent.click(send);
    expect(answer).toHaveBeenCalledWith("run_1", "run_1-q1", "lab managers");
    expect(onSent).toHaveBeenCalled();
  });

  it("states the cost before asking, and sends approve or decline", async () => {
    const approve = vi.spyOn(api, "approve").mockResolvedValue(undefined);
    render(<ApprovalModal runId="run_1" onSent={() => {}}
      a={{ id: "run_1-a1", action: "deep_search", estimate: { pages: 6 }, remaining: { pages: 40 } }} />);
    expect(screen.getByRole("dialog")).toHaveTextContent("6 pages");
    expect(screen.getByRole("dialog")).toHaveTextContent("40 left");
    await userEvent.click(screen.getByText("Continue without"));
    expect(approve).toHaveBeenCalledWith("run_1", "run_1-a1", "decline");
    await userEvent.click(screen.getByText("Approve"));
    expect(approve).toHaveBeenLastCalledWith("run_1", "run_1-a1", "approve");
  });
});

describe("review follow-ups", () => {
  it("finds evidence by the contract's evidence_id as well as by id", () => {
    const base = makeCard();
    const evidence = base.evidence.map(({ id, ...rest }) => ({ ...rest, evidence_id: id }));
    render(<VerdictCard card={{ ...base, evidence }} ideaId="idea_1" version={1} />);
    expect(screen.getAllByRole("link", { name: "I lose hours booking" })[0]).toBeInTheDocument();
  });

  it("shows a what-if score with two decimals so 69.96 is not read as 70", () => {
    const card = makeCard({ verdict: "PIVOT", score: 64.1, what_would_make_go: [{
      change: "raise competition 2 → 3", changes: [{ dimension: "competition", from_score: 2, to_score: 3 }],
      total_raise: 1, new_score: 69.96, new_verdict: "PIVOT", stable: true }] });
    render(<VerdictCard card={card} ideaId="idea_1" version={1} />);
    expect(screen.getByText(/score 69\.96/)).toBeInTheDocument();
  });

  it("asks about a run budget in plain words and offers Continue or Stop", async () => {
    const approve = vi.spyOn(api, "approve").mockResolvedValue(undefined);
    render(<ApprovalModal runId="run_1" onSent={() => {}}
      a={{ id: "run_1-b1", action: "continue_over_budget", reason: "the run reached its steps budget" }} />);
    expect(screen.getByRole("dialog")).toHaveTextContent("reached its budget");
    await userEvent.click(screen.getByText("Continue"));
    expect(approve).toHaveBeenCalledWith("run_1", "run_1-b1", "approve");
  });

  it("cannot approve a search whose cost is unknown, and shows tokens and cost when known", async () => {
    const { unmount } = render(<ApprovalModal runId="run_1" onSent={() => {}}
      a={{ id: "run_1-a1", action: "deep_search" }} />);
    expect(screen.getByText("Approve")).toBeDisabled();
    unmount();
    render(<ApprovalModal runId="run_1" onSent={() => {}}
      a={{ id: "run_1-a2", action: "deep_search", estimate: { pages: 6, tokens: 1200, usd: 0.0123 } }} />);
    expect(screen.getByRole("dialog")).toHaveTextContent("1200 tokens");
    expect(screen.getByRole("dialog")).toHaveTextContent("$0.012");
  });

  it("sends one decision even when the button is clicked twice, and Escape declines", async () => {
    let release: () => void = () => {};
    const approve = vi.spyOn(api, "approve").mockImplementation(
      () => new Promise<void>((res) => { release = res; }));
    render(<ApprovalModal runId="run_1" onSent={() => {}}
      a={{ id: "run_1-a1", action: "deep_search", estimate: { pages: 6 } }} />);
    const btn = screen.getByText("Approve");
    await userEvent.click(btn);
    await userEvent.click(btn);
    expect(approve).toHaveBeenCalledTimes(1);
    expect(btn).toBeDisabled();
    release();
  });

  it("Escape on the dialog declines instead of leaving the run waiting", async () => {
    const approve = vi.spyOn(api, "approve").mockResolvedValue(undefined);
    render(<ApprovalModal runId="run_1" onSent={() => {}}
      a={{ id: "run_1-a1", action: "deep_search", estimate: { pages: 6 } }} />);
    fireEvent(screen.getByRole("dialog"), new Event("cancel", { cancelable: true }));
    expect(approve).toHaveBeenCalledWith("run_1", "run_1-a1", "decline");
  });
});

import { App } from "./App";

describe("Nav", () => {
  const gateway = (profileStatus: number) => vi.fn(async (url: string) =>
    url.endsWith("/auth/login") ? new Response(JSON.stringify({ status: "ok" }), { status: 200 })
      : new Response(JSON.stringify({ error: "x", message: "x" }), { status: profileStatus }));

  it("shows Log in and Register, not Log out, without a session", async () => {
    vi.stubGlobal("fetch", gateway(401));
    render(<MemoryRouter initialEntries={["/discover"]}><App /></MemoryRouter>);
    expect(await screen.findByRole("link", { name: "Log in" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Register" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Log out" })).toBeNull();
  });

  it("shows only Log out with a session, also before a profile exists", async () => {
    vi.stubGlobal("fetch", gateway(404));
    render(<MemoryRouter initialEntries={["/discover"]}><App /></MemoryRouter>);
    expect(await screen.findByRole("button", { name: "Log out" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Log in" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Register" })).toBeNull();
  });
});

describe("Discover", () => {
  it("never offers more ideas than M3 validates (#81)", () => {
    render(<MemoryRouter><Discover /></MemoryRouter>);
    const box = screen.getByLabelText(/how many/i) as HTMLInputElement;
    expect(box.max).toBe(String(MAX_IDEAS));
    fireEvent.change(box, { target: { value: "10" } });
    expect(box.value).toBe(String(MAX_IDEAS));
  });
});
