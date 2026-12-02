# 0001 — Git flow: feature branch → `dev` → `main`

| | |
|---|---|
| **Title** | Branching and merge flow |
| **Status** | DECIDED (both members, 2026-12-01) |
| **Context** | G§4.2 requires `main` protected: PRs only, required checks, one review from the other member. Two people push many small branches over four days, and Jenkins deploys whatever lands on `main`. |
| **Options** | (1) Feature branches straight into `main`. (2) Feature → `dev` → `main`, both protected. (3) Trunk on `main` with feature flags. |
| **Decision** | (2). Feature branches are cut from `dev` and merge into `dev` through a reviewed PR with green checks. `main` only receives release PRs from `dev`, which Jenkins then deploys. |
| **Why** | (1) makes every merge a deploy, so half-integrated work reaches the test cluster. (3) needs flag plumbing we don't have time to build. (2) lets us integrate on `dev` during the day and release a known-good state each evening (schedule). |
| **Cost** | One extra PR per release, and a branch to keep in sync. |
| **AI use** | Written with Claude Code from the team's decision; accepted as-is. |
