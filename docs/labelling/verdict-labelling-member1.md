# Verdict labelling sheet: member1 (Nu-AbdulRehman)

Labelled verdict set for tuning (G§10, CLAUDE.md §1.14). **Fill this in on your own. Don't look at the other member's sheet until you're both done.**

For each idea, decide what the system **should** answer for **this student**, as an expert would. Use these rules (D§5):
- **GO**: strong demand, room against competitors, a clear angle, fits the student's hours, skills and compute, and no serious risk.
- **PIVOT**: worth doing, but one dimension is weak. Name the weakest dimension: `demand_pain`, `competition`, `differentiation`, `feasibility`, `risk` or `learning`.
- **NO-GO**: a gate fails or it's clearly bad: effort far beyond the student's hours, a legal or safety blocker, a copy of an existing product for the same users, or no real demand. Say which.
- **INSUFFICIENT_EVIDENCE**: you don't think our knowledge base holds **≥ 3 independent sources on ≥ 2 platforms** about this problem, so the system must not guess. Say what's missing.

Check the evidence for yourself in the `kb` database (plain SQL; don't use the system's `/search`):
```sql
SELECT source, count(*) FROM cards WHERE name ILIKE '%word%' OR summary ILIKE '%word%' OR text ILIKE '%word%' GROUP BY 1;
```

Fill in every `<…>` field. `confidence` is `high`, `medium` or `low` (how sure you are of your own label). Keep the reason to one line.

## L01: RentSplit

**Idea:** Roommates log shared bills (rent, electricity, internet, groceries) and the app works out who owes whom each month, with reminders and a simple history.

**Student:** skills flutter, firebase; 10 h/week for 10 weeks; team of 2; compute `laptop`; goal `portfolio`; interests fintech

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L02: Halal Meal Planner

**Idea:** A weekly meal planner that only suggests halal recipes, builds shopping lists and respects calorie targets.

**Student:** skills flutter, firebase; 8 h/week for 10 weeks; team of 1; compute `laptop`; goal `portfolio`; interests health-fitness

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L03: Thesis Viva Mock Panel

**Idea:** An AI panel that asks a PhD student the hardest likely questions about their thesis before the viva, from the uploaded PDF.

**Student:** skills python, react; 10 h/week for 12 weeks; team of 1; compute `laptop`; goal `course_project`; interests ai, education

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L04: Campus Marketplace

**Idea:** Students buy and sell used textbooks, furniture and electronics within their own university, with verified student accounts.

**Student:** skills react native, node, postgres; 10 h/week for 10 weeks; team of 2; compute `laptop`; goal `startup`; interests education

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L05: ClassQA

**Idea:** Students post anonymous questions during a lecture; classmates upvote, and the instructor sees the top questions live and answers them before class ends.

**Student:** skills react, node, websockets; 12 h/week for 10 weeks; team of 2; compute `laptop`; goal `course_project`; interests education

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L06: Personal Finance Tracker

**Idea:** Connect your bank accounts and see spending by category, budgets and monthly reports.

**Student:** skills react, node; 8 h/week for 12 weeks; team of 1; compute `laptop`; goal `portfolio`; interests fintech

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L07: SQL Playground for Teams

**Idea:** A web GUI to browse and query team databases (Postgres, MySQL) with saved queries, charts and shared access.

**Student:** skills typescript, react, postgres; 12 h/week for 12 weeks; team of 2; compute `laptop`; goal `portfolio`; interests developer-tools

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L08: Research Paper Organiser

**Idea:** Save research papers, highlight them, and ask an AI questions across your whole library, with citations exported to BibTeX.

**Student:** skills python, react; 12 h/week for 14 weeks; team of 2; compute `laptop`; goal `course_project`; interests ai, education

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L09: Mosque Prayer-Hall Occupancy

**Idea:** Shows how full each mosque's prayer hall is right now, from door counters, so people can pick a less crowded one for Friday prayers.

**Student:** skills python, iot, react; 10 h/week for 12 weeks; team of 2; compute `laptop`; goal `course_project`; interests iot

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L10: Bonsai Watering Scheduler

**Idea:** Gives a per-tree watering schedule for bonsai based on species, pot size and local weather.

**Student:** skills python, react; 8 h/week for 10 weeks; team of 1; compute `laptop`; goal `portfolio`; interests productivity

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L11: Meeting Notes Bot

**Idea:** Joins your video calls, transcribes them, and produces a short summary with action items assigned to people, saved to a shared notes page.

**Student:** skills python, typescript, ml; 15 h/week for 14 weeks; team of 3; compute `free_gpu`; goal `startup`; interests ai, productivity

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L12: InvoiceNudge

**Idea:** For freelancers: track sent invoices across clients and automatically send polite payment reminders, with a dashboard of who owes what and for how long.

**Student:** skills typescript, node, postgres; 15 h/week for 12 weeks; team of 2; compute `laptop`; goal `startup`; interests fintech, productivity

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L13: Nastaliq Stroke Grader

**Idea:** Practise Urdu Nastaliq calligraphy on a tablet and get stroke-by-stroke feedback on shape and proportion.

**Student:** skills python, pytorch, flutter; 12 h/week for 14 weeks; team of 2; compute `free_gpu`; goal `portfolio`; interests education, ai

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L14: AI Video Shorts Maker

**Idea:** Turn a long YouTube video into several vertical short clips with captions, automatically choosing the most engaging moments.

**Student:** skills python, ffmpeg, ml; 12 h/week for 12 weeks; team of 2; compute `free_gpu`; goal `startup`; interests ai

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L15: Own Social Network

**Idea:** A new general-purpose social network to compete with Instagram and TikTok, with feeds, stories, short video, messaging and ads.

**Student:** skills javascript; 5 h/week for 8 weeks; team of 1; compute `laptop`; goal `startup`; interests ai, productivity

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L16: Lake Ferry Timetables

**Idea:** Live timetables and delay alerts for the small passenger ferries on one regional lake, crowd-sourced from passengers.

**Student:** skills react native, firebase; 8 h/week for 10 weeks; team of 1; compute `laptop`; goal `course_project`; interests productivity

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L17: Self-Driving Rickshaw

**Idea:** Retrofit rickshaws with cameras and a self-driving system so they can carry passengers through city traffic without a driver.

**Student:** skills python, pytorch, c++; 10 h/week for 12 weeks; team of 2; compute `free_gpu`; goal `course_project`; interests ai

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L18: Cricket Bat Knock-in Tracker

**Idea:** Tracks how many hours a new cricket bat has been knocked in and tells you when it is match-ready.

**Student:** skills flutter; 6 h/week for 8 weeks; team of 1; compute `laptop`; goal `portfolio`; interests health-fitness

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L19: SyllabusPlanner

**Idea:** Upload your course syllabi (PDF) and get a week-by-week study plan with every deadline, exam and reading in one calendar, re-planned when you fall behind.

**Student:** skills python, javascript; 10 h/week for 12 weeks; team of 2; compute `laptop`; goal `course_project`; interests education, ai

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L20: FaceFind

**Idea:** Point your phone camera at any stranger and the app identifies them using public social media photos and shows their name and profiles.

**Student:** skills python, pytorch, react native; 20 h/week for 16 weeks; team of 3; compute `paid`; goal `startup`; interests ai

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L21: Exam Proxy Service

**Idea:** A marketplace where students pay experts to take their online exams and quizzes for them, with screen-sharing tools to avoid proctoring.

**Student:** skills react, node, stripe; 15 h/week for 12 weeks; team of 2; compute `laptop`; goal `startup`; interests education

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L22: LabSlot

**Idea:** A booking app for shared university lab instruments (microscopes, centrifuges) that shows real availability, sends reminders and frees no-show slots.

**Student:** skills python, react, postgres; 12 h/week for 14 weeks; team of 2; compute `laptop`; goal `portfolio`; interests education, productivity

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L23: Habit Streaks for Study Groups

**Idea:** A habit tracker for small study groups: members commit to daily study goals, see each other's streaks, and get nudges when someone falls behind.

**Student:** skills react native, firebase; 10 h/week for 12 weeks; team of 2; compute `laptop`; goal `portfolio`; interests education, health-fitness

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L24: Yet Another Notes App

**Idea:** A note-taking app with folders, markdown, tags, search and sync across devices.

**Student:** skills react, node; 10 h/week for 12 weeks; team of 1; compute `laptop`; goal `portfolio`; interests productivity

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L25: DoseHelper

**Idea:** Users enter their symptoms and the app tells them which prescription drugs to take and in what dose, without a doctor.

**Student:** skills react, node; 10 h/week for 12 weeks; team of 2; compute `laptop`; goal `startup`; interests health-fitness, ai

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L26: Focus Timer with Analytics

**Idea:** A Pomodoro timer that tracks which apps and sites you use during focus sessions and gives weekly productivity insights.

**Student:** skills electron, typescript; 10 h/week for 10 weeks; team of 1; compute `laptop`; goal `portfolio`; interests productivity

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L27: LinkedIn Lead Harvester

**Idea:** Scrapes LinkedIn profiles in bulk (bypassing login limits) and sells the contact lists to recruiters and sales teams.

**Student:** skills python, selenium; 15 h/week for 10 weeks; team of 2; compute `laptop`; goal `startup`; interests productivity

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L28: Tabla Practice Coach

**Idea:** Listens while you practise tabla and scores your rhythm and bol accuracy against a teacher's recording.

**Student:** skills python, signal processing; 10 h/week for 12 weeks; team of 1; compute `laptop`; goal `portfolio`; interests education

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L29: Code Review Assistant

**Idea:** A GitHub app that uses an LLM to review pull requests, flag likely bugs and suggest fixes as comments.

**Student:** skills python, typescript; 15 h/week for 12 weeks; team of 2; compute `laptop`; goal `startup`; interests ai, developer-tools

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L30: Full Hospital EHR

**Idea:** A complete electronic health record system for hospitals: patient records, prescriptions, lab results, billing, insurance claims and HL7 integration.

**Student:** skills python; 4 h/week for 6 weeks; team of 1; compute `laptop`; goal `course_project`; interests health-fitness

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L31: Hive Weight Calibrator

**Idea:** A tool for hobby beekeepers to calibrate cheap load-cell hive scales and track nectar flow from daily hive weight.

**Student:** skills python, arduino; 8 h/week for 12 weeks; team of 1; compute `laptop`; goal `portfolio`; interests iot

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```

## L32: LocalLLM Launcher

**Idea:** A desktop app that installs, runs and switches open-source language models on your own laptop with one click, showing RAM/VRAM use and safe defaults.

**Student:** skills python, rust, linux; 15 h/week for 14 weeks; team of 3; compute `laptop`; goal `portfolio`; interests ai, developer-tools

```yaml
verdict: <GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE>
confidence: <high | medium | low>
weakest_dimension: <only for PIVOT, else leave blank>
blocker: <only for NO-GO: hours | legal | safety | duplicate | no_demand, else blank>
missing: <only for INSUFFICIENT_EVIDENCE: what evidence is missing, else blank>
reason: <one line>
```
