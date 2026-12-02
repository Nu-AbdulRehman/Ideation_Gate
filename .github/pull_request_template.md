Closes #

## What and why
<!-- One purpose per PR. Cite modules and sections: M5, D§4, G§5. -->

## Pre-PR hardening review (CLAUDE.md §6 rule 4)
<!-- ≥3 findings with file:line, each fixed in a commit or marked WONTFIX with a reason. -->
1.
2.
3.

## Checklist (CLAUDE.md §7)
- [ ] No model decides or adjusts a verdict; no score or claim without evidence ids
- [ ] Thin evidence ends in INSUFFICIENT_EVIDENCE; fetched text is never obeyed
- [ ] Only M5 reaches the internet; every loop, retry and call has a budget or timeout
- [ ] No secret, private data or unbounded label in code, logs, traces or responses
- [ ] Tests fail without the implementation; ruff, mypy and pytest pass
- [ ] `docs/AI-USAGE.md` updated (skill rows + task log)
