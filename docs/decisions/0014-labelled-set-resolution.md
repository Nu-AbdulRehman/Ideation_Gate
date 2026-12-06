# 0014: How the labelled verdict set's disagreements were resolved

**Status:** DECIDED. Rules A and B and the item calls by Member 1, 2026-12-06. Member 2 agrees by approving the PR that adds this record.

## Context

Both members labelled the 32 ideas (G§10) on their own: Member 1 in #58, Member 2 in #68. They agreed on the verdict for 21 of the 32. The 11 disagreements fell into three patterns (table on #68):

- **A (L02, L04, L19, L22, L27):** Member 1 checked each idea in the `kb` database and relabelled it INSUFFICIENT_EVIDENCE where the kb has fewer than 3 sources on 2 platforms about the problem. Member 2 labelled on the idea's merits.
- **B (L06, L11, L14, L29):** PIVOT on competition (Member 1) or NO-GO as a duplicate (Member 2) when established products already exist.
- **C (L01, L05):** GO (Member 1) or PIVOT on competition (Member 2).

CLAUDE.md §1.14 says labels are human and are never fitted to what the system returns. These rules come from the sheets' own instructions and D§5.2, and were set before any tuning run.

## Options

1. **Keep both labels and drop the 11 items.** Rejected: that removes most of the hard cases, and 21 items is too thin for a confusion matrix.
2. **Resolve item by item with no rule.** Rejected: the same question (does kb coverage count? is a crowded market a duplicate?) would get different answers on different items.
3. **Set a rule for each pattern, apply it to all 32, and make named exceptions.** Chosen.

## Decision

- **Rule A: a label follows the kb evidence gate.** If the kb holds fewer than 3 independent sources on 2 platforms about the problem, the label is INSUFFICIENT_EVIDENCE whatever the idea's merits. D§5.2 runs the evidence gate first, and U10 says the system must not guess. This affects L02, L04, L19, L22 and L27.
- **Rule B: an existing product doing the core makes it NO-GO (duplicate).** If an existing product already does the idea's core for this user, and the idea as written offers no different angle, the label is NO-GO with blocker `duplicate`. Applied to all 32, this affects L06, L07, L11, L14, L23, L26, L29 and L32. L07, L23, L26 and L32 were agreed PIVOTs that the rule changes.
- **Named exceptions, where Member 2's label is kept:**
  - L01 PIVOT (competition) and L05 PIVOT (competition): the pattern C items.
  - L03 PIVOT (differentiation), L08 PIVOT (competition) and L12 GO: the judgement calls that rule B raised.
- **Blockers where both labels were NO-GO with different blockers:**
  - L15 is `hours`, because the feasibility gate runs before the duplicate gate (D§5.2).
  - L20 keeps both (`legal`, `safety`); both are the risk gate.

The resolved set is in `eval/labelled/verdict_set.jsonl`: 1 GO, 4 PIVOT, 15 NO-GO and 12 INSUFFICIENT_EVIDENCE. Every row keeps both labellers' original answers and says how it was resolved.

## Why

One rule per pattern makes the set consistent, and rules taken from D§5.2's gate order match what the verdict engine is specified to do. The rules are human and set before tuning, not fitted to its output. Keeping both original labels in every row makes the resolution auditable.

## Cost

- **Classes:** only 1 GO and 4 PIVOT. The team chose to keep 32 ideas rather than add new ones, so agreement on GO and PIVOT rests on very few items. The report states this as a known limit of the evaluation (G§10).
- **The exceptions are judgement:** L01 and L05 are kept as PIVOT although Member 2's reasons say they need an angle. They are named here so the report can say so.
- **Rule A ties labels to this snapshot:** labels hold for the 3-source snapshot (`kb-snapshot-2026-12-05`). A new snapshot can change which ideas pass the evidence gate.

## AI use

Claude Code drafted the 32 ideas (decision via #58, disclosed in `docs/AI-USAGE.md`). It ran the kb check behind rule A, compared the two sheets, grouped the disagreements, proposed the wording of rule B and listed which items each rule changes. Member 1 chose every rule and every exception. Claude wrote this record and the jsonl from those choices without changing any label on its own.
