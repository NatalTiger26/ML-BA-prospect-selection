"""Check that every number in the v2 slides, speaker notes and PRESENTER_NOTES.md comes from results.json.

A number on a slide passes if two things hold:
  1. It was produced by one of the builder's number formatters (recorded in
     outputs_v2/slide_number_registry.json). This catches hand-typed numbers.
     Plain integers interpolated directly from results.json are exempt from this step.
  2. It equals, after rounding to the decimals shown, some numeric value in
     outputs_v2/results.json (or 100 times that value, for percentages and percentage points).
A short list of structural constants (fold count, 95% intervals, years, citation id) is allowed.
The script also checks the prose for semicolons and em dashes.
Exit code 1 if anything fails.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from pptx import Presentation

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "outputs_v2" / "results.json"
REGISTRY = ROOT / "outputs_v2" / "slide_number_registry.json"
DECK = ROOT / "slides" / "prospect_selection_v2.pptx"
NOTES_MD = ROOT / "PRESENTER_NOTES.md"
PROSE = [NOTES_MD, ROOT / "README.md", ROOT / "CHANGES.md", ROOT / "WORKFLOW.md", ROOT / "outputs_v2" / "variants_tried.md"]

# Structural constants: design facts that are not results. Each is explained.
STRUCTURAL = {
    0: "zero reference", 1: "counts/ranks", 2: "2 SE, two arms", 3: "three arms/speakers", 4: "train on 4 folds",
    5: "5 folds", 6: "six cards", 7: "seven policies", 8: "eight features, slide count", 9: "slide no.",
    10: "slide no.", 11: "slide no.", 12: "12 months, slide count", 95: "95% intervals",
    2008: "year of the experiment", 2026: "citation year", 2606.08853: "arXiv id", 0.10: "SMD threshold",
    70: "70/30 split", 30: "70/30 split", 50: "50% cap in curve range",
}

NUM = re.compile(r"(?<![\w.])([-+]?)\$?(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(%?)")


def numeric_leaves(obj, out: list[float]) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        out.append(float(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            numeric_leaves(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            numeric_leaves(v, out)


def candidates(results: dict) -> list[float]:
    vals: list[float] = []
    numeric_leaves(results, vals)
    d = results["data"]
    vals.append(results["design"]["q"] * d["source_rows"])  # 10,000 of 64,000
    vals.append(results["design"]["repeats"])
    vals.append(len(results["crossfit"]["curves"]["q_grid"]))
    vals.append(len(results["crossfit"]["curves"]["rfm_at_or_below_random_visit"]))
    vals.append(results["split_sensitivity"]["n_other_seeds"] + 1)
    out = set()
    for v in vals:
        for x in (v, 100 * v):
            out.add(x)
            out.add(-x)
    return sorted(out)


def matches(value: float, decimals: int, cands: list[float]) -> bool:
    tol = 0.5 * 10 ** (-decimals) + 1e-9
    import bisect

    i = bisect.bisect_left(cands, value - tol)
    return i < len(cands) and cands[i] <= value + tol


def deck_texts(path: Path) -> list[tuple[str, str]]:
    prs = Presentation(path)
    items = []
    for i, slide in enumerate(prs.slides, 1):
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text_frame.text.strip():
                items.append((f"slide {i}", shape.text_frame.text))
        if slide.has_notes_slide:
            items.append((f"slide {i} notes", slide.notes_slide.notes_text_frame.text))
    return items


def main() -> int:
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    cands = candidates(results)
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    produced = set()
    for entry in registry:
        for m in NUM.finditer(entry["text"]):
            produced.add(m.group(2).replace(",", "") + (m.group(3) or ""))
    items = deck_texts(DECK) + [("PRESENTER_NOTES.md", NOTES_MD.read_text(encoding="utf-8"))]
    checked = 0
    failures = []
    structural_hits = {}
    for where, txt in items:
        # ignore file names and arXiv-like ids inside paths
        clean = re.sub(r"[\w./-]+\.(json|csv|md|py|png|pptx)", " ", txt)
        for m in NUM.finditer(clean):
            sign, whole, frac, percent = m.groups()
            raw = whole.replace(",", "") + (frac or "")
            formatted = bool(frac) or bool(percent) or "$" in m.group(0)
            value = float(raw) * (-1 if sign == "-" else 1)
            decimals = len(frac) - 1 if frac else 0
            checked += 1
            in_json = matches(value, decimals, cands) or matches(abs(value), decimals, cands)
            if in_json and (raw in produced or not formatted):
                continue
            if abs(value) in STRUCTURAL:
                structural_hits.setdefault(abs(value), set()).add(where)
                continue
            ctx = clean[max(0, m.start() - 40) : m.end() + 20].replace("\n", " ")
            failures.append(f"{where}: {m.group(0)!r} in ...{ctx}...")
    print(f"Checked {checked} numbers in slides, notes and PRESENTER_NOTES.md.")
    if structural_hits:
        print("Structural constants (not results):")
        for v, where in sorted(structural_hits.items()):
            print(f"  {v:g} ({STRUCTURAL[v]}) in {len(where)} places")
    style = []
    for path in PROSE:
        if not path.is_file():
            style.append(f"missing prose file {path.name}")
            continue
        body = path.read_text(encoding="utf-8")
        body_no_code = re.sub(r"```.*?```", "", body, flags=re.S)
        for ch, name in ((";", "semicolon"), ("—", "em dash")):
            if ch in body_no_code:
                style.append(f"{path.name}: contains {name}")
    for where, txt in items[:-1]:
        for ch, name in ((";", "semicolon"), ("—", "em dash")):
            if ch in txt:
                style.append(f"{where}: contains {name}")
    if failures:
        print(f"\n{len(failures)} numbers not found in results.json:")
        print("\n".join(f"  {f}" for f in failures))
    if style:
        print("\nStyle problems:")
        print("\n".join(f"  {s}" for s in style))
    if failures or style:
        return 1
    print("All numbers trace to results.json. No semicolons or em dashes in prose.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
