"""Assemble docs/report/*.md into docs/report/build/report.md (and a PDF if pandoc exists).

- <!-- AUTO:FIGURES --> -> every image in docs/figures (sorted), with its file name as caption.
- <!-- AUTO:TABLES -->  -> every CSV in docs/tables as a markdown table (wide/long ones truncated,
  with a note pointing to the file). Parquet files are listed, not inlined.
- <!-- AUTO:REFERENCES --> -> list items from docs/LITERATURE.md if it exists; otherwise a clear
  placeholder. References are never generated.
Relative links (../X.md, ../figures/...) are rewritten for the build/ directory.
"""

from __future__ import annotations

import csv
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SRC = DOCS / "report"
OUT = SRC / "build"
MAX_ROWS, MAX_COLS = 25, 10


def _csv_table(path: Path) -> str:
    with path.open(newline="") as fh:
        rows = list(csv.reader(fh))
    if not rows:
        return f"_{path.name}: empty_\n"
    head, body = rows[0], rows[1:]
    cols = min(len(head), MAX_COLS)

    def fmt(cell: str) -> str:
        try:
            v = float(cell)
            return f"{v:.4g}" if not cell.isdigit() else cell
        except ValueError:
            return cell.replace("|", "/")

    lines = ["| " + " | ".join(head[:cols]) + " |", "|" + "---|" * cols]
    lines += ["| " + " | ".join(fmt(c) for c in r[:cols]) + " |" for r in body[:MAX_ROWS]]
    note = []
    if len(body) > MAX_ROWS:
        note.append(f"first {MAX_ROWS} of {len(body)} rows")
    if len(head) > MAX_COLS:
        note.append(f"first {MAX_COLS} of {len(head)} columns")
    caption = f"**Table: `docs/tables/{path.name}`**" + (
        f" ({'; '.join(note)}; see the file)" if note else ""
    )
    return caption + "\n\n" + "\n".join(lines) + "\n"


def figures() -> str:
    imgs = sorted(
        p for p in (DOCS / "figures").glob("*") if p.suffix.lower() in {".png", ".jpg", ".svg"}
    )
    return (
        "\n".join(f"![{p.stem.replace('_', ' ')}](../../figures/{p.name})\n" for p in imgs)
        or "_No figures yet._"
    )


def tables() -> str:
    parts = [_csv_table(p) for p in sorted((DOCS / "tables").glob("*.csv"))]
    other = [p.name for p in sorted((DOCS / "tables").glob("*")) if p.suffix != ".csv"]
    if other:
        parts.append("Other data files (not inlined): " + ", ".join(f"`{n}`" for n in other))
    return "\n".join(parts) or "_No tables yet._"


def references() -> str:
    lit = DOCS / "LITERATURE.md"
    if not lit.exists():
        return (
            "_No verified literature list yet. Add checked references to `docs/LITERATURE.md` "
            "(one list item per reference) and rebuild. References are never generated._"
        )
    items = [ln for ln in lit.read_text().splitlines() if re.match(r"^\s*([-*]|\d+\.)\s+", ln)]
    return "\n".join(items) or "_docs/LITERATURE.md has no list items._"


def main() -> int:
    OUT.mkdir(exist_ok=True)
    chapters = sorted(p for p in SRC.glob("[0-9][0-9]_*.md"))
    text = "\n\n\\newpage\n\n".join(p.read_text() for p in chapters)
    text = (
        text.replace("<!-- AUTO:FIGURES -->", figures())
        .replace("<!-- AUTO:TABLES -->", tables())
        .replace("<!-- AUTO:REFERENCES -->", references())
    )
    # Chapters live in docs/report/, the build in docs/report/build/: one more level up.
    text = re.sub(r"\]\(\.\./(?!\.\./)", "](../../", text)
    front = (
        '---\ntitle: "KerbIQ: a digital twin for urban freight kerb management"\n'
        'subtitle: "Draft report"\n---\n\n'
    )
    md = OUT / "report.md"
    md.write_text(front + text)
    print(f"{len(chapters)} chapters -> {md.relative_to(ROOT)}")
    pandoc = shutil.which("pandoc")
    if not pandoc:
        print(
            "pandoc not found: markdown only. Install pandoc (and a LaTeX engine such as tectonic "
            "or BasicTeX) to build the PDF: https://pandoc.org/installing.html"
        )
        return 0
    engine = next((e for e in ("tectonic", "xelatex", "pdflatex") if shutil.which(e)), None)
    cmd = [
        pandoc,
        md.name,
        "-o",
        "report.pdf",
        "--toc",
        "--number-sections",
        "-V",
        "geometry:margin=2.2cm",
        "--resource-path",
        str(OUT),
    ]
    if engine:
        cmd.insert(1, f"--pdf-engine={engine}")
    r = subprocess.run(cmd, cwd=OUT, capture_output=True, text=True)
    if r.returncode != 0:
        print("pandoc failed:\n" + r.stderr[-2000:])
        return 1
    print(f"PDF -> {(OUT / 'report.pdf').relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
