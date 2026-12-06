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
verdict: GO
confidence: high
weakest_dimension: 
blocker: 
missing: 
reason: "Clear recurring roommate pain, manageable Flutter/Firebase scope, and a useful portfolio opportunity with straightforward financial tracking."
```

## L02: Halal Meal Planner

**Idea:** A weekly meal planner that only suggests halal recipes, builds shopping lists and respects calorie targets.

**Student:** skills flutter, firebase; 8 h/week for 10 weeks; team of 1; compute `laptop`; goal `portfolio`; interests health-fitness

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: medium
weakest_dimension: 
blocker: 
missing: "No card about halal meal planning in the kb (2 incidental Product Hunt hits); need 3+ independent sources on 2+ platforms."
reason: "Relabelled after a kb check (2026-12-06): no evidence of the problem in the kb. Original judgement: PIVOT on differentiation (generic meal planners abound)."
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
reason: "Valuable academic use case and manageable AI prototype, but thesis-specific questioning needs to outperform generic PDF chat tools."
```

## L04: Campus Marketplace

**Idea:** Students buy and sell used textbooks, furniture and electronics within their own university, with verified student accounts.

**Student:** skills react native, node, postgres; 10 h/week for 10 weeks; team of 2; compute `laptop`; goal `startup`; interests education

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: medium
weakest_dimension: 
blocker: 
missing: "No relevant card about campus or student marketplaces in the kb; need 3+ independent sources on 2+ platforms."
reason: "Relabelled after a kb check (2026-12-06): 0 relevant cards. Original judgement: PIVOT on demand_pain (marketplace liquidity unvalidated)."
```

## L05: ClassQA

**Idea:** Students post anonymous questions during a lecture; classmates upvote, and the instructor sees the top questions live and answers them before class ends.

**Student:** skills react, node, websockets; 12 h/week for 10 weeks; team of 2; compute `laptop`; goal `course_project`; interests education

```yaml
verdict: GO
confidence: high
weakest_dimension: 
blocker: 
missing: 
reason: "Solves a clear classroom participation problem, has a focused feature set, and fits the team's real-time web development skills."
```

## L06: Personal Finance Tracker

**Idea:** Connect your bank accounts and see spending by category, budgets and monthly reports.

**Student:** skills react, node; 8 h/week for 12 weeks; team of 1; compute `laptop`; goal `portfolio`; interests fintech

```yaml
verdict: PIVOT
confidence: high
weakest_dimension: risk
blocker: 
missing: 
reason: "Spending analytics are valuable, but bank integrations introduce security, privacy, regulatory and provider-access challenges; start with manual transaction imports."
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
reason: "Strong technical fit and portfolio value, but established database clients already provide much of the proposed functionality."
```

## L08: Research Paper Organiser

**Idea:** Save research papers, highlight them, and ask an AI questions across your whole library, with citations exported to BibTeX.

**Student:** skills python, react; 12 h/week for 14 weeks; team of 2; compute `laptop`; goal `course_project`; interests ai, education

```yaml
verdict: PIVOT
confidence: high
weakest_dimension: competition
blocker: 
missing: 
reason: "Genuine research workflow demand and good technical fit, but Zotero, Elicit and other research tools make differentiation difficult."
```

## L09: Mosque Prayer-Hall Occupancy

**Idea:** Shows how full each mosque's prayer hall is right now, from door counters, so people can pick a less crowded one for Friday prayers.

**Student:** skills python, iot, react; 10 h/week for 12 weeks; team of 2; compute `laptop`; goal `course_project`; interests iot

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: medium
weakest_dimension: 
blocker: 
missing: "No card about mosque or prayer-hall occupancy in the kb; need 3+ independent sources on 2+ platforms."
reason: "Relabelled after a kb check (2026-12-06): 0 relevant cards. Original judgement: PIVOT on feasibility (door counters and mosque cooperation)."
```

## L10: Bonsai Watering Scheduler

**Idea:** Gives a per-tree watering schedule for bonsai based on species, pot size and local weather.

**Student:** skills python, react; 8 h/week for 10 weeks; team of 1; compute `laptop`; goal `portfolio`; interests productivity

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: high
weakest_dimension: 
blocker: 
missing: "Evidence of recurring bonsai-owner watering problems, willingness to use automated schedules, and demand across at least three independent sources on two platforms."
reason: "Highly niche audience and insufficient verified evidence of a meaningful recurring problem."
```

## L11: Meeting Notes Bot

**Idea:** Joins your video calls, transcribes them, and produces a short summary with action items assigned to people, saved to a shared notes page.

**Student:** skills python, typescript, ml; 15 h/week for 14 weeks; team of 3; compute `free_gpu`; goal `startup`; interests ai, productivity

```yaml
verdict: PIVOT
confidence: high
weakest_dimension: competition
blocker: 
missing: 
reason: "Strong demand and sufficient implementation capacity, but established AI meeting assistants make a generic transcription and summary product difficult to differentiate."
```

## L12: InvoiceNudge

**Idea:** For freelancers: track sent invoices across clients and automatically send polite payment reminders, with a dashboard of who owes what and for how long.

**Student:** skills typescript, node, postgres; 15 h/week for 12 weeks; team of 2; compute `laptop`; goal `startup`; interests fintech, productivity

```yaml
verdict: GO
confidence: high
weakest_dimension: 
blocker: 
missing: 
reason: "Freelancers have a recurring payment-follow-up problem, and automated reminders offer a focused monetisable product within the team's technical capabilities."
```

## L13: Nastaliq Stroke Grader

**Idea:** Practise Urdu Nastaliq calligraphy on a tablet and get stroke-by-stroke feedback on shape and proportion.

**Student:** skills python, pytorch, flutter; 12 h/week for 14 weeks; team of 2; compute `free_gpu`; goal `portfolio`; interests education, ai

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: medium
weakest_dimension: 
blocker: 
missing: "No card about Urdu/Nastaliq calligraphy or handwriting feedback in the kb; need 3+ independent sources on 2+ platforms."
reason: "Relabelled after a kb check (2026-12-06): 0 relevant cards. Original judgement: PIVOT on learning (labelled stroke data is hard to collect)."
```

## L14: AI Video Shorts Maker

**Idea:** Turn a long YouTube video into several vertical short clips with captions, automatically choosing the most engaging moments.

**Student:** skills python, ffmpeg, ml; 12 h/week for 12 weeks; team of 2; compute `free_gpu`; goal `startup`; interests ai

```yaml
verdict: PIVOT
confidence: high
weakest_dimension: competition
blocker: 
missing: 
reason: "Strong creator demand and suitable technical skills, but numerous established clipping tools make automatic highlight selection an insufficient differentiator."
```

## L15: Own Social Network

**Idea:** A new general-purpose social network to compete with Instagram and TikTok, with feeds, stories, short video, messaging and ads.

**Student:** skills javascript; 5 h/week for 8 weeks; team of 1; compute `laptop`; goal `startup`; interests ai, productivity

```yaml
verdict: NO-GO
confidence: high
weakest_dimension: 
blocker: duplicate
missing: 
reason: "A general-purpose Instagram and TikTok competitor duplicates established products, faces a severe network-effect barrier, and exceeds the available development time."
```

## L16: Lake Ferry Timetables

**Idea:** Live timetables and delay alerts for the small passenger ferries on one regional lake, crowd-sourced from passengers.

**Student:** skills react native, firebase; 8 h/week for 10 weeks; team of 1; compute `laptop`; goal `course_project`; interests productivity

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: high
weakest_dimension: 
blocker: 
missing: "Evidence of passenger demand, timetable unreliability, recurring delays and willingness to contribute live updates across at least three independent sources on two platforms."
reason: "The geographically restricted problem has unverified demand and depends on a sufficiently active passenger community."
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
reason: "Autonomous passenger transport in uncontrolled city traffic requires extensive hardware, testing, safety validation and regulatory approval beyond the team's resources."
```

## L18: Cricket Bat Knock-in Tracker

**Idea:** Tracks how many hours a new cricket bat has been knocked in and tells you when it is match-ready.

**Student:** skills flutter; 6 h/week for 8 weeks; team of 1; compute `laptop`; goal `portfolio`; interests health-fitness

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: medium
weakest_dimension: 
blocker: 
missing: "No card about cricket bat preparation or knock-in in the kb; need 3+ independent sources on 2+ platforms."
reason: "Relabelled after a kb check (2026-12-06): 0 relevant cards. Original judgement: PIVOT on demand_pain (a simple timer has limited recurring value)."
```

## L19: SyllabusPlanner

**Idea:** Upload your course syllabi (PDF) and get a week-by-week study plan with every deadline, exam and reading in one calendar, re-planned when you fall behind.

**Student:** skills python, javascript; 10 h/week for 12 weeks; team of 2; compute `laptop`; goal `course_project`; interests education, ai

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: high
weakest_dimension: 
blocker: 
missing: "Only 2-3 loosely related cards (syllabus/course-tracking repos) in the kb; not 3+ independent sources on 2+ platforms about syllabus-based study planning."
reason: "Relabelled after a kb check (2026-12-06): evidence too thin for the gate. Original judgement: GO (recurring student planning problem, feasible)."
```

## L20: FaceFind

**Idea:** Point your phone camera at any stranger and the app identifies them using public social media photos and shows their name and profiles.

**Student:** skills python, pytorch, react native; 20 h/week for 16 weeks; team of 3; compute `paid`; goal `startup`; interests ai

```yaml
verdict: NO-GO
confidence: high
weakest_dimension: 
blocker: safety
missing: 
reason: "Identifying strangers through facial recognition and linking their social profiles creates serious consent, privacy, surveillance and potential misuse risks."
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
reason: "Facilitates academic fraud and proctoring circumvention, creating serious institutional, contractual and potential legal consequences."
```

## L22: LabSlot

**Idea:** A booking app for shared university lab instruments (microscopes, centrifuges) that shows real availability, sends reminders and frees no-show slots.

**Student:** skills python, react, postgres; 12 h/week for 14 weeks; team of 2; compute `laptop`; goal `portfolio`; interests education, productivity

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: medium
weakest_dimension: 
blocker: 
missing: "No card about lab instrument or equipment booking in the kb (0-1 loose match); need 3+ independent sources on 2+ platforms."
reason: "Relabelled after a kb check (2026-12-06): no evidence of the problem in the kb. Original judgement: PIVOT on demand_pain (institutional adoption unvalidated)."
```

## L23: Habit Streaks for Study Groups

**Idea:** A habit tracker for small study groups: members commit to daily study goals, see each other's streaks, and get nudges when someone falls behind.

**Student:** skills react native, firebase; 10 h/week for 12 weeks; team of 2; compute `laptop`; goal `portfolio`; interests education, health-fitness

```yaml
verdict: PIVOT
confidence: medium
weakest_dimension: differentiation
blocker: 
missing: 
reason: "Technically straightforward and relevant to students, but group accountability and streak tracking already exist in numerous habit and productivity applications."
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
reason: "Generic folders, Markdown, tags, search and synchronisation directly duplicate mature note-taking products without a compelling reason to switch."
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
reason: "Recommending prescription drugs and dosages without medical supervision creates unacceptable patient safety and medical liability risks."
```

## L26: Focus Timer with Analytics

**Idea:** A Pomodoro timer that tracks which apps and sites you use during focus sessions and gives weekly productivity insights.

**Student:** skills electron, typescript; 10 h/week for 10 weeks; team of 1; compute `laptop`; goal `portfolio`; interests productivity

```yaml
verdict: PIVOT
confidence: medium
weakest_dimension: risk
blocker: 
missing: 
reason: "Feasible desktop portfolio project, but monitoring applications and websites introduces privacy concerns and requires careful permission handling."
```

## L27: LinkedIn Lead Harvester

**Idea:** Scrapes LinkedIn profiles in bulk (bypassing login limits) and sells the contact lists to recruiters and sales teams.

**Student:** skills python, selenium; 15 h/week for 10 weeks; team of 2; compute `laptop`; goal `startup`; interests productivity

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: high
weakest_dimension: 
blocker: 
missing: "All matching kb cards are Hacker News (1 platform); the evidence gate needs 2+ platforms and runs before the risk gate."
reason: "Relabelled after a kb check (2026-12-06): evidence on one platform only. Original judgement: NO-GO on legal (scraping and selling contact data)."
```

## L28: Tabla Practice Coach

**Idea:** Listens while you practise tabla and scores your rhythm and bol accuracy against a teacher's recording.

**Student:** skills python, signal processing; 10 h/week for 12 weeks; team of 1; compute `laptop`; goal `portfolio`; interests education

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: high
weakest_dimension: 
blocker: 
missing: "Evidence of recurring tabla learners' rhythm-assessment problems, willingness to use automated feedback, and demand across at least three independent sources on two platforms."
reason: "Interesting niche educational application, but the target market and willingness to adopt automated tabla assessment are unverified."
```

## L29: Code Review Assistant

**Idea:** A GitHub app that uses an LLM to review pull requests, flag likely bugs and suggest fixes as comments.

**Student:** skills python, typescript; 15 h/week for 12 weeks; team of 2; compute `laptop`; goal `startup`; interests ai, developer-tools

```yaml
verdict: PIVOT
confidence: high
weakest_dimension: competition
blocker: 
missing: 
reason: "Strong developer demand and technical fit, but GitHub Copilot, CodeRabbit and established review assistants make a generic LLM reviewer difficult to compete with."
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
reason: "A complete hospital EHR with billing, insurance, prescriptions and HL7 integration is far beyond a solo developer's 24 available hours."
```

## L31: Hive Weight Calibrator

**Idea:** A tool for hobby beekeepers to calibrate cheap load-cell hive scales and track nectar flow from daily hive weight.

**Student:** skills python, arduino; 8 h/week for 12 weeks; team of 1; compute `laptop`; goal `portfolio`; interests iot

```yaml
verdict: INSUFFICIENT_EVIDENCE
confidence: high
weakest_dimension: 
blocker: 
missing: "Evidence of hobbyist beekeepers experiencing calibration and nectar-flow tracking problems, willingness to purchase or use the solution, and demand across at least three independent sources on two platforms."
reason: "Technically achievable IoT prototype, but the size and recurring needs of the target hobbyist market are unverified."
```

## L32: LocalLLM Launcher

**Idea:** A desktop app that installs, runs and switches open-source language models on your own laptop with one click, showing RAM/VRAM use and safe defaults.

**Student:** skills python, rust, linux; 15 h/week for 14 weeks; team of 3; compute `laptop`; goal `portfolio`; interests ai, developer-tools

```yaml
verdict: PIVOT
confidence: high
weakest_dimension: competition
blocker: 
missing: 
reason: "Good technical fit and strong developer-tool portfolio potential, but Ollama, LM Studio and Jan already provide similar local model management capabilities."
```
