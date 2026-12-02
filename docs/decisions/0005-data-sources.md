# 0005 — Data sources for the scouts

| | |
|---|---|
| **Title** | Which ≥ 3 public sources feed the knowledge base |
| **Status** | ASSUMED (Member 1, 2026-12-02). Confirm with Member 2; Product Hunt depends on its developer token arriving. |
| **Context** | D§4 M4 needs at least 3 sources; G§5 says official APIs first, no logins, no private data. The evidence gate needs ≥ 2 platforms per idea (D§5.2). |
| **Options** | YC directory, Hacker News, GitHub, Product Hunt, Reddit. |
| **Decision** | Hacker News (Algolia search API + Firebase item API), GitHub REST (repositories by topic, open `enhancement` issues), Product Hunt API v2 (GraphQL posts by topic). Reddit official API is the fallback third source. |
| **Why** | HN gives both launches (Show HN) and pain points (Ask HN) with no key. GitHub gives products and missing-feature complaints with a read-only token. Product Hunt gives launched products with names, taglines and topics. The YC directory has no official public API (scraping it is ruled out by G§5). Reddit's API needs an approved app, which may be slow. |
| **Cost** | Product Hunt's token and GitHub's PAT must be requested by Member 1 and stored only in the `source-keys` Secret. Without the PH token we fall back to Reddit. |
| **AI use** | Drafted with Claude Code (`ponytail`); the source list comes from the plan. |
