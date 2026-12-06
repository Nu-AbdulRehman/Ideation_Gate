import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "./api";
import { Validate } from "./pages/Validate";

// The live panel needs a real event stream; here it just reports "done" when clicked.
vi.mock("./components/LiveRunPanel", () => ({
  LiveRunPanel: ({ onDone }: { onDone?: () => void }) => <button onClick={onDone}>finish</button>,
}));

afterEach(() => vi.restoreAllMocks());

async function startRun() {
  vi.spyOn(api, "validate").mockResolvedValue({ run_id: "run_1", idea_id: "idea_1" } as never);
  render(<MemoryRouter><Validate /></MemoryRouter>);
  await userEvent.type(screen.getByLabelText(/Describe it/), "A booking app for shared lab gear");
  await userEvent.click(screen.getByText("Validate"));
  await userEvent.click(await screen.findByText("finish"));
}

describe("Validate page", () => {
  it("limits the idea text to what the gateway accepts (2000)", () => {
    render(<MemoryRouter><Validate /></MemoryRouter>);
    expect(screen.getByLabelText(/Describe it/)).toHaveAttribute("maxlength", "2000");
  });

  it("says so when the card is not there yet (404) instead of failing silently", async () => {
    vi.spyOn(api, "run").mockResolvedValue({ state: "DONE", version: 1, result: {} } as never);
    vi.spyOn(api, "card").mockRejectedValue(new ApiError(404, "not_found", "no verdict"));
    await startRun();
    expect(await screen.findByRole("alert")).toHaveTextContent("No verdict card yet");
  });

  it("shows an error when the run record can't be read", async () => {
    vi.spyOn(api, "run").mockRejectedValue(new TypeError("network"));
    await startRun();
    expect(await screen.findByRole("alert")).toHaveTextContent("Can't reach the server");
  });
});
