# 0016: Member 1 writes the last fixes in Member 2's modules (#81, #75, #53)

**Status:** DECIDED (Member 1, 2026-12-06). Member 2 confirms by approving the PR that adds this record.

## Context

Three issues were still open on the last night before the report, while Member 2's PC was busy with the M10t fine-tuning run:
- **#81 (M8):** Discover returns one idea.
- **#75 (M12, M3):** a hosted-model 429 at the critic turns into a 502, which fails the Discover.
- **#53 (M12 with M5 and M6):** the end-to-end poisoned-page test (G§7).

CLAUDE.md §1.22 assigns M3, M8 and M12 to Member 2 and says commits come from the owner's account. Member 1 asked for the fixes to be written now, from their own account (grilled 2026-12-06).

## Options

1. **Leave them to Member 2.** Rejected: their machine is busy with fine-tuning, and #75 makes live Discover fail, which the demo needs.
2. **Member 1 writes them, and Member 2 commits them from their account.** Rejected: the contribution table must match the git history (D§6 item 5). Committing someone else's work under your name is the mismatch §1.22 exists to prevent.
3. **Member 1 writes and commits them as `Nu-AbdulRehman`; Member 2 reviews.** Chosen.

## Decision

- Member 1 writes the fixes and tests for #81, #75 and #53 under their own account (#81 and #75 in one PR). Member 2 reviews it as usual (G§4.2).
- The contribution table and report say that these fixes in M3, M8 and M12 are Member 1's. Module ownership does not change: Member 2 still owns M3, M8 and M12.
- **#81:**
  - `prompts/ideator@v2.yaml` asks for exactly `{max_ideas}` distinct ideas. v1 stays (§1.12), and `config/agents.yaml` (new `prompts:` map) points at v2. The prompt version is no longer hard-coded as `@v1` in `agents/main.py`.
  - The UI caps the count at `max_validate` (3), so it no longer promises 1–10.
- **#53** follows in its own PR: it needs a live-cluster script, and the two fixes above shouldn't wait for it.
- **#75:**
  - The critic waits once for M5's `Retry-After`, bounded by `critic.rate_wait_max_s` in `config/budgets.yaml` (version b2).
  - A second 429 is answered as a 429 naming the rate limit, not as a 502.
  - M3 ends the run with a clear "rate limit reached, try again in about a minute" message, never a 5xx.

## Why

Each fix is small and sits at the root cause the issue names, and each has a test that fails without it (§1.20). Recording the exception keeps the git history and the contribution table honest.

## Cost

Member 2 reviews code in their own modules that they didn't write. The `ideator@v2` change needs a new evaluation (§1.12). That evaluation is folded into the tuning run, which happens after fine-tuning anyway.

## AI use

Claude Code wrote the fixes and this record from the issue analyses. Member 1 chose option 3 when asked.
