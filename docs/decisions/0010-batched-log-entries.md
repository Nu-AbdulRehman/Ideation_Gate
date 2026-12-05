# 0010 — Shared logs are updated in batched log-only PRs

| | |
|---|---|
| **Title** | How feature PRs record their `docs/AI-USAGE.md` and `docs/failure-log.md` entries |
| **Status** | DECIDED (Member 1, 2026-12-05); Member 2 to confirm in review |
| **Context** | Every PR appended its entries to the end of the same two files, so after any merge into `dev` every other open PR conflicted. Fixing a conflict is a push, and the ruleset dismisses approvals on push (G§4.2, CLAUDE.md §1.2). On 2026-12-05, #35–#37 were approved but blocked, and #25, #26, #30 and #31 each lost an approval to a log-only conflict fix. |
| **Options** | (1) Feature PRs leave both logs alone: entries go in the PR description under `## Log entries`, and one log-only PR adds them (at least daily, and before any release PR). (2) Resolve each conflict as it comes and ask for re-approval. (3) Turn off "dismiss stale approvals". |
| **Decision** | (1). |
| **Why** | (2) costs a review round per PR per merge, and it grows with the number of open PRs. (3) would also let real code changes merge on an old approval. (1) removes the conflict entirely, keeps the stale-approval rule, and loses no disclosure: each entry is written when the work happens (in the PR description) and lands in the file within a day. |
| **Cost** | The file lags its PRs by up to a day. Someone has to open the batch PR: the member who merged last that day. The submitted log (D§6 item 4) must be complete, so the release PR into `main` waits for the batch. |
| **AI use** | Claude Code proposed the options (`ponytail`) after the loop showed up on #30–#37; Member 1 chose (1). |
