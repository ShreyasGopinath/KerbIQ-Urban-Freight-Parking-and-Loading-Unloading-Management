"""Numeric guardrail: every number the copilot writes must come from a tool result.

A number in the text matches a tool-result field when they agree within the
text's own displayed precision (half a unit in the last shown digit) plus a
small relative slack (``copilot.verifier_rel_tol``). Percent and percentage-
point figures may match fractions (17.3% ~ 0.173); "k", "lakh" and "crore"
are scaled; signs are ignored because prose says "falls by 49.8" for -49.8.

Exempt: numbers the user wrote in the question, list markers ("1."),
footnote markers and confidence labels ("95% CI"). Each verified number is
footnoted to its source field.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

_NUM_RE = re.compile(
    r"(?<![\w.])(?P<cur>₹|INR\s?|Rs\.?\s?)?"
    r"(?P<sign>[-−+])?"
    r"(?P<num>\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?P<suf>\s?(?:%|pp\b|percentage points?\b|k\b|lakh\b|crore\b))?",
    re.IGNORECASE,
)
_LIST_MARKER = re.compile(r"^\s*\d+[.)]\s", re.MULTILINE)
_FOOTNOTE = re.compile(r"\[\^\d+\]")
_CLOCK = re.compile(r"\b\d{1,2}:\d{2}\b")
# Statistical labels, not results: "95% CI", "95% confidence interval".
_CI_LABEL = re.compile(r"\b(?:90|95|99)\s?%\s?(?=CI\b|confidence)", re.IGNORECASE)
_SCALE = {"k": 1e3, "lakh": 1e5, "crore": 1e7}


@dataclass
class Mention:
    """One number found in the text."""

    start: int
    end: int
    raw: str
    value: float
    decimals: int
    percent: bool


@dataclass
class Verdict:
    """Result of checking a text against tool results."""

    ok: bool
    unverified: list[str] = field(default_factory=list)
    sources: list[tuple[Mention, str]] = field(default_factory=list)


def extract_numbers(text: str) -> list[Mention]:
    """Every numeric mention in the text except list markers, footnotes and clock times."""
    skip: list[tuple[int, int]] = []
    for rx in (_LIST_MARKER, _FOOTNOTE, _CLOCK, _CI_LABEL):
        skip += [m.span() for m in rx.finditer(text)]
    out: list[Mention] = []
    for m in _NUM_RE.finditer(text):
        if any(a <= m.start("num") < b for a, b in skip):
            continue
        digits = m.group("num").replace(",", "")
        val = float(digits)
        suf = (m.group("suf") or "").strip().lower()
        for k, f in _SCALE.items():
            if suf == k:
                val *= f
        dec = len(digits.split(".")[1]) if "." in digits else 0
        if suf in _SCALE:
            dec -= int(math.log10(_SCALE[suf]))
        out.append(
            Mention(
                m.start(), m.end(), m.group(0), val, dec, suf.startswith(("%", "pp", "percentage"))
            )
        )
    return out


def flatten(obj: Any, prefix: str = "") -> list[tuple[str, float]]:
    """All numeric leaves of nested tool results as (dotted path, value)."""
    out: list[tuple[str, float]] = []
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        if math.isfinite(float(obj)):
            out.append((prefix, float(obj)))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            out += flatten(v, f"{prefix}.{k}" if prefix else str(k))
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            out += flatten(v, f"{prefix}[{i}]")
    return out


def _matches(m: Mention, target: float, rel_tol: float) -> bool:
    half_unit = 0.5 * 10.0 ** (-m.decimals)
    cands = [m.value] + ([m.value / 100.0] if m.percent else [])
    for c in cands:
        unit = half_unit / 100.0 if (c != m.value) else half_unit
        if abs(abs(target) - c) <= unit + rel_tol * abs(target) + 1e-12:
            return True
    return False


def verify_text(
    text: str, tool_results: dict[str, Any], question: str = "", rel_tol: float = 0.001
) -> Verdict:
    """Check every number in ``text`` against the flattened ``tool_results``."""
    leaves = flatten(tool_results)
    asked = {mm.value for mm in extract_numbers(question)}
    v = Verdict(ok=True)
    for m in extract_numbers(text):
        if m.value in asked:
            continue
        hits = [(abs(abs(t) - m.value), p) for p, t in leaves if _matches(m, t, rel_tol)]
        hits += [
            (abs(abs(t) - m.value / 100.0) * 100.0, p)
            for p, t in leaves
            if m.percent and _matches(m, t, rel_tol)
        ]
        src = min(hits)[1] if hits else None
        if src is None:
            v.ok = False
            v.unverified.append(m.raw.strip())
        else:
            v.sources.append((m, src))
    return v


def footnote(text: str, verdict: Verdict) -> tuple[str, list[dict[str, str]]]:
    """Insert [^n] after each verified number; returns the text and the footnote list."""
    notes: list[dict[str, str]] = []
    index: dict[str, int] = {}
    out, last = [], 0
    for m, src in sorted(verdict.sources, key=lambda s: s[0].start):
        if src not in index:
            index[src] = len(notes) + 1
            notes.append({"id": str(index[src]), "source": src})
        out.append(text[last : m.end])
        out.append(f"[^{index[src]}]")
        last = m.end
    out.append(text[last:])
    return "".join(out), notes
