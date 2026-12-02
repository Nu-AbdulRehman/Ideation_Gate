# 0003 — Shared contracts library and Docker build context

| | |
|---|---|
| **Title** | Where the G§2 schemas live, and how service images get them |
| **Status** | DECIDED (Member 1, 2026-12-02); Member 2 to confirm in review |
| **Context** | CLAUDE.md §3: each contract has exactly one schema and every module imports it. Each module is its own image (G§4.1). A service image built from `services/<svc>` alone can't see a shared folder. |
| **Options** | (1) `libs/` package (`contracts`, `common`) installed into each image; images built with the repo root as context: `docker build -f services/<svc>/Dockerfile .`. (2) Publish `libs` to a package index and pin it per service. (3) Copy the schemas into each service. (4) JSON Schema files only, with generated models per service. |
| **Decision** | (1). |
| **Why** | (2) needs a registry and a release step for every schema change, too slow for four days. (3) breaks "defined once" and drifts. (4) adds a code generator and still needs a shared folder in the build. (1) is one `COPY libs` line; a `.dockerignore` at the root keeps the context small. |
| **Cost** | Builds need the root context; the root `.dockerignore` must stay tight. `services/verdict` currently builds from its own folder and keeps local copies of the score/verdict models; it can switch to `libs/contracts` when convenient (its TODO). |
| **AI use** | Options drafted with Claude Code (`ponytail`); accepted. |
