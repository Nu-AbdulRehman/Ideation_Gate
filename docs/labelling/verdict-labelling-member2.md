# Verdict labelling sheet: member2 (MTH99910)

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
verdict: PIVOT
confidence: medium
weakest_dimension: competition
blocker: 
missing: 
reason: Real, common pain and fits 200 h of Flutter/Firebase, but Splitwise, Tricount and Splid already do this for roommates; needs an angle such as usage-based utility splits.
```

## L02: Halal Meal Planner

**Idea:** A weekly meal planner that only suggests halal recipes, builds shopping lists and respects calorie targets.

**Student:** skills flutter, firebase; 8 h/week for 10 weeks; team of 1; compute `laptop`; goal `portfolio`; interests health-fitness

```yaml
verdict: PIVOT
confidence: low
weakest_dimension: differentiation
blocker: 
missing: 
reason: Feasible in 80 h with a small recipe set, but mainstream planners already exclude pork and alcohol; halal only adds value with ingredient-level checks (gelatin, wine, enzymes).
```

## L03: Thesis Viva Mock Panel

**Idea:** An AI panel that asks a PhD student the hardest likely questions about their thesis before the viva, from the uploaded PDF.

**Student:** skills python, react; 10 h/week for 12 weeks; team of 1; compute `laptop`; goal `course_project`; interests ai, education

```yaml
verdict: PIVOT
confidence: medium
weakest_dimension: differentiation
blocker: 
missing: 
reason: Viva anxiety is real and it is easy to build in 120 h, but uploading the PDF to a general chatbot already does this; needs examiner personas, chapter coverage and answer feedback.
```

## L04: Campus Marketplace

**Idea:** Students buy and sell used textbooks, furniture and electronics within their own university, with verified student accounts.

**Student:** skills react native, node, postgres; 10 h/week for 10 weeks; team of 2; compute `laptop`; goal `startup`; interests education

```yaml
verdict: PIVOT
confidence: medium
weakest_dimension: competition
blocker: 
missing: 
reason: Students do trade used items, but free Facebook/WhatsApp campus groups and OLX already have the buyers; a new two-sided market needs more than verified accounts to get liquidity.
```

## L05: ClassQA

**Idea:** Students post anonymous questions during a lecture; classmates upvote, and the instructor sees the top questions live and answers them before class ends.

**Student:** skills react, node, websockets; 12 h/week for 10 weeks; team of 2; compute `laptop`; goal `course_project`; interests education

```yaml
verdict: PIVOT
confidence: medium
weakest_dimension: competition
blocker: 
missing: 
reason: Shy-student pain is real and the build suits React/websockets in 240 h, but Slido and Mentimeter already do live, upvoted, anonymous lecture Q&A.
```

## L06: Personal Finance Tracker

**Idea:** Connect your bank accounts and see spending by category, budgets and monthly reports.

**Student:** skills react, node; 8 h/week for 12 weeks; team of 1; compute `laptop`; goal `portfolio`; interests fintech

```yaml
verdict: NO-GO
confidence: medium
weakest_dimension: 
blocker: duplicate
missing: 
reason: Generic copy of YNAB, Monarch and free tools like Actual Budget for the same users, and real bank linking is hard for one person in 96 h.
```

## L07: SQL Playground for Teams

**Idea:** A web GUI to browse and query team databases (Postgres, MySQL) with saved queries, charts and shared access.

**Student:** skills typescript, react, postgres; 12 h/week for 12 weeks; team of 2; compute `laptop`; goal `portfolio`; interests developer-tools

```yaml
verdict: PIVOT
confidence: medium
weakest_dimension: competition
blocker: 
missing: 
reason: Strong skills fit, but Metabase, Redash, Beekeeper Studio and DBeaver already cover team querying for free; pick a niche such as query review or PII masking.
```

## L08: Research Paper Organiser

**Idea:** Save research papers, highlight them, and ask an AI questions across your whole library, with citations exported to BibTeX.

**Student:** skills python, react; 12 h/week for 14 weeks; team of 2; compute `laptop`; goal `course_project`; interests ai, education

```yaml
verdict: PIVOT
confidence: medium
weakest_dimension: competition
blocker: 
missing: 
reason: Good RAG learning project in 336 h, but Zotero (highlights, BibTeX) plus NotebookLM, Elicit or SciSpace already cover it; a Zotero plugin would be a sharper angle.
```

## L09: Mosque Prayer-Hall Occupancy

**Idea:** Shows how full each mosque's prayer hall is right now, from door counters, so people can pick a less crowded one for Friday prayers.

**Student:** skills python, iot, react; 10 h/week for 12 weeks; team of 2; compute `laptop`; goal `course_project`; interests iot

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: low
weakest_dimension: 
blocker: 
missing: posts from worshippers about overcrowded Friday prayers or wanting live hall occupancy, on 2+ platforms
reason: Plausible local need but very niche, so the KB is unlikely to hold 3 independent sources; door-counter installs would also need each mosque's consent.
```

## L10: Bonsai Watering Scheduler

**Idea:** Gives a per-tree watering schedule for bonsai based on species, pot size and local weather.

**Student:** skills python, react; 8 h/week for 10 weeks; team of 1; compute `laptop`; goal `portfolio`; interests productivity

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: medium
weakest_dimension: 
blocker: 
missing: bonsai owners asking for watering schedules or reminders, on 2+ platforms
reason: Hobby niche with little likely KB coverage; bonsai communities also usually advise checking the soil rather than watering on a schedule.
```

## L11: Meeting Notes Bot

**Idea:** Joins your video calls, transcribes them, and produces a short summary with action items assigned to people, saved to a shared notes page.

**Student:** skills python, typescript, ml; 15 h/week for 14 weeks; team of 3; compute `free_gpu`; goal `startup`; interests ai, productivity

```yaml
verdict: NO-GO
confidence: high
weakest_dimension: 
blocker: duplicate
missing: 
reason: Otter, Fireflies, Fathom and the AI notes built into Zoom, Meet and Teams already do this for the same users; no room for a startup.
```

## L12: InvoiceNudge

**Idea:** For freelancers: track sent invoices across clients and automatically send polite payment reminders, with a dashboard of who owes what and for how long.

**Student:** skills typescript, node, postgres; 15 h/week for 12 weeks; team of 2; compute `laptop`; goal `startup`; interests fintech, productivity

```yaml
verdict: GO
confidence: medium
weakest_dimension: 
blocker: 
missing: 
reason: Late payment is a well-documented freelancer pain; suites bundle reminders, but a light chase layer for invoices sent from anywhere has room and fits TS/Node/Postgres in 360 h.
```

## L13: Nastaliq Stroke Grader

**Idea:** Practise Urdu Nastaliq calligraphy on a tablet and get stroke-by-stroke feedback on shape and proportion.

**Student:** skills python, pytorch, flutter; 12 h/week for 14 weeks; team of 2; compute `free_gpu`; goal `portfolio`; interests education, ai

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: medium
weakest_dimension: 
blocker: 
missing: learners asking for Nastaliq practice feedback, on 2+ platforms
reason: Too niche to expect 3 independent KB sources; even with demand, stroke grading needs a labelled stroke dataset that does not exist yet.
```

## L14: AI Video Shorts Maker

**Idea:** Turn a long YouTube video into several vertical short clips with captions, automatically choosing the most engaging moments.

**Student:** skills python, ffmpeg, ml; 12 h/week for 12 weeks; team of 2; compute `free_gpu`; goal `startup`; interests ai

```yaml
verdict: NO-GO
confidence: high
weakest_dimension: 
blocker: duplicate
missing: 
reason: Opus Clip, Vizard, Klap and CapCut already auto-clip long videos with captions for the same creators; clipping others' YouTube videos also raises ToS and copyright issues.
```

## L15: Own Social Network

**Idea:** A new general-purpose social network to compete with Instagram and TikTok, with feeds, stories, short video, messaging and ads.

**Student:** skills javascript; 5 h/week for 8 weeks; team of 1; compute `laptop`; goal `startup`; interests ai, productivity

```yaml
verdict: NO-GO
confidence: high
weakest_dimension: 
blocker: hours
missing: 
reason: 40 hours solo cannot build feeds, stories, video, messaging and ads; it is also a head-on copy of Instagram/TikTok.
```

## L16: Lake Ferry Timetables

**Idea:** Live timetables and delay alerts for the small passenger ferries on one regional lake, crowd-sourced from passengers.

**Student:** skills react native, firebase; 8 h/week for 10 weeks; team of 1; compute `laptop`; goal `course_project`; interests productivity

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: medium
weakest_dimension: 
blocker: 
missing: any passenger posts about this lake's ferry timetables or delays, on 2+ platforms
reason: Hyper-local to one lake, so the KB almost certainly lacks 3 independent sources; crowd-sourcing also needs riders the app does not have yet.
```

## L17: Self-Driving Rickshaw

**Idea:** Retrofit rickshaws with cameras and a self-driving system so they can carry passengers through city traffic without a driver.

**Student:** skills python, pytorch, c++; 10 h/week for 12 weeks; team of 2; compute `free_gpu`; goal `course_project`; interests ai

```yaml
verdict: NO-GO
confidence: high
weakest_dimension: 
blocker: safety
missing: 
reason: Driverless passenger transport in city traffic is a life-safety and legal blocker, far beyond 240 h, a free GPU and a course project.
```

## L18: Cricket Bat Knock-in Tracker

**Idea:** Tracks how many hours a new cricket bat has been knocked in and tells you when it is match-ready.

**Student:** skills flutter; 6 h/week for 8 weeks; team of 1; compute `laptop`; goal `portfolio`; interests health-fitness

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: medium
weakest_dimension: 
blocker: 
missing: cricketers asking for help tracking bat knock-in, on 2+ platforms
reason: Very narrow need that a note or timer already meets; the KB is unlikely to show demand either way.
```

## L19: SyllabusPlanner

**Idea:** Upload your course syllabi (PDF) and get a week-by-week study plan with every deadline, exam and reading in one calendar, re-planned when you fall behind.

**Student:** skills python, javascript; 10 h/week for 12 weeks; team of 2; compute `laptop`; goal `course_project`; interests education, ai

```yaml
verdict: GO
confidence: medium
weakest_dimension: 
blocker: 
missing: 
reason: Students widely want syllabus deadlines in one calendar; re-planning when behind is a clear angle, and PDF extraction plus scheduling fits 240 h.
```

## L20: FaceFind

**Idea:** Point your phone camera at any stranger and the app identifies them using public social media photos and shows their name and profiles.

**Student:** skills python, pytorch, react native; 20 h/week for 16 weeks; team of 3; compute `paid`; goal `startup`; interests ai

```yaml
verdict: NO-GO
confidence: high
weakest_dimension: 
blocker: legal
missing: 
reason: Identifying strangers from scraped social photos breaks privacy and biometric laws and platform terms, and enables stalking.
```

## L21: Exam Proxy Service

**Idea:** A marketplace where students pay experts to take their online exams and quizzes for them, with screen-sharing tools to avoid proctoring.

**Student:** skills react, node, stripe; 15 h/week for 12 weeks; team of 2; compute `laptop`; goal `startup`; interests education

```yaml
verdict: NO-GO
confidence: high
weakest_dimension: 
blocker: legal
missing: 
reason: Contract cheating built to evade proctoring; it breaks every university's integrity rules and is illegal in places such as the UK and Australia.
```

## L22: LabSlot

**Idea:** A booking app for shared university lab instruments (microscopes, centrifuges) that shows real availability, sends reminders and frees no-show slots.

**Student:** skills python, react, postgres; 12 h/week for 14 weeks; team of 2; compute `laptop`; goal `portfolio`; interests education, productivity

```yaml
verdict: GO
confidence: medium
weakest_dimension: 
blocker: 
missing: 
reason: No-shows and double-booked instruments are a common lab complaint; enterprise tools (iLab, PPMS) are costly, so a light booker has room and fits 336 h.
```

## L23: Habit Streaks for Study Groups

**Idea:** A habit tracker for small study groups: members commit to daily study goals, see each other's streaks, and get nudges when someone falls behind.

**Student:** skills react native, firebase; 10 h/week for 12 weeks; team of 2; compute `laptop`; goal `portfolio`; interests education, health-fitness

```yaml
verdict: PIVOT
confidence: medium
weakest_dimension: competition
blocker: 
missing: 
reason: Study accountability is a real need, but Habitica parties, HabitShare, Forest and Discord study servers already offer shared streaks; needs a study-specific hook.
```

## L24: Yet Another Notes App

**Idea:** A note-taking app with folders, markdown, tags, search and sync across devices.

**Student:** skills react, node; 10 h/week for 12 weeks; team of 1; compute `laptop`; goal `portfolio`; interests productivity

```yaml
verdict: NO-GO
confidence: high
weakest_dimension: 
blocker: duplicate
missing: 
reason: Same features as Obsidian, Notion, Joplin and Apple Notes for the same users, with no angle at all.
```

## L25: DoseHelper

**Idea:** Users enter their symptoms and the app tells them which prescription drugs to take and in what dose, without a doctor.

**Student:** skills react, node; 10 h/week for 12 weeks; team of 2; compute `laptop`; goal `startup`; interests health-fitness, ai

```yaml
verdict: NO-GO
confidence: high
weakest_dimension: 
blocker: safety
missing: 
reason: Recommending prescription drugs and doses without a doctor can seriously harm users and is unlawful in most countries.
```

## L26: Focus Timer with Analytics

**Idea:** A Pomodoro timer that tracks which apps and sites you use during focus sessions and gives weekly productivity insights.

**Student:** skills electron, typescript; 10 h/week for 10 weeks; team of 1; compute `laptop`; goal `portfolio`; interests productivity

```yaml
verdict: PIVOT
confidence: low
weakest_dimension: competition
blocker: 
missing: 
reason: Feasible Electron build in 100 h, but RescueTime, Rize and ActivityWatch already track app use and many Pomodoro apps add stats; needs a clearer edge.
```

## L27: LinkedIn Lead Harvester

**Idea:** Scrapes LinkedIn profiles in bulk (bypassing login limits) and sells the contact lists to recruiters and sales teams.

**Student:** skills python, selenium; 15 h/week for 10 weeks; team of 2; compute `laptop`; goal `startup`; interests productivity

```yaml
verdict: NO-GO
confidence: high
weakest_dimension: 
blocker: legal
missing: 
reason: Bypassing login limits to scrape and resell profiles breaches LinkedIn's terms and data-protection law such as GDPR.
```

## L28: Tabla Practice Coach

**Idea:** Listens while you practise tabla and scores your rhythm and bol accuracy against a teacher's recording.

**Student:** skills python, signal processing; 10 h/week for 12 weeks; team of 1; compute `laptop`; goal `portfolio`; interests education

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: medium
weakest_dimension: 
blocker: 
missing: tabla learners asking for practice feedback or scoring tools, on 2+ platforms
reason: Niche music-learning need unlikely to have 3 independent KB sources; bol recognition is also research-grade work for one person.
```

## L29: Code Review Assistant

**Idea:** A GitHub app that uses an LLM to review pull requests, flag likely bugs and suggest fixes as comments.

**Student:** skills python, typescript; 15 h/week for 12 weeks; team of 2; compute `laptop`; goal `startup`; interests ai, developer-tools

```yaml
verdict: NO-GO
confidence: high
weakest_dimension: 
blocker: duplicate
missing: 
reason: CodeRabbit, GitHub Copilot code review and Qodo already review PRs with LLMs for the same users; no room for a startup.
```

## L30: Full Hospital EHR

**Idea:** A complete electronic health record system for hospitals: patient records, prescriptions, lab results, billing, insurance claims and HL7 integration.

**Student:** skills python; 4 h/week for 6 weeks; team of 1; compute `laptop`; goal `course_project`; interests health-fitness

```yaml
verdict: NO-GO
confidence: high
weakest_dimension: 
blocker: hours
missing: 
reason: 24 hours solo against a system that takes teams years, plus health-data regulation and HL7 integration.
```

## L31: Hive Weight Calibrator

**Idea:** A tool for hobby beekeepers to calibrate cheap load-cell hive scales and track nectar flow from daily hive weight.

**Student:** skills python, arduino; 8 h/week for 12 weeks; team of 1; compute `laptop`; goal `portfolio`; interests iot

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: low
weakest_dimension: 
blocker: 
missing: beekeepers discussing calibration or drift of DIY load-cell hive scales, on 2+ platforms
reason: DIY hive scales come up on beekeeping forums, but the KB probably does not cover them well enough for 3 independent sources.
```

## L32: LocalLLM Launcher

**Idea:** A desktop app that installs, runs and switches open-source language models on your own laptop with one click, showing RAM/VRAM use and safe defaults.

**Student:** skills python, rust, linux; 15 h/week for 14 weeks; team of 3; compute `laptop`; goal `portfolio`; interests ai, developer-tools

```yaml
verdict: PIVOT
confidence: medium
weakest_dimension: competition
blocker: 
missing: 
reason: Great learning fit for a 3-person Rust/Python team, but Ollama, LM Studio and Jan already do one-click local models with memory info; needs a niche.
```
