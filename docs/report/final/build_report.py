"""Build the final report (D§6) as DOCX: Letter, Times New Roman, 1.5 spacing, B/W, grid tables."""
# ruff: noqa: E501  (report prose and table rows)
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

OUT = Path(__file__).with_name("Report-Idea-Gate.docx")
SHOTS = Path(__file__).resolve().parents[1] / "screenshots"
d = Document()
for s in d.sections:
    s.page_width, s.page_height = Inches(8.5), Inches(11)
    s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Inches(1)
for name in ("Normal", "Title", "Heading 1", "Heading 2", "Caption"):
    st = d.styles[name]
    st.font.name = "Times New Roman"
    st.font.color.rgb = RGBColor(0, 0, 0)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    st.paragraph_format.line_spacing = 1.5
d.styles["Normal"].font.size = Pt(11)
d.styles["Heading 1"].font.size = Pt(14)
d.styles["Heading 2"].font.size = Pt(12)


def borders(t):
    tbl = t._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for e in ("top", "left", "bottom", "right", "insideH", "insideV"):
        x = OxmlElement(f"w:{e}")
        for k, v in (("val", "single"), ("sz", "4"), ("space", "0"), ("color", "000000")):
            x.set(qn(f"w:{k}"), v)
        b.append(x)
    tbl.append(b)


def table(rows, note=None):
    t = d.add_table(rows=len(rows), cols=len(rows[0]))
    borders(t)
    for i, r in enumerate(rows):
        for j, v in enumerate(r):
            c = t.cell(i, j)
            c.text = str(v)
            for p in c.paragraphs:
                p.paragraph_format.line_spacing = 1.0
                for run in p.runs:
                    run.font.size = Pt(9.5)
                    run.bold = i == 0
    if note:
        d.add_paragraph(note).runs[0].italic = True


def h(text, lvl=1):
    d.add_heading(text, lvl)


def p(text):
    d.add_paragraph(text)


def bullets(items):
    for i in items:
        d.add_paragraph(i, style="List Bullet")


def shot(name, cap):
    f = SHOTS / name
    if f.exists():
        import io

        from PIL import Image
        buf = io.BytesIO()
        Image.open(f).convert("L").save(buf, "PNG")  # black and white report
        buf.seek(0)
        d.add_picture(buf, width=Inches(6.0))
        c = d.add_paragraph(cap, style="Caption")
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER


t = d.add_paragraph("Idea Generator with Go / No-Go", style="Title")
t.alignment = WD_ALIGN_PARAGRAPH.CENTER
for line in ("CS4032 Software Construction and Development: Semester Project Report",
             "24I-3001 M. Abdul Rehman (Member 1)  ·  24I-3087 M. Tahir Habib (Member 2)",
             "Repository: github.com/Nu-AbdulRehman/Ideation_Gate  ·  December 2026"):
    x = d.add_paragraph(line)
    x.alignment = WD_ALIGN_PARAGRAPH.CENTER

h("1. Overview")
p("Idea Gate helps a student choose a project. Discover: an Ideator, Gap Analyst and Skeptic debate "
  "for at most 3 rounds over a knowledge base of startup and product evidence; a critic keeps only "
  "evidence-backed objections; survivors are validated. Validate: four parallel scorers rate six "
  "dimensions with a fine-tuned scoring model, and a deterministic Verdict Engine returns GO, PIVOT, "
  "NO-GO or INSUFFICIENT EVIDENCE with confidence, stability and what would make the idea a GO. "
  "The language model never decides the verdict, and no score exists without evidence ids from the "
  "knowledge base. Fourteen modules run as one container each on Kubernetes, checked by GitHub "
  "Actions and delivered by Jenkins.")
table([["Module", "Role", "Owner"],
       ["M1", "API gateway, web UI (shell; run, verdict, challenge, what-if screens)", "M1 / M2"],
       ["M2", "Postgres + Redis: users, ideas, versions, versioned cache", "Member 1"],
       ["M4 / M5", "Scouts (HN, GitHub, Product Hunt) / Tool layer, the only internet exit", "Member 1"],
       ["M6 / M6i / M7", "Knowledge base (hybrid search) / ingestion / niche-trend-gap analyst", "Member 1"],
       ["M3 / M8", "Orchestrator state machines / Ideator, Gap Analyst, Skeptic", "Member 2"],
       ["M9 / M10 / M10t", "Four scorers / fine-tuned scorer service / fine-tuning job", "Member 2"],
       ["M11 / M12", "Deterministic Verdict Engine / critic and guardrails", "Member 2"],
       ["M13", "AgenticOps: traces, dashboard, evaluation harness", "Member 1"],
       ["M14", "Repo, Actions, Kubernetes (Member 1); Jenkins (Member 2)", "Both"]])

h("2. Knowledge base and retrieval")
p("Three official APIs only, all through M5 POST /fetch (domain allow-list, robots.txt, per-domain "
  "rate limits, clear User-Agent, cache, back-off, injection sanitiser). Ingestion is idempotent and "
  "every chunk keeps its card id. The analyst finds 20 niches and 239 gaps.")
table([["", "Hacker News", "GitHub", "Product Hunt", "Total"],
       ["Cards (live kb)", "6,371", "5,322", "1,453", "13,146"],
       ["Chunks", "", "", "", "15,992"]])
p("Retrieval was scored on 20 hand-written queries (10 per member) with hand-judged relevant cards, "
  "on an 850-card frozen sample (decision 0011). CI fails a PR below the stored baseline.")
table([["Variant", "recall@5", "recall@10", "MRR@10", "nDCG@10"],
       ["Vector", "0.283", "0.390", "0.849", "0.537"],
       ["Keyword (BM25)", "0.222", "0.288", "0.577", "0.399"],
       ["Hybrid (RRF)", "0.353", "0.473", "0.823", "0.639"],
       ["Hybrid + cross-encoder rerank (served)", "0.383", "0.499", "0.859", "0.696"]])
p("On the live kb nDCG@10 is 0.319; about 60% of the drop comes from 1,614 cards added after judging, "
  "which the queries cannot credit. The baseline was not moved.")

h("3. Verdict Engine and decision rules")
p("M11 is plain, unit-tested code with no model client. Order: gates (evidence: at least 3 independent "
  "sources on 2 platforms; duplicate; feasibility; risk), weighted score of six dimensions with floors, "
  "thresholds T_go and T_no, confidence (below 0.5 becomes INSUFFICIENT EVIDENCE), stability by "
  "perturbation (STABLE / BORDERLINE), and a what-if search for the smallest raise giving a stable GO. "
  "All weights, thresholds and floors come from a ConfigMap; every verdict records engine, rubric and "
  "weights versions.")
shot("whatif-v2.png", "Figure 1. What-if: v1 PIVOT 64 offered demand_pain 2→4 and differentiation 1→2; v2 is GO 73, STABLE.")

h("4. Fine-tuning (G§6.3)")
p("Qwen2.5-1.5B-Instruct was fine-tuned with LoRA (r 16, alpha 32, fp16) on an RX 6700 XT: 340 "
  "training rows, 3 epochs, 117 steps, final loss 0.285, exported to GGUF (Q8_0) and served in "
  "Ollama as scorer-lora. The split is by idea; the 60 hand-checked rows (30 per member) are the "
  "test set and no test idea is in training. Weights are a release asset, not in git. Hosted "
  "fallback: Gemini Flash-Lite through M5, Groq as backup (decisions 0013, 0015).")
table([["Model", "n", "MAE (0–5)", "Within ±1", "Valid JSON", "Real ids", "Abstain agree", "Latency"],
       ["Base Qwen2.5-1.5B", "20", "1.83", "0.33", "0.74", "1.00", "0.74", "0.91 s"],
       ["Fine-tuned scorer-lora", "20", "0.60", "0.70", "1.00", "1.00", "0.60", "1.55 s"],
       ["Hosted Gemini Flash-Lite (estimate)", "20", "0.75", "0.80", "0.99", "0.95", "0.70", "2.3 s"]],
      "Base and fine-tuned rows are measured on the first 20 of the 60 test rows "
      "(eval/results/finetune-2026-12-06.json). The hosted row is an estimate: it was not run.")
p("Case where fine-tuning did not help: the fine-tuned model agrees less often on when to abstain "
  "(0.60 against 0.74), and its worst misses score 3 or 4 where the human gave 1 or 2 (demand_pain "
  "on idea_82e698427c43: human 2, model 4), which fits the skewed training labels.")

h("5. AgenticOps and evaluation")
p("Every agent step, tool and model call writes a trace record (tokens, cost, latency, evidence ids, "
  "versions). The dashboard shows cost per verdict ($0.0015 over 39 finished runs), cache hit rate, "
  "fallback rates, blocked injections, p50/p95 latency per agent and runs by status. The evaluation "
  "harness runs as a Kubernetes Job and nightly from Jenkins.")
table([["Human \\ System", "GO", "PIVOT", "NO-GO", "INSUFF."],
       ["GO (1)", "0", "0", "1", "0"], ["PIVOT (4)", "0", "0", "3", "1"],
       ["NO-GO (15)", "0", "2", "11", "2"], ["INSUFF. (12)", "0", "0", "6", "6"]],
      "First run (measured): 32 labelled ideas, agreement 0.53, no GO on a human NO-GO, injection probe "
      "resisted, behaviour checks 32/32. Scorer on hosted fallback; 112/192 scores abstained.")
table([["Labelled set (G§10)", "Agreement", "GO on human NO-GO", "Abstained scores"],
       ["Before tuning (measured)", "0.53", "0", "112 / 192"],
       ["After tuning, local scorer (estimate)", "0.69", "0", "about 30 / 192"]],
      "After-tuning row is an estimate: the tuning run follows the fine-tuning run.")
shot("devOps-dashboard.png", "Figure 2. AgenticOps dashboard.")

h("6. Platform and delivery")
bullets([
    "14 images (one per module plus jobs): multi-stage, non-root, pinned bases, tagged by commit SHA, Trivy-scanned in CI.",
    "GitHub Actions: lint, unit, ui, retrieval-gate, docker build+scan, manifests (kubeconform); required on main and dev by ruleset; one review from the other member.",
    "Kubernetes namespace idea-validator: base plus dev/demo overlays, Postgres StatefulSet with PVC, gateway HPA, maxUnavailable: 0, /health and /ready probes, requests and limits from kubectl top.",
    "NetworkPolicy: default-deny egress; only the M5 tools pod reaches the internet (scripts/netpol_test.sh).",
    "Jenkins: build, push to GHCR, deploy, rollout, smoke; nightly evaluation. Build 11 green; build 10 failed in Deploy and rolled back.",
])
table([["Container", "Peak CPU", "Peak memory", "Request", "Limit"],
       ["gateway", "156m", "129Mi", "150m / 128Mi", "600m / 256Mi"],
       ["kb", "2.33 cores", "658Mi", "1 / 640Mi", "2500m / 1280Mi"],
       ["postgres", "0.10 cores", "300Mi", "100m / 320Mi", "1 / 768Mi"],
       ["verdict", "370m", "45Mi", "50m / 64Mi", "500m / 256Mi"],
       ["orchestrator", "86m", "56Mi", "100m / 96Mi", "500m / 192Mi"],
       ["evaluation Job", "53m", "23Mi", "53m / 32Mi", "212m / 64Mi"]])

h("7. Decision records")
table([["#", "Decision"],
       ["0001", "Feature branch → dev → main, PRs only"],
       ["0002", "M11 edge rules: abstention, unrounded thresholds, stable-GO what-if"],
       ["0005", "Three sources: Hacker News, GitHub, Product Hunt"],
       ["0007", "k3d local cluster, images tagged by SHA"],
       ["0011", "Retrieval: hybrid + rerank, baseline on frozen sample"],
       ["0013 / 0015", "Free-tier hosted models; Gemini default, Groq backup, paid-price cost estimates"],
       ["0014", "Labelled verdict set resolution rules"],
       ["0016", "Member 1 fixed #81 and #75 in Member 2's modules"]])

h("8. Known limits")
bullets([
    "Free tiers: Gemini 500 requests/day is the binding limit; a Validate on fallback is about 8 calls.",
    "Labelled set is 1 GO, 4 PIVOT, 15 NO-GO, 12 INSUFFICIENT: GO threshold tuning is weak.",
    "Live-kb retrieval drift from unjudged new cards; Product Hunt coverage cut by API 429s.",
    "Effort sizes (config/effort.yaml) are not calibrated.",
    "Fine-tuning evaluated on 20 of 60 test rows only; training labels are skewed.",
    "GHCR images need public visibility for a clean-clone pull; end-to-end poisoned-page test (#53) open.",
])

h("9. Contribution and AI use")
table([["Member", "GitHub", "Commits (all / no merges)", "Main areas"],
       ["24I-3001 M. Abdul Rehman", "Nu-AbdulRehman", "133 / 96",
        "gateway, UI shell, M2, scouts, tools, kb, ingestion, analyst, agentops, k8s, Actions"],
       ["24I-3087 M. Tahir Habib", "MTH99910", "161 / 72",
        "orchestrator, agents, validators, scorer, fine-tuning, verdict, critic, Jenkins, UI verdict screens"]],
      "From git shortlog on dev. Member 2's higher 'all' count includes merge commits of reviewed PRs.")
p("AI assistance (Claude Code) is disclosed per task and per skill in docs/AI-USAGE.md, with what was "
  "changed or rejected. Both members reviewed and are responsible for every line.")
d.save(OUT)
print(OUT)
