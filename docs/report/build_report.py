"""Build docs/report/report.pdf from the Markdown report sources with Typst (pip install typst).

  python docs/report/build_report.py [extra.md ...]

Layout copied from the reference report: US Letter, serif 11 pt, justified, centred title page
with the group table, thin-bordered tables with a bold header row, monospaced code, page
numbers centred in the footer. Sources: draft.md, resources.md, then any extra files given,
then the screenshots listed in screenshots/README.md as figures.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import typst

HERE = Path(__file__).resolve().parent
SPECIAL = {"\\": "\\\\", "#": "\\#", "$": "\\$", "@": "\\@", "<": "\\<", "~": "\\~", "*": "\\*",
           "_": "\\_", "[": "\\[", "]": "\\]", "`": "\\`"}


def esc(text: str) -> str:
    return "".join(SPECIAL.get(c, c) for c in text)


def inline(text: str) -> str:
    out, i = [], 0
    pat = re.compile(r"`([^`]+)`|\*\*([^*]+)\*\*|\*([^*\s][^*]*)\*|\[([^\]]+)\]\(([^)]+)\)|~~([^~]+)~~")  # noqa: E501 (one regex)
    for m in pat.finditer(text):
        out.append(esc(text[i:m.start()]))
        if m.group(1) is not None:
            out.append("#raw(" + typst_str(m.group(1)) + ")")
        elif m.group(2) is not None:
            out.append("*" + esc(m.group(2)) + "*")
        elif m.group(3) is not None:
            out.append("_" + esc(m.group(3)) + "_")
        elif m.group(4) is not None:
            out.append(esc(m.group(4)))
        else:
            out.append(esc(m.group(6)))
        i = m.end()
    out.append(esc(text[i:]))
    return "".join(out)


def typst_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def table(rows: list[list[str]]) -> str:
    n = max(len(r) for r in rows)
    cells = []
    for ri, r in enumerate(rows):
        for c in r + [""] * (n - len(r)):
            body = inline(c.strip())
            cells.append(f"[*{body}*]" if ri == 0 and body else f"[{body}]")
    return (f"#table(columns: {n}, inset: 4pt, stroke: 0.5pt + black, align: left + top,\n"
            + ",\n".join(cells) + ")\n")


def convert(md: str, first_heading_is_title: bool = False) -> str:
    lines, out, i = md.splitlines(), [], 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            out.append("#raw(block: true, " + typst_str("\n".join(lines[i + 1:j])) + ")\n")
            i = j + 1
        elif ln.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|?$", lines[i + 1]):  # noqa: E501
            rows, j = [], i
            while j < len(lines) and lines[j].startswith("|"):
                if j != i + 1:
                    rows.append([c for c in lines[j].strip().strip("|").split("|")])
                j += 1
            out.append(table(rows))
            i = j
        elif m := re.match(r"^(#{1,4}) (.*)", ln):
            level = len(m.group(1))
            if level == 1:
                out.append("#heading(level: 1, outlined: false)[" + inline(m.group(2)) + "]\n")
            else:
                out.append("=" * (level - 1) + " " + inline(m.group(2)) + "\n")
            i += 1
        elif m := re.match(r"^(\s*)([-*]|\d+\.) (.*)", ln):
            ind = "  " * (len(m.group(1)) // 2)
            mark = "-" if m.group(2) in "-*" else "+"
            out.append(f"{ind}{mark} {inline(m.group(3))}\n")
            i += 1
        elif ln.strip() == "":
            out.append("\n")
            i += 1
        else:
            out.append(inline(ln.strip()) + "\n")
            i += 1
    return "".join(out)


def figures() -> str:
    readme = (HERE / "screenshots" / "README.md").read_text(encoding="utf-8")
    out = ["= Screenshots\n"]
    for m in re.finditer(r"^\| `([^`]+\.png)` \| (.*?) \|?$", readme, re.M):
        name, cap = m.group(1), m.group(2).rstrip("| ")
        if (HERE / "screenshots" / name).exists():
            out.append(f'#figure(image("screenshots/{name}", width: 90%), caption: [{inline(cap)}])\n')  # noqa: E501
    return "".join(out)


TEMPLATE = r'''
#set page(paper: "us-letter", margin: 1in, numbering: "1", number-align: center)
#set text(font: ("Times New Roman", "Liberation Serif"), size: 11pt, lang: "en")
#set par(justify: true, leading: 0.65em)
#show raw: set text(font: ("Courier New", "Liberation Mono"), size: 9pt)
#show raw.where(block: true): block.with(inset: 6pt, width: 100%, stroke: 0.5pt + luma(180))
#show heading.where(level: 1): set text(size: 15pt)
#show heading.where(level: 2): set text(size: 13pt)
#show heading.where(level: 3): set text(size: 11pt)
#show heading: set block(above: 1.3em, below: 0.7em)
#set table(inset: 4pt)
#show table: set text(size: 9.5pt)
#show figure: set block(breakable: false)
#set figure.caption(position: bottom)

#page(numbering: none)[
  #v(2.6in)
  #align(center)[
    #text(size: 20pt, weight: "bold")[Idea Gate] \
    #v(0.6em)
    #text(size: 11pt)[Software Construction and Development (CS4032): course project report]
  ]
  #v(1.3in)
  #table(columns: 2, stroke: 0.5pt + black, inset: 4pt,
    [*Name*], [*Roll No.*],
    [M. Tahir Habib], [24I-3087],
    [M. Abdul Rehman], [24I-3001])
  #v(0.6in)
  #align(center)[Section B]
]
#counter(page).update(1)
'''


def main() -> None:
    sources = [HERE / "draft.md", HERE / "resources.md", *(Path(a) for a in sys.argv[1:])]
    body = [TEMPLATE]
    for src in sources:
        body.append(convert(src.read_text(encoding="utf-8")) + "\n#pagebreak(weak: true)\n")
    body.append(figures())
    (HERE / "report.typ").write_text("".join(body), encoding="utf-8")
    pdf = typst.compile(str(HERE / "report.typ"), root=str(HERE))
    (HERE / "report.pdf").write_bytes(pdf)
    print("wrote", HERE / "report.pdf", len(pdf) // 1024, "KB")


if __name__ == "__main__":
    main()
