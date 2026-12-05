# M3 Orchestrator: workflow spec

Moved from the root `CLAUDE.md` so it loads only when work touches this folder. The root file's HARD rules still apply.

- **Workflows are state machines (D§3.1, D§3.2).** Discover: request → niches → ideator →
  gap analyst → skeptic → critic (steps 3–6 loop, at most 3 rounds) → validate → result.
  Validate: intake (clarify only if the answer changes the result, U5) → evidence →
  4 scorers in parallel → features → verdict → challenge → stability → card. Each
  transition is traced, and a re-run re-runs only what changed (D§4 M3).
