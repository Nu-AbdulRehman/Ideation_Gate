# 0008 — The feasibility score leaves effort against hours to the M11 gate

| | |
|---|---|
| **Title** | What the M9/M10 feasibility score measures, given that M11 already has a feasibility gate |
| **Status** | ACCEPTED (Member 2, 2026-12-02). Member 1 to confirm in the #25 review. |
| **Context** | D§5.1 defines Feasibility as fitting the student's hours, skills and compute. D§5.2 also has a feasibility gate in M11: effort_hours > available_hours is NO-GO. `feasibility@v1` first scored mainly effort as a share of hours. That counts the hours twice: once in the gate and once through the score's weight (25–35 % for portfolio and course-project goals). It also left the training data unlabellable, because `jobs/finetune/features.py` cannot compute effort_hours. Effort comes from component sizing (S/M/L/XL × 1.3), which needs the scorer's component list. |
| **Options** | (a) The labeller lists components and code sizes them, as M9 will at serving time, and the score keeps effort. (b) The score covers skills, compute and component difficulty or access only, and effort vs hours stays in the M11 gate. (c) Leave feasibility rows out of the first labelling run. |
| **Decision** | (b). `feasibility@v1` anchors and examples no longer mention effort or hours. Its FEATURES are `skill_overlap`, `skills_to_learn` and `profile_compute`. `check_rubrics.py` rejects `effort_hours`/`available_hours` in feasibility examples. |
| **Why** | (a) keeps the double count, and it makes the training labels depend on a model's component list that the student model never sees. (c) leaves a sixth of the dataset unlabelled and only postpones the question. With (b), each fact is judged once: the gate fails a plan that doesn't fit the hours, and the score ranks plans that fit by how reachable they are for this student. |
| **Cost** | A plan that fits the hours with no margin (say 98 %) is no longer scored lower than one at 40 %. Margin now shows only in the gate's pass/fail and in the effort numbers on the card. If the labelled verdict set (G§10) shows this matters, a later `feasibility@v2` can add a margin criterion, with a new evaluation. |
| **AI use** | Claude Code found the missing effort feature while checking rubric features against `features.py`, and drafted the options. Member 2 chose (b). |
