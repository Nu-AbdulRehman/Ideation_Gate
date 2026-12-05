# How we write the retrieval queries (D§4 M6, G§8.1)

The retrieval gate checks that M6 finds the right cards. It is only worth anything if *we*
decide what "right" means, without looking at what the system returns (CLAUDE.md §1.14). This
guide is the process. Plan on about 2 hours each: 10 queries per member, 20 in total.

## 0. Setup (10 min)

1. Load the current snapshot, `kb-snapshot-2026-12-05` (11,532 cards from HN, GitHub and Product Hunt):
   `scripts/seed_snapshot.sh` (compose) or `scripts/seed_cluster.sh` (k3d).
2. Open a SQL shell on the `kb` database. Use it for every lookup in this guide, never `/search` or the UI:
   ```bash
   docker compose exec postgres psql -U ideagate -d kb
   # or: kubectl exec -it -n idea-validator postgres-0 -- psql -U ideagate -d kb
   ```
3. Each of you writes your queries in your own scratch file first. Merge them into
   `eval/retrieval/queries.yaml` at the end (step 5).

## 1. Write the query, before looking at any data (2 min each)

Picture a student using the system and write what they would type. Rules:
- 3–10 words, in plain language. No card names, product names or ids.
- One need per query. "habit tracker *and* budgeting app" is two queries.
- Make some queries use different words from the cards: "split rent with roommates" when cards say "shared expenses". Those test whether search finds meaning, not just matching words.

Cover this mix across the 20. Each of you takes about half of each row:

| Kind | Count | Example wording (topic only) | `filters` |
|---|---|---|---|
| Problem in the student's words | 5 | "freelancers chasing unpaid invoices" | `{}` |
| Product type (competitors) | 4 | "self-hosted habit tracker app" | `{kind: [product]}` |
| Complaints only (gaps) | 3 | "students frustrated with group project coordination" | `{kind: [complaint]}` |
| One source, at least 1 Product Hunt | 3 | "AI meeting notes tool" | `{source: [producthunt]}` |
| Recent only (trends) | 2 | "AI tool to summarise research papers" | `{date_from: 2025-06-01}` |
| Different words from the cards | 3 | "app to split rent with roommates" | `{}` |

Spread the topics: dev tools, education, health and fitness, fintech, productivity, AI and no-code. Agree on a quick split so you don't both write "habit tracker".

## 2. Find the candidates by hand (5–8 min each)

Brainstorm 4–8 words and synonyms, then search names, summaries *and* chunk text:

```sql
-- candidates by name or summary
SELECT id, source, is_product, is_complaint, published_at::date, name, left(summary, 90)
FROM cards
WHERE name    ILIKE ANY (ARRAY['%invoice%','%billing%','%unpaid%','%late payment%'])
   OR summary ILIKE ANY (ARRAY['%invoice%','%billing%','%unpaid%','%late payment%'])
ORDER BY source, name;

-- cards that mention it only in the body text
SELECT DISTINCT k.id, k.source, k.name
FROM chunks c JOIN cards k ON k.id = c.card_id
WHERE c.text ILIKE '%chasing clients%' OR c.text ILIKE '%payment reminder%';
```

Keep adding synonyms until two new words in a row turn up nothing new. Apply the query's
filter in SQL as well (`AND source = 'producthunt'`, `AND is_complaint`,
`AND published_at >= '2025-06-01'`). A card that fails the filter can never be relevant.

## 3. Judge each candidate (the important step)

Read each candidate's `summary`, and its text if you're unsure (`SELECT text FROM cards WHERE id = '...'`).
Mark a card **relevant** only if it would genuinely help a student with *this* query: it describes the same problem, the same kind of product, or direct evidence about it.

| Relevant | Not relevant |
|---|---|
| A complaint about chasing late invoices, for the invoice query | A general accounting suite that mentions invoices once |
| A habit-tracker repo, for "habit tracker app" | A to-do app with a "streaks" feature |
| A PH launch that splits shared expenses, for the rent query | A banking app |

- **Target 3–15 relevant cards per query.** With 1, recall is all-or-nothing; with 40, the query is too broad, so narrow it.
- **If nothing is relevant,** rewrite the query (step 1). Never drop the hard part to make it pass.
- **Write borderline calls in `note`.** These notes are what makes the set defensible in the report.

## 4. Record the query (1 min)

```yaml
  - id: q07                       # next free id
    author: member2               # member1 | member2
    query: "students frustrated with group project coordination"
    filters: {kind: [complaint]}
    relevant: [card_..., card_..., card_...]   # ids from the SQL you read, nothing else
    note: "excluded generic chat apps; kept two HN threads about free-riders"
```

## 5. Cross-check each other (20 min, together)

1. Swap 3 queries each. For each one, the *other* member runs their own SQL and judges independently, without seeing the list.
2. Compare the lists. Agreement under about 70% means the query is ambiguous: tighten its wording or `note`, and agree on the final list.
3. Record disagreements you settled in `note` ("M1 included X, M2 excluded; kept, because …").
4. Merge everything into `eval/retrieval/queries.yaml` under `queries:` and commit it on a branch, through a PR reviewed by the other member.

## 6. Measure, choose, freeze

```bash
python eval/retrieval/metrics.py                         # self-check of the metric code
python eval/retrieval/run_eval.py --kb http://127.0.0.1:8106
```

This prints recall@5, recall@10, MRR@10 and nDCG@10 for vector, keyword, hybrid and hybrid + rerank.
1. Pick the variant to ship (likely hybrid + rerank), and record the table and the choice in a decision record.
2. Run `run_eval.py --write-baseline`, and commit `eval/baselines/retrieval.json` **on its own**, with the reason in the message. From then on the `retrieval-gate` CI job fails if a change drops below it.

## Never

- Copy a query or an id from `/search`, the UI, the M7 niche lists, or a Claude answer.
- Edit a query or its `relevant` list after the baseline exists to make the gate pass. Only change the baseline after a deliberate, measured improvement, in its own commit.
- Use `niche` filters: the niche ids change on every M7 rebuild (30 → 20 on 2026-12-05).
- Tune retrieval first and write queries afterwards.

**Done when:** 20 or more queries; each has 3–15 hand-judged ids and an author; the cross-check is recorded; the baseline is committed; and CI shows `retrieval-gate` green.
