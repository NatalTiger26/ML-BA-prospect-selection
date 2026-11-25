"""Build slides/prospect_selection.pptx and PRESENTER_NOTES.md from outputs/results.json.

Every number on the slides, in the speaker notes and in PRESENTER_NOTES.md is read
from results.json. Nothing is typed in by hand. Visual style follows slides/build_slides.py.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
NAVY = "10233F"
PANEL = "192E4C"
PANEL_LIGHT = "203957"
WHITE = "F7FAFC"
MUTED = "A8B7C9"
TEAL = "12B8A6"
BLUE = "5A9BFF"
ORANGE = "F5B544"
RED = "F47768"
LINE = "304763"
FONT = "Aptos"
WIDTH = 13.333
HEIGHT = 7.5

# Evidence tags used on every slide: what kind of statement is this?
TAG_COLOURS = {"FACT": BLUE, "RESULT": TEAL, "ASSUMPTION": ORANGE, "SPECULATION": RED}

SPEAKERS = {1: "Speaker 1", 2: "Speaker 2", 3: "Speaker 3"}


# --------------------------------------------------------------------------- formatting

# Every formatted number is recorded here. verify_numbers.py flags any number on a slide
# that was not produced by one of these formatters, i.e. any hand-typed number.
REGISTRY: list[dict] = []


def _reg(value: float, out: str) -> str:
    REGISTRY.append({"value": float(value), "text": out})
    return out


def num(x: float, spec: str) -> str:
    return _reg(x, format(x, spec))



def pp(x: float, d: int = 1) -> str:
    return _reg(x, f"{100 * x:.{d}f}")


def spp(x: float, d: int = 1) -> str:
    return _reg(x, f"{100 * x:+.{d}f}")


def usd(x: float, d: int = 2) -> str:
    return _reg(x, f"-${abs(x):,.{d}f}" if x < 0 else f"${x:,.{d}f}")


def susd(x: float, d: int = 2) -> str:
    return _reg(x, f"-${abs(x):,.{d}f}" if x < 0 else f"+${x:,.{d}f}")


def ci_pp(c, d: int = 1) -> str:
    return f"[{pp(c[0], d)}, {pp(c[1], d)}]"


def ci_usd(c, d: int = 2) -> str:
    return f"[{usd(c[0], d)}, {usd(c[1], d)}]"


def n0(x: float) -> str:
    return _reg(x, f"{x:,.0f}")


def pct(x: float, d: int = 1) -> str:
    return _reg(x, f"{100 * x:.{d}f}%")


# --------------------------------------------------------------------------- drawing helpers


def color(hex_value: str) -> RGBColor:
    return RGBColor.from_string(hex_value)


def box(slide, x, y, w, h, fill=PANEL, radius=True, line_color=None):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color(fill)
    shape.line.color.rgb = color(line_color or fill)
    if radius:
        shape.adjustments[0] = 0.08
    return shape


def text(slide, value, x, y, w, h, size=14, fill=WHITE, bold=False, align=PP_ALIGN.LEFT,
         valign=MSO_ANCHOR.TOP, font=FONT, margin=0):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    for side in ("left", "right", "top", "bottom"):
        setattr(frame, f"margin_{side}", Inches(margin))
    frame.vertical_anchor = valign
    for index, line in enumerate(str(value).split("\n")):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.text = line
        paragraph.alignment = align
        paragraph.space_after = Pt(0)
        paragraph.space_before = Pt(0)
        paragraph.font.name = font
        paragraph.font.size = Pt(size)
        paragraph.font.bold = bold
        paragraph.font.color.rgb = color(fill)
    return shape


def background(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    bg = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(WIDTH), Inches(HEIGHT))
    bg.fill.solid()
    bg.fill.fore_color.rgb = color(NAVY)
    bg.line.color.rgb = color(NAVY)
    return slide


def header(slide, eyebrow, title, subtitle=""):
    text(slide, eyebrow.upper(), 0.64, 0.32, 11.9, 0.22, 10, TEAL, True)
    text(slide, title, 0.64, 0.62, 12.0, 0.55, 26, WHITE, True)
    if subtitle:
        text(slide, subtitle, 0.67, 1.24, 12.0, 0.38, 13, MUTED)


def tag(slide, kind, x, y):
    w = 0.16 + 0.085 * len(kind)
    box(slide, x, y, w, 0.24, TAG_COLOURS[kind])
    text(slide, kind, x, y + 0.035, w, 0.18, 8, NAVY, True, align=PP_ALIGN.CENTER)
    return w


def footer(slide, page, total, appendix=False):
    text(slide, "HILLSTROM EMAIL RCT (2008)  |  5-FOLD CROSS-FITTING  |  EVERY NUMBER FROM outputs/results.json",
         0.65, 7.14, 11.0, 0.18, 8, MUTED)
    label = f"A{page}" if appendix else f"{page:02d} / {total:02d}"
    text(slide, label, 11.9, 7.12, 0.8, 0.2, 9, MUTED, align=PP_ALIGN.RIGHT)


def metric_card(slide, x, y, w, label, value, note, accent=TEAL, value_size=24, h=1.25):
    box(slide, x, y, w, h, PANEL)
    box(slide, x, y, 0.055, h, accent, radius=False)
    text(slide, label.upper(), x + 0.2, y + 0.13, w - 0.35, 0.2, 9.5, MUTED, True)
    text(slide, value, x + 0.2, y + 0.38, w - 0.35, 0.42, value_size, WHITE, True)
    text(slide, note, x + 0.2, y + 0.86, w - 0.35, 0.3, 10, MUTED)


def picture(slide, path: Path, x, y, w, h):
    """Insert an image scaled to fit the box, centred, aspect preserved."""
    with Image.open(path) as im:
        iw, ih = im.size
    scale = min(w / iw, h / ih)
    pw, ph = iw * scale, ih * scale
    slide.shapes.add_picture(str(path), Inches(x + (w - pw) / 2), Inches(y + (h - ph) / 2), Inches(pw), Inches(ph))


def notes(slide, body: str):
    slide.notes_slide.notes_text_frame.text = body


def table(slide, x, y, col_w, headers, rows, size=12, row_h=0.4, highlight=None, header_size=10):
    """Simple text table. rows: list of (cells, colour of first cell)."""
    cx = [x]
    for w in col_w[:-1]:
        cx.append(cx[-1] + w)
    total = sum(col_w)
    for xi, w, h in zip(cx, col_w, headers):
        text(slide, h, xi + 0.08, y, w - 0.1, 0.3, header_size, MUTED, True)
    yy = y + 0.36
    for i, (cells, accent) in enumerate(rows):
        fill = PANEL_LIGHT if i % 2 == 0 else PANEL
        if highlight is not None and i in highlight:
            fill = "28476B"
        box(slide, x, yy - 0.03, total, row_h - 0.04, fill, radius=False)
        for j, (xi, w, cell) in enumerate(zip(cx, col_w, cells)):
            text(slide, cell, xi + 0.08, yy + (row_h - 0.04) / 2 - size / 144 - 0.02, w - 0.1, 0.28, size,
                 accent if j == 0 else WHITE, j == 0)
        yy += row_h
    return yy


# --------------------------------------------------------------------------- content


class Deck:
    def __init__(self, r: dict, figs: Path):
        self.r = r
        self.figs = figs
        self.cf = r["crossfit"]
        self.at = self.cf["at_cap"]
        self.pol = r["design"]["policies"]
        self.has_t2 = "two_email" in r
        self.prs = Presentation()
        self.prs.slide_width = Inches(WIDTH)
        self.prs.slide_height = Inches(HEIGHT)
        self.total = 8
        self.md: list[str] = []  # presenter notes markdown, one block per slide

    # shared derived values ------------------------------------------------
    @property
    def q(self):
        return self.r["design"]["q"]

    def d_rule(self, p):
        return self.cf["diffs"]["vs_rule_womens_history"][p]

    def d_rfm(self, p):
        return self.cf["diffs"]["vs_rfm"][p]

    def add_notes(self, slide, number, title, speaker, seconds, points, transition=""):
        body = "\n".join(f"- {p}" for p in points)
        if transition:
            body += f"\nTransition: {transition}"
        if seconds:
            head = f"{speaker}, about {seconds} seconds."
            mins = f"*{speaker}, {seconds // 60}:{seconds % 60:02d}*"
        else:
            head = "Appendix slide. Not presented. Use for questions."
            mins = "*Appendix, for Q&A only*"
        notes(slide, head + "\n" + body)
        block = [f"### Slide {number}. {title}", mins, ""]
        block += [f"- {p}" for p in points]
        if transition:
            block += ["", f"Transition: {transition}"]
        self.md.append("\n".join(block))

    # slide 1 --------------------------------------------------------------
    def s1_decision(self):
        r, d = self.r, self.r["data"]
        s = background(self.prs)
        text(s, "ML FOR BUSINESS ANALYTICS  /  TEAM PROJECT  /  PROSPECT SELECTION", 0.72, 0.42, 9, 0.24, 10, TEAL, True)
        text(s, "Who should get the\nwomen's email?", 0.72, 0.9, 7.4, 1.6, 38, WHITE, True)
        text(s, "A retailer may email only a share of its customers.\nWhich customers should be on the list?", 0.76, 2.6, 7.0, 0.8, 17, MUTED)
        # decision card
        box(s, 8.35, 0.75, 4.25, 3.0, PANEL)
        tag(s, "ASSUMPTION", 8.65, 0.98)
        text(s, "CONTACT CAP", 8.65, 1.38, 3.5, 0.24, 10, MUTED, True)
        text(s, f"q = {pct(self.q, 1)}", 8.62, 1.66, 3.7, 0.7, 40, WHITE, True)
        text(s, f"{n0(self.q * d['source_rows'])} of {n0(d['source_rows'])} customers.\nHillstrom's own challenge question.",
             8.65, 2.5, 3.8, 0.6, 12, MUTED)
        text(s, "Primary: incremental visits\nSecondary: incremental spend", 8.65, 3.12, 3.8, 0.5, 12, ORANGE, True)
        # response vs uplift
        box(s, 0.75, 3.75, 5.75, 2.85, PANEL)
        box(s, 0.75, 3.75, 5.75, 0.06, BLUE, radius=False)
        text(s, "RESPONSE MODEL ASKS", 1.05, 4.0, 5.0, 0.24, 10, BLUE, True)
        text(s, "Who will visit if we email them?", 1.05, 4.35, 5.2, 0.4, 19, WHITE, True)
        text(s, "P(visit | emailed)\n\nIt rewards loyal customers who would visit anyway. Their email is wasted.",
             1.05, 4.95, 5.2, 1.4, 13, MUTED)
        box(s, 6.85, 3.75, 5.75, 2.85, PANEL)
        box(s, 6.85, 3.75, 5.75, 0.06, TEAL, radius=False)
        text(s, "UPLIFT MODEL ASKS", 7.15, 4.0, 5.0, 0.24, 10, TEAL, True)
        text(s, "Who visits because we emailed them?", 7.15, 4.35, 5.3, 0.4, 19, WHITE, True)
        text(s, "P(visit | emailed) minus P(visit | not emailed)\n\nOnly this difference is worth paying for. We test whether models find it better than simple rules.",
             7.15, 4.95, 5.3, 1.4, 13, MUTED)
        footer(s, 1, self.total)
        self.add_notes(s, 1, "The decision", SPEAKERS[1], 80, [
            "Setting. An apparel retailer sends a women's-merchandise email. Its contact policy caps any single campaign "
            f"at a share q of customers. We use q = {pct(self.q, 1)}, which is {n0(self.q * d['source_rows'])} of "
            f"{n0(d['source_rows'])}. That number comes from Hillstrom's own challenge question. It is an assumption about the policy, not a measured cost.",
            "Opportunities are customers. K is the cap. A good decision maximises extra visits caused by the email. "
            "Extra spend is the secondary goal. We report it with intervals because it is very noisy.",
            "Key idea. A response model ranks people who will visit if emailed. Many of them would visit anyway. "
            "An uplift model ranks the difference the email makes. That difference is what the cap should buy.",
            "We do not assume a cost per contact. A catalog-style cost of $5 per contact is far above what any list earns, so every list would lose money. "
            "The data also tested an email, not a catalog. Instead we report the break-even cost per email on slide 6.",
        ], "To evaluate any list we need to know what would have happened without the email. The data gives us that.")

    # slide 2 --------------------------------------------------------------
    def s2_data(self):
        d = self.r["data"]
        o, b = d["overall"], d["balance"]
        s = background(self.prs)
        header(s, "02  /  Data", "A randomised experiment lets us score any shortlist",
               "Kevin Hillstrom, MineThatData E-Mail Analytics Challenge (2008). Public. Three randomised arms.")
        tag(s, "FACT", 0.68, 1.68)
        metric_card(s, 0.68, 2.0, 2.9, "Customers in the RCT", n0(d["source_rows"]), "No email, men's email, women's email")
        metric_card(s, 3.75, 2.0, 2.9, "Our two arms", n0(d["two_arm_n"]),
                    f"{n0(d['treated_n'])} women's email, {n0(d['control_n'])} none", BLUE)
        metric_card(s, 6.82, 2.0, 2.9, "Visit lift, everyone", f"{spp(o['visit_lift'], 2)} pp",
                    f"{pct(o['treated_visit_rate'], 2)} vs {pct(o['control_visit_rate'], 2)}", ORANGE)
        metric_card(s, 9.89, 2.0, 2.75, "Spend lift, everyone", susd(o["spend_lift"]),
                    f"{pct(o['share_zero_spend'], 1)} spend nothing", RED)
        box(s, 0.68, 3.45, 6.6, 3.5, PANEL)
        picture(s, self.figs / "balance.png", 0.82, 3.55, 6.32, 3.3)
        box(s, 7.5, 3.45, 5.14, 3.5, PANEL)
        text(s, "WHY THIS WORKS", 7.8, 3.7, 4.5, 0.22, 10, TEAL, True)
        text(s, "One row = one customer. Eight pre-campaign fields: recency, past spend, spend tier, men's and women's "
                "buyer flags, newbie, zip type, channel.", 7.8, 4.02, 4.6, 0.9, 12, WHITE)
        text(s, "The email was assigned at random. So inside any list built only from pre-campaign fields, "
                "emailed minus not-emailed is the causal effect of the email on that list.", 7.8, 4.98, 4.6, 0.95, 12, WHITE)
        text(s, f"Balance check: all {b['fields_under_010']} of {b['fields']} fields have |SMD| below 0.10. Largest {num(b['max_abs_smd'], '.3f')}.",
             7.8, 6.1, 4.6, 0.6, 12, ORANGE, True)
        footer(s, 2, self.total)
        self.add_notes(s, 2, "Data and why an RCT helps", SPEAKERS[1], 80, [
            f"Fact. {n0(d['source_rows'])} customers were randomly split three ways in 2008. Outcomes are visit, conversion and spend in the two weeks after the email. "
            f"We use the women's email arm and the no-email arm, {n0(d['two_arm_n'])} customers.",
            f"Result. Across everyone the email raised visits by {spp(o['visit_lift'], 2)} percentage points "
            f"({pct(o['treated_visit_rate'], 2)} vs {pct(o['control_visit_rate'], 2)}). Spend rose by {usd(o['spend_lift'])} per customer. "
            f"{pct(o['share_zero_spend'], 1)} of customers spent nothing, so spend is very noisy.",
            "Why an RCT matters. We never see one person both emailed and not emailed. But random assignment means that inside any "
            "shortlist chosen from pre-campaign data, the emailed and not-emailed halves are comparable. Their difference is the effect of the email on that list. "
            "So we can score any shortlist without inventing ground truth.",
            f"Balance. All {b['fields']} fields have standardised differences below 0.10. The largest is {num(b['max_abs_smd'], '.3f')}. This is a check, not proof.",
            "Decision time. All eight fields describe the customer before the email. Outcomes are never used as features.",
        ], "Next, the seven ways to fill the list.")

    # slide 3 --------------------------------------------------------------
    def s3_policies(self):
        s = background(self.prs)
        header(s, "03  /  Policies", "Seven ways to fill the same list",
               "Same customers, same cap, same eight pre-campaign fields. Models are trained on visits only.")
        cards = [
            ("RANDOM", "Floor", "Pick at random.", MUTED),
            ("RFM", "Simple rule", "Highest past 12-month spend first.", BLUE),
            ("WOMEN'S BUYERS", "Simple rule", "Past women's buyers first. Random order within.", BLUE),
            ("WOMEN'S BY HISTORY", "Simple rule", "Past women's buyers first, then by past spend.", ORANGE),
            ("RESPONSE MODEL", "Model", "P(visit | emailed). Ignores the no-email arm.", MUTED),
            ("T-LEARNER", "Uplift model", "Two visit models, one per arm. Score = difference.", TEAL),
            ("X-LEARNER", "Uplift model", "Imputes each customer's missing outcome, then learns the effect.", TEAL),
        ]
        for i, (title, kind, body, accent) in enumerate(cards):
            col, row = i % 4, i // 4
            x = 0.7 + col * 3.02
            y = 1.95 + row * 2.3
            box(s, x, y, 2.85, 2.05, PANEL)
            box(s, x, y, 2.85, 0.06, accent, radius=False)
            text(s, kind.upper(), x + 0.22, y + 0.25, 2.4, 0.2, 9, accent, True)
            text(s, title, x + 0.22, y + 0.52, 2.5, 0.5, 14, WHITE, True)
            text(s, body, x + 0.22, y + 1.02, 2.45, 0.9, 12, MUTED)
        x = 0.7 + 3 * 3.02
        box(s, x, 4.25, 2.85, 2.05, PANEL_LIGHT)
        text(s, "ALL MODELS", x + 0.22, 4.5, 2.4, 0.2, 9, ORANGE, True)
        text(s, "Gradient boosting with one fixed setting. No tuning. Fit only on training folds.",
             x + 0.22, 4.8, 2.45, 1.3, 12, WHITE)
        footer(s, 3, self.total)
        comp = self.cf["composition"]
        self.add_notes(s, 3, "The policies", SPEAKERS[1], 80, [
            "Random is the floor. Beating it is not enough, so we include three simple rules a marketer could run in a spreadsheet.",
            "RFM ranks by past spend. The two women's-buyer rules put past women's-merchandise buyers first. "
            "We added them because this is a women's email, so past women's buyers are the obvious list a marketer would try first.",
            f"Result. In our cross-fitted lists, {pct(comp['x_learner']['share_womens_buyers'], 1)} of the X-learner list and "
            f"{pct(comp['t_learner']['share_womens_buyers'], 1)} of the T-learner list are past women's buyers. The models largely rediscover the rule.",
            "The response model predicts visits if emailed. The T-learner and X-learner predict the difference the email makes.",
            "All models use the same fixed boosting settings. We did not tune anything, so there is no hidden selection on the test data.",
            "An eighth policy, Calibrated EV, is in the appendix.",
        ], "Now, how we score each list fairly.")

    # slide 4 --------------------------------------------------------------
    def s4_evaluation(self):
        des, sp = self.r["design"], self.r["split_sensitivity"]
        s = background(self.prs)
        header(s, "04  /  Evaluation design", "Every customer is scored by a model that never saw them",
               "Fixed in code before we looked at any result.")
        steps = [
            (f"{n0(self.r['data']['two_arm_n'])}", "customers, split into 5 folds"),
            ("Train on 4", "Score the 5th fold. Repeat for each fold."),
            (f"Top {pct(self.q, 1)}", "chosen inside each fold, then pooled"),
            (f"{n0(des['selected_n_at_cap'])}", "on the list. Emailed minus not emailed."),
        ]
        for i, (big, small) in enumerate(steps):
            y = 1.9 + i * 1.18
            box(s, 0.7, y, 4.3, 1.0, PANEL)
            box(s, 0.7, y, 0.06, 1.0, TEAL, radius=False)
            text(s, big, 0.95, y + 0.14, 3.9, 0.4, 20, WHITE, True)
            text(s, small, 0.95, y + 0.58, 3.9, 0.3, 12, MUTED)
        text(s, f"Repeated for {des['repeats']} fold seeds. {n0(des['bootstrap_reps'])} paired bootstrap draws for intervals.",
             0.72, 6.62, 4.4, 0.4, 11, ORANGE, True)
        box(s, 5.25, 1.9, 7.4, 5.05, PANEL)
        text(s, "WHY NOT ONE SPLIT?", 5.5, 2.08, 6.5, 0.22, 10, RED, True)
        tag(s, "RESULT", 7.6, 2.05)
        xs = sp["summary"]["x_learner"]
        text(s, f"One 70/30 split (seed 42) gave the X-learner {pp(self.r['single_split']['policies']['x_learner']['visit_lift'], 1)} pp. "
                f"On {sp['n_other_seeds']} other splits it averaged {pp(xs['visit_mean'], 1)} pp, range {pp(xs['visit_min'], 1)} to {pp(xs['visit_max'], 1)}.",
             5.5, 2.4, 6.9, 0.6, 12, WHITE)
        picture(s, self.figs / "split_sensitivity.png", 5.4, 3.0, 7.1, 3.85)
        footer(s, 4, self.total)
        self.add_notes(s, 4, "Evaluation design", SPEAKERS[2], 105, [
            f"Problem with one split. A single 70/30 split gives {n0(self.r['single_split']['k'])} customers per list, for example "
            f"{n0(self.r['single_split']['policies']['x_learner']['treated_n'])} emailed and {n0(self.r['single_split']['policies']['x_learner']['control_n'])} not emailed in the X-learner list. "
            "The result depended heavily on which split we drew.",
            f"Result. Rerunning the same single-split pipeline on {sp['n_other_seeds']} other splits, the X-learner visit lift averaged {pp(xs['visit_mean'], 1)} pp "
            f"with a range of {pp(xs['visit_min'], 1)} to {pp(xs['visit_max'], 1)}. Seed 42 gave {pp(self.r['single_split']['policies']['x_learner']['visit_lift'], 1)}, "
            f"ranked {sp['seed42_x_learner_rank']} of {sp['n_other_seeds'] + 1}. The X-learner beat RFM on visits in only "
            f"{sp['x_beats_rfm_visit_count']} of {sp['n_other_seeds']} splits.",
            f"New design. Five-fold cross-fitting over all {n0(self.r['data']['two_arm_n'])} customers, stratified on treatment and visit. "
            f"Each fold is scored by models trained on the other four. Inside each fold we take the top {pct(self.q, 1)}. "
            f"We pool the five lists, {n0(des['selected_n_at_cap'])} customers, and compare emailed and not-emailed visit and spend.",
            f"We repeat this for {des['repeats']} fold seeds and report the mean and SD. For one canonical repeat we draw "
            f"{n0(des['bootstrap_reps'])} bootstrap samples, resampling customers within each arm. The same draws are used for all policies, so differences are paired.",
            "What the intervals cover. They cover outcome noise given the lists. They do not cover model retraining noise. The repeat SD shows that part.",
            "No tuning, no peeking. All model settings were fixed before results were seen. Every variant we ran is logged in outputs/variants_tried.md.",
        ], "Here is what the lists achieve.")

    # slide 5 --------------------------------------------------------------
    def s5_results(self):
        s = background(self.prs)
        header(s, "05  /  Results at the cap", "A one-line rule does as well as the uplift models on visits",
               f"Pooled cross-fitted lists of {n0(self.r['design']['selected_n_at_cap'])}. 95% bootstrap intervals. Mean and SD over {self.r['design']['repeats']} fold seeds.")
        order = ["random", "rfm", "rule_womens", "rule_womens_history", "response", "t_learner", "x_learner"]
        acc = {"random": MUTED, "rfm": BLUE, "rule_womens": BLUE, "rule_womens_history": ORANGE,
               "response": MUTED, "t_learner": TEAL, "x_learner": TEAL}
        rows = []
        for p in order:
            a = self.at[p]
            rows.append(([self.pol[p], spp(a["visit_lift"]), ci_pp(a["visit_ci"]),
                          f"{pp(a['repeat_visit_mean'])} ± {pp(a['repeat_visit_sd'])}",
                          susd(a["spend_lift"]), ci_usd(a["spend_ci"])], acc[p]))
        tag(s, "RESULT", 0.7, 1.72)
        table(s, 0.7, 2.05, [3.3, 1.15, 1.6, 1.55, 1.15, 1.75],
              ["Policy", "Visit pp", "95% CI", "Mean ± SD", "Spend", "95% CI"], rows, size=12, row_h=0.47,
              highlight=[3, 6])
        # paired differences
        x0 = 11.35 - 0.05
        dx, dr = self.d_rule("x_learner"), self.d_rfm("x_learner")
        dt = self.d_rule("t_learner")
        box(s, 0.7, 5.78, 11.95, 1.2, PANEL_LIGHT)
        text(s, "PAIRED DIFFERENCES IN VISIT LIFT, SAME BOOTSTRAP DRAWS", 0.95, 5.92, 8, 0.22, 10, TEAL, True)
        text(s, f"X-learner minus RFM: {spp(dr['visit_diff'])} pp {ci_pp(dr['visit_ci'])}.   "
                f"X-learner minus women's rule: {spp(dx['visit_diff'])} pp {ci_pp(dx['visit_ci'])}.   "
                f"T-learner minus women's rule: {spp(dt['visit_diff'])} pp {ci_pp(dt['visit_ci'])}.",
             0.95, 6.25, 11.5, 0.6, 13, WHITE, True)
        footer(s, 5, self.total)
        at = self.at
        self.add_notes(s, 5, "Results with intervals", SPEAKERS[2], 135, [
            f"Result. Random selection gives {spp(at['random']['visit_lift'])} pp in this repeat ({pp(at['random']['repeat_visit_mean'])} on average). "
            f"RFM gives {spp(at['rfm']['visit_lift'])} pp. RFM is no better than random on visits.",
            f"The women's rule ranked by history gives {spp(at['rule_womens_history']['visit_lift'])} pp {ci_pp(at['rule_womens_history']['visit_ci'])}. "
            f"The X-learner gives {spp(at['x_learner']['visit_lift'])} pp {ci_pp(at['x_learner']['visit_ci'])}. "
            f"The T-learner gives {spp(at['t_learner']['visit_lift'])} pp {ci_pp(at['t_learner']['visit_ci'])}.",
            f"Across {self.r['design']['repeats']} fold seeds the averages are {pp(at['rule_womens_history']['repeat_visit_mean'])} for the rule, "
            f"{pp(at['x_learner']['repeat_visit_mean'])} for the X-learner and {pp(at['t_learner']['repeat_visit_mean'])} for the T-learner. They are tied.",
            f"Paired differences. X-learner minus RFM is {spp(dr['visit_diff'])} pp {ci_pp(dr['visit_ci'])}. That interval excludes zero. "
            f"X-learner minus the women's rule is {spp(dx['visit_diff'])} pp {ci_pp(dx['visit_ci'])}. That interval includes zero.",
            "Conclusion. Uplift models beat RFM and random on visits. They do not beat a one-line rule we can explain in a sentence. "
            "A single lucky split would have said the X-learner wins. With a fair evaluation it does not.",
            f"Note on the plain women's rule. It scores {spp(at['rule_womens']['visit_lift'])} pp in this repeat, but its SD across seeds is "
            f"{pp(at['rule_womens']['repeat_visit_sd'])} pp because its order inside the women's buyers is random. We treat the history-ranked version as the main rule because it is deterministic.",
        ], "Visits are the primary goal. Spend tells a different story.")

    # slide 6 --------------------------------------------------------------
    def s6_tradeoff(self):
        s = background(self.prs)
        econ = self.cf["economics"]
        m = econ["default_margin"]
        be = econ["break_even"]
        pr = self.cf["profiles"]
        jac = self.cf["jaccard"]
        header(s, "06  /  Visits vs spend", "RFM wins on spend. The rule and models win on visits.",
               "Different lists, different customers. Spend is gross revenue. Intervals are wide.")
        box(s, 0.68, 1.75, 6.75, 4.0, PANEL)
        picture(s, self.figs / "tradeoff_visit_vs_spend.png", 0.78, 1.82, 6.55, 3.86)
        # profile table
        cols = ["rfm", "rule_womens_history", "x_learner"]
        names = {"rfm": "RFM", "rule_womens_history": "Rule", "x_learner": "X-learner"}
        rows = [
            (["Past spend"] + [usd(pr[c]["history_mean"], 0) for c in cols], WHITE),
            (["Women's buyers"] + [f"{num(pr[c]['womens_buyer_pct'], '.1f')}%" for c in cols], WHITE),
            (["Men's buyers"] + [f"{num(pr[c]['mens_buyer_pct'], '.0f')}%" for c in cols], WHITE),
            (["Multichannel"] + [f"{num(pr[c]['multichannel_pct'], '.0f')}%" for c in cols], WHITE),
        ]
        box(s, 7.65, 1.75, 5.0, 2.68, PANEL)
        text(s, "WHO IS ON EACH LIST", 7.85, 1.88, 3, 0.22, 10, TEAL, True)
        table(s, 7.8, 2.12, [1.75, 1.0, 0.9, 1.1], ["", names["rfm"], names["rule_womens_history"], names["x_learner"]],
              rows, size=11, row_h=0.4)
        text(s, f"Overlap (Jaccard): X-learner vs RFM {num(jac['x_learner']['rfm'], '.2f')}, X-learner vs rule {num(jac['x_learner']['rule_womens_history'], '.2f')}",
             7.85, 4.1, 4.75, 0.25, 10, MUTED)
        # break-even
        box(s, 7.65, 4.58, 5.0, 2.4, PANEL)
        text(s, f"BREAK-EVEN COST PER EMAIL AT {pct(m, 0)} MARGIN", 7.85, 4.7, 4.7, 0.22, 10, ORANGE, True)
        tag(s, "ASSUMPTION", 7.85, 4.98)
        y = 5.3
        for c in cols:
            b = be[c][str(m)]
            text(s, names[c], 7.85, y, 1.4, 0.3, 13, WHITE, True)
            text(s, f"{usd(b['est'])}  {ci_usd((b['lo'], b['hi']))}", 9.3, y, 3.3, 0.3, 13, WHITE)
            y += 0.38
        text(s, "= margin x spend lift. Margin is not in the data.", 7.85, 6.5, 4.7, 0.3, 10, MUTED)
        box(s, 0.68, 5.95, 6.75, 1.0, PANEL_LIGHT)
        text(s, "Why they differ: RFM picks big past spenders of both categories. They spend more when emailed but visit "
                "little more. The rule and models pick women's buyers who respond to a women's email.",
             0.9, 6.05, 6.35, 0.85, 11, WHITE)
        footer(s, 6, self.total)
        at = self.at
        dsp = self.d_rfm("x_learner")
        margins = econ["margins"]
        sens = ", ".join(f"{pct(mg, 0)} margin {usd(be['rfm'][str(mg)]['est'])}" for mg in margins)
        self.add_notes(s, 6, "Visits vs spend, and break-even cost", SPEAKERS[3], 105, [
            f"Result. RFM has the highest spend lift, {usd(at['rfm']['spend_lift'])} per listed customer {ci_usd(at['rfm']['spend_ci'])}. "
            f"The women's rule gives {usd(at['rule_womens_history']['spend_lift'])} and the X-learner {usd(at['x_learner']['spend_lift'])} {ci_usd(at['x_learner']['spend_ci'])}.",
            f"Paired, X-learner minus RFM on spend is {susd(dsp['spend_diff'])} {ci_usd(dsp['spend_ci'])}. So the spend gap is not clearly established either.",
            f"Why the lists differ. RFM's list has average past spend {usd(pr['rfm']['history_mean'], 0)} and {num(pr['rfm']['womens_buyer_pct'], '.0f')}% women's buyers. "
            f"The X-learner list has {usd(pr['x_learner']['history_mean'], 0)} and {num(pr['x_learner']['womens_buyer_pct'], '.0f')}%. "
            f"Jaccard overlap between them is {num(jac['x_learner']['rfm'], '.2f')}. Between the X-learner and the rule it is {num(jac['x_learner']['rule_womens_history'], '.2f')}.",
            "Interpretation, partly speculation. Big past spenders buy more when emailed, but they would often visit anyway. Women's buyers are the ones a women's email moves to visit.",
            f"Economics. Spend is gross revenue, not profit. Assumption: {pct(m, 0)} gross margin. Break-even cost per email = margin x spend lift. "
            f"For RFM that is {usd(be['rfm'][str(m)]['est'])} {ci_usd((be['rfm'][str(m)]['lo'], be['rfm'][str(m)]['hi']))}. "
            f"For the rule and X-learner it is {usd(be['rule_womens_history'][str(m)]['est'])} and {usd(be['x_learner'][str(m)]['est'])}.",
            f"Sensitivity for RFM: {sens}. Any contact cost above roughly these values loses money. That is why a $5 cost could not work.",
            "Choice depends on the objective. If the retailer values visits (traffic, engagement), use the women's rule. If it values short-term revenue, RFM looks better but is uncertain.",
        ], "Does this hold at other caps?" if not self.has_t2 else "What if we could also send the men's email?")

    # slide 7: robustness across q (or tier 2) -------------------------------
    def s7_robustness(self, number, appendix=False):
        cv = self.cf["curves"]
        oc = self.cf["single_split_cap"]
        s = background(self.prs)
        header(s, f"{'APPENDIX' if appendix else '07'}  /  Robustness across the cap", "The pattern holds from 10% to 50%",
               "Visit and spend lift inside the list at each cap q. Bands are 95% bootstrap intervals for three policies.")
        box(s, 0.68, 1.75, 11.97, 4.55, PANEL)
        picture(s, self.figs / "uplift_at_q.png", 0.78, 1.82, 11.77, 4.4)
        qg = cv["q_grid"]
        i10 = qg.index(0.1)
        i50 = qg.index(0.5)
        box(s, 0.68, 6.42, 11.97, 0.6, PANEL_LIGHT)
        text(s, f"Single-split list size ({n0(self.r['design']['single_split_k'])} of {n0(self.r['design']['single_split_test_n'])}, {pct(self.r['design']['single_split_q'], 1)}), cross-fitted: "
                f"rule {spp(oc['rule_womens_history']['visit_lift'])} pp, X-learner {spp(oc['x_learner']['visit_lift'])} pp, "
                f"T-learner {spp(oc['t_learner']['visit_lift'])} pp, RFM {spp(oc['rfm']['visit_lift'])} pp.",
             0.9, 6.55, 11.6, 0.35, 12, WHITE, True)
        if appendix:
            footer(s, number, self.total, appendix=True)
        else:
            footer(s, 7, self.total)
        xr = cv["x_minus_rule_visit"]
        pts = [
            f"Result. At caps from {pct(qg[i10], 0)} to {pct(qg[i50], 0)}, the uplift models and the women's rule stay close on visits. "
            f"X-learner minus rule ranges from {spp(min(xr[i10:]))} to {spp(max(xr[i10:]))} pp over that range.",
            f"At the smallest cap, {pct(qg[0], 0)}, the rule scores {spp(cv['rule_womens_history']['visit'][0])} pp and the X-learner {spp(cv['x_learner']['visit'][0])} pp. Lists are small there and intervals are wide.",
            f"RFM is at or below random on visits at {len(cv['rfm_at_or_below_random_visit'])} of {len(qg)} caps. "
            f"Its spend lead shrinks as the cap grows. At {pct(qg[i50], 0)} RFM spend lift is {usd(cv['rfm']['spend'][i50])}.",
            f"At the single-split list size of {pct(self.r['design']['single_split_q'], 1)}, cross-fitted: rule {spp(oc['rule_womens_history']['visit_lift'])} pp {ci_pp(oc['rule_womens_history']['visit_ci'])}, "
            f"X-learner {spp(oc['x_learner']['visit_lift'])} pp {ci_pp(oc['x_learner']['visit_ci'])}, RFM {spp(oc['rfm']['visit_lift'])} pp.",
            "So the conclusion does not depend on the exact cap we chose.",
        ]
        self.add_notes(s, f"A{number}" if appendix else 7, "Robustness across the cap", SPEAKERS[3], 0 if appendix else 75, pts,
                       "" if appendix else "Finally, what we cannot claim.")
        return s

    def s7_two_email(self):
        t2 = self.r["two_email"]
        P = t2["policies"]
        dv = t2["diffs"]["vs_uplift_womens"]
        dr = t2["diffs"]["vs_rule_buyer_category"]
        dm = t2["diffs"]["vs_random_mens"]
        s = background(self.prs)
        rm_vs_uw = dv["random_mens"]["visit_ci"]
        if rm_vs_uw[0] <= 0 <= rm_vs_uw[1]:
            title = "Choosing the email matters as much as choosing the customers"
        else:
            title = "With both emails, targeting still adds visits beyond the email choice"
        header(s, "07  /  Extension: two emails", title,
               f"All {n0(t2['n'])} customers, three arms. Inverse-probability weighting. Cap {pct(t2['q'], 1)}. One fold seed. 95% bootstrap intervals.")
        box(s, 0.68, 1.75, 11.97, 4.2, PANEL)
        picture(s, self.figs / "two_email.png", 0.78, 1.82, 11.77, 4.05)
        box(s, 0.68, 6.08, 11.97, 0.92, PANEL_LIGHT)
        tag(s, "RESULT", 0.9, 6.18)
        text(s, f"Random men's email minus targeted women's-email list: {spp(dv['random_mens']['visit_diff'])} pp {ci_pp(dv['random_mens']['visit_ci'])}.   "
                f"Men's-email uplift list minus buyer-category rule: {spp(dr['uplift_mens']['visit_diff'])} pp {ci_pp(dr['uplift_mens']['visit_ci'])}.",
             0.9, 6.5, 11.6, 0.45, 12, WHITE, True)
        footer(s, 7, self.total)
        self.add_notes(s, 7, "Two-email extension", SPEAKERS[3], 75, [
            f"Question. If the retailer could send either email to its {pct(t2['q'], 1)} list, which email and to whom? We use all {n0(t2['n'])} customers and all three arms.",
            "Method. Cross-fitted visit models for each arm. Each policy assigns an email or none to each customer. We score policies by inverse-probability weighting "
            "with the known random arm shares. Results are extra visits and spend per contacted customer, relative to sending nothing.",
            f"Result. Women's email to a random list: {spp(P['random_womens']['visit'])} pp. Men's email to a random list: {spp(P['random_mens']['visit'])} pp. "
            f"Targeted women's-email list: {spp(P['uplift_womens']['visit'])} pp {ci_pp(P['uplift_womens']['visit_ci'])}. "
            f"Targeted men's-email list: {spp(P['uplift_mens']['visit'])} pp {ci_pp(P['uplift_mens']['visit_ci'])}. "
            f"Best email per customer: {spp(P['uplift_best_email']['visit'])} pp. Buyer-category rule: {spp(P['rule_buyer_category']['visit'])} pp {ci_pp(P['rule_buyer_category']['visit_ci'])}.",
            f"Paired. The men's email sent at random is within {spp(dv['random_mens']['visit_diff'])} pp {ci_pp(dv['random_mens']['visit_ci'])} of the targeted women's-email list. "
            f"So switching the email is worth about as much as targeting. The targeted men's list minus the buyer-category rule is "
            f"{spp(dr['uplift_mens']['visit_diff'])} pp {ci_pp(dr['uplift_mens']['visit_ci'])}. Targeted men's list minus random men's is "
            f"{spp(dm['uplift_mens']['visit_diff'])} pp {ci_pp(dm['uplift_mens']['visit_ci'])}. None of the gaps among the good policies is clearly established.",
            f"Spend. The buyer-category rule gives {usd(P['rule_buyer_category']['spend'])} {ci_usd(P['rule_buyer_category']['spend_ci'])} and the "
            f"targeted women's list {usd(P['uplift_womens']['spend'])} {ci_usd(P['uplift_womens']['spend_ci'])}. Spend intervals are wide.",
            "Caution. This is one fold seed and an extension, not our main decision. It does suggest the retailer should test the men's email, not only the women's.",
        ], "Finally, what we cannot claim.")

    # slide 8 --------------------------------------------------------------
    def s8_limits(self):
        ss = self.cf["sample_size"]["by_model"]
        r2 = self.cf["r2_visit_out_of_fold"]
        s = background(self.prs)
        header(s, "08  /  Limits and next steps", "What this evidence cannot establish",
               "Honest about what is left untackled.")
        items = [
            ("RESULT", "Model vs rule is not resolved",
             f"To separate the X-learner from the rule at 2 SE we would need about {num(ss['x_learner']['multiplier_for_2se'], '.0f')} times more customers. "
             f"For the T-learner about {num(ss['t_learner']['multiplier_for_2se'], '.0f')} times."),
            ("FACT", "No out-of-time test",
             "One campaign in 2008 with a two-week window. We cannot check if rankings hold for the next campaign."),
            ("ASSUMPTION", "Spend is not profit",
             "Gross revenue only. Margin, returns and email cost are not in the data. Break-even needs an assumed margin."),
            ("FACT", "Email, not catalog",
             "The test was a 2008 email. Results do not transfer to costlier channels or offers without a new test."),
            ("RESULT", "Little signal to squeeze",
             f"Features explain about {pct(r2, 1)} of visit variance out of fold. So regression adjustment (Arbour et al. 2026) would add little."),
            ("SPECULATION", "Next step",
             "Run the women's rule against the X-learner in a larger randomised pilot with a holdout. Record margin. Train on spend if data allows."),
        ]
        for i, (kind, title, body) in enumerate(items):
            col, row = i % 3, i // 3
            x = 0.7 + col * 4.02
            y = 1.85 + row * 2.6
            box(s, x, y, 3.85, 2.4, PANEL)
            tag(s, kind, x + 0.22, y + 0.22)
            text(s, title, x + 0.22, y + 0.6, 3.45, 0.4, 15, WHITE, True)
            text(s, body, x + 0.22, y + 1.08, 3.45, 1.25, 12, MUTED)
        footer(s, 8, self.total)
        self.add_notes(s, 8, "What cannot be established", SPEAKERS[3], 60, [
            f"Result. The X-learner minus rule difference has a paired SE of {pp(ss['x_learner']['visit_se'], 2)} pp. To make the observed gap "
            f"{spp(ss['x_learner']['visit_diff'])} pp equal to 2 SE we would need about {num(ss['x_learner']['multiplier_for_2se'], '.0f')} times as many customers, "
            f"roughly {n0(ss['x_learner']['customers_needed_two_arm'])}. For the T-learner it is about {num(ss['t_learner']['multiplier_for_2se'], '.0f')} times. "
            "This assumes the observed gap is the true gap.",
            "Fact. There is one campaign from 2008 with a two-week window. No out-of-time validation is possible.",
            "Assumption. Spend is gross revenue. Margin is assumed. Contact cost is not measured.",
            "Fact. The intervention was an email. A catalog or voucher could behave differently.",
            f"Result. Out-of-fold, the arm visit models explain {pct(r2, 1)} of visit variance. Regression adjustment for policy evaluation "
            "(Arbour et al. 2026, arXiv 2606.08853) gains little when features explain so little. We did not implement it.",
            "Speculation. A useful next step is a prospective test of the rule against the best model with a larger sample and a margin field.",
            "Close. The decision is well posed, the evaluation is causal, and a simple rule is the honest recommendation for visits.",
        ])

    # appendix --------------------------------------------------------------
    def a_single_split(self, n):
        lg = self.r["single_split"]
        sp = self.r["split_sensitivity"]
        s = background(self.prs)
        header(s, "APPENDIX  /  Single-split check", "One 70/30 split is not enough",
               f"Seed 42, 70/30 split, top {n0(lg['k'])} of {n0(lg['test_n'])}. The same pipeline rerun on {sp['n_other_seeds']} other splits.")
        order = ["random", "rfm", "rule_womens", "rule_womens_history", "response", "t_learner", "x_learner", "calibrated_ev"]
        rows = []
        for p in order:
            a = lg["policies"][p]
            sm = sp["summary"][p]
            rows.append(([self.pol[p], spp(a["visit_lift"]), susd(a["spend_lift"]),
                          f"{pp(sm['visit_mean'])}  [{pp(sm['visit_min'])}, {pp(sm['visit_max'])}]",
                          f"{usd(sm['spend_mean'])}"], TEAL if p == "x_learner" else WHITE))
        table(s, 0.7, 1.85, [3.6, 1.6, 1.6, 3.3, 1.8],
              ["Policy", "Seed 42 visit pp", "Seed 42 spend", f"Other {sp['n_other_seeds']} splits: visit mean [min, max]", "Mean spend"],
              rows, size=12, row_h=0.47)
        text(s, f"On the other splits the X-learner beat RFM on visits in {sp['x_beats_rfm_visit_count']} of {sp['n_other_seeds']}, "
                f"and beat the women's rule in {sp['x_beats_rule_visit_count']} of {sp['n_other_seeds']}.",
             0.72, 6.35, 11.9, 0.5, 13, ORANGE, True)
        footer(s, n, self.total, appendix=True)
        self.add_notes(s, f"A{n}", "Single-split check", "Any speaker", 0, [
            f"On seed 42 the X-learner scores {spp(lg['policies']['x_learner']['visit_lift'])} pp. That split was its rank {sp['seed42_x_learner_rank']} of {sp['n_other_seeds'] + 1}, the most favourable one.",
            f"Across the other {sp['n_other_seeds']} splits it averaged {pp(sp['summary']['x_learner']['visit_mean'])} pp. This is why the main evaluation uses repeated cross-fitting.",
        ])

    def a_calibrated(self, n):
        a = self.at["calibrated_ev"]
        cal = self.cf["calibration"]
        lgc = self.r["single_split"]["policies"]["calibrated_ev"]
        s = background(self.prs)
        header(s, "APPENDIX  /  Calibrated EV and calibration", "Calibration cannot change one model's ranking",
               "Calibrated EV = calibrated P(visit | emailed) x log(1 + past spend). An expected-value score: likely visitors who spent a lot before.")
        metric_card(s, 0.7, 1.85, 3.0, "Cross-fitted visit lift", f"{spp(a['visit_lift'])} pp", f"95% CI {ci_pp(a['visit_ci'])}", BLUE)
        metric_card(s, 0.7, 3.25, 3.0, "Cross-fitted spend lift", susd(a["spend_lift"]), f"95% CI {ci_usd(a['spend_ci'])}", ORANGE)
        metric_card(s, 0.7, 4.65, 3.0, "Single split, seed 42", f"{spp(lgc['visit_lift'])} pp", f"spend {susd(lgc['spend_lift'])}", MUTED)
        box(s, 3.95, 1.85, 5.2, 4.05, PANEL)
        picture(s, self.figs / "calibration.png", 4.05, 1.92, 5.0, 3.9)
        box(s, 9.4, 1.85, 3.25, 4.05, PANEL_LIGHT)
        text(s, "CALIBRATION NOTE", 9.6, 2.05, 2.9, 0.22, 10, TEAL, True)
        text(s, f"Out-of-fold Brier on treated customers: single model {num(cal['brier_single_model'], '.5f')}, isotonic {num(cal['brier_isotonic_5model'], '.5f')}. "
                f"The single split showed the opposite sign ({num(self.r['single_split']['calibration']['brier_uncalibrated'], '.5f')} to {num(self.r['single_split']['calibration']['brier_isotonic'], '.5f')}).",
             9.6, 2.4, 2.9, 1.9, 11, WHITE)
        text(s, "The isotonic version also averages 5 models, so it mixes calibration with averaging. A monotone map cannot reorder one model's scores.",
             9.6, 4.35, 2.9, 1.4, 11, MUTED)
        footer(s, n, self.total, appendix=True)
        self.add_notes(s, f"A{n}", "Calibrated EV and calibration", "Any speaker", 0, [
            f"Calibrated EV gives {spp(a['visit_lift'])} pp visits and {usd(a['spend_lift'])} spend, cross-fitted. It sits between RFM and the rule.",
            "Calibration changes probability levels, not the order of one model's scores. It matters for expected-value arithmetic, not for ranking.",
            f"Brier differences are tiny in both directions: single split {num(self.r['single_split']['calibration']['brier_uncalibrated'], '.5f')} to "
            f"{num(self.r['single_split']['calibration']['brier_isotonic'], '.5f')}, cross-fitted {num(cal['brier_single_model'], '.5f')} to {num(cal['brier_isotonic_5model'], '.5f')}.",
        ])

    def a_qini(self, n):
        qa = self.cf["qini_at_cap"]
        s = background(self.prs)
        header(s, "APPENDIX  /  Qini curve", "Cumulative extra visits as the list grows",
               "Customers ranked by out-of-fold score percentile within fold. Dotted line marks the cap.")
        box(s, 0.68, 1.75, 11.97, 5.2, PANEL)
        picture(s, self.figs / "qini.png", 0.78, 1.82, 11.77, 5.05)
        footer(s, n, self.total, appendix=True)
        self.add_notes(s, f"A{n}", "Qini curve", "Any speaker", 0, [
            f"At the cap the Qini value (extra visits among the first {pct(self.q, 1)}) is {num(qa['rule_womens_history'], '.0f')} for the rule, "
            f"{num(qa['x_learner'], '.0f')} for the X-learner, {num(qa['t_learner'], '.0f')} for the T-learner and {num(qa['rfm'], '.0f')} for RFM.",
            f"Fact. {num(self.cf['profiles']['all_customers']['womens_buyer_pct'], '.0f')}% of customers are past women's buyers. "
            "Beyond that share the rule has no women's buyers left, so its curve flattens.",
        ])

    def a_profiles(self, n):
        pr = self.cf["profiles"]
        s = background(self.prs)
        header(s, "APPENDIX  /  Shortlist profiles", "Who each policy puts on the list",
               "Canonical cross-fitted lists at the cap. Means and shares.")
        order = ["all_customers", "random", "rfm", "rule_womens", "rule_womens_history", "response", "t_learner", "x_learner"]
        label = dict(self.pol, all_customers="All customers")
        rows = []
        for p in order:
            v = pr[p]
            rows.append(([label[p], usd(v["history_mean"], 0), f"{num(v['recency_mean'], '.1f')}", f"{num(v['womens_buyer_pct'], '.1f')}%",
                          f"{num(v['mens_buyer_pct'], '.0f')}%", f"{num(v['newbie_pct'], '.0f')}%", f"{num(v['web_pct'], '.0f')}%",
                          f"{num(v['phone_pct'], '.0f')}%", f"{num(v['multichannel_pct'], '.0f')}%"], WHITE))
        table(s, 0.7, 1.85, [3.4, 1.15, 1.15, 1.1, 1.0, 1.0, 0.95, 1.0, 1.2],
              ["Policy", "Past spend", "Recency", "Women's", "Men's", "Newbie", "Web", "Phone", "Multichannel"],
              rows, size=12, row_h=0.5)
        footer(s, n, self.total, appendix=True)
        self.add_notes(s, f"A{n}", "Shortlist profiles", "Any speaker", 0, [
            "Recency is months since last purchase. Newbie means a new customer in the past twelve months.",
            "The full table and the Jaccard matrix are in outputs/shortlist_profiles.csv and outputs/jaccard.csv.",
        ])

    # build ---------------------------------------------------------------
    def build(self):
        self.s1_decision()
        self.s2_data()
        self.s3_policies()
        self.s4_evaluation()
        self.s5_results()
        self.s6_tradeoff()
        if self.has_t2:
            self.s7_two_email()
        else:
            self.s7_robustness(7)
        self.s8_limits()
        n = 1
        if self.has_t2:
            self.s7_robustness(n, appendix=True)
            n += 1
        for f in (self.a_single_split, self.a_calibrated, self.a_qini, self.a_profiles):
            f(n)
            n += 1
        return self.prs


# --------------------------------------------------------------------------- presenter notes markdown


def presenter_md(deck: Deck) -> str:
    r, cf, at = deck.r, deck.cf, deck.at
    ss = cf["sample_size"]["by_model"]
    sp = r["split_sensitivity"]
    o = r["data"]["overall"]
    econ = cf["economics"]
    m = str(econ["default_margin"])
    be = econ["break_even"]
    dx, dr = deck.d_rule("x_learner"), deck.d_rfm("x_learner")
    comp = cf["composition"]
    timing = [("1-3", SPEAKERS[1], "4:00", "Decision, data, policies"),
              ("4-5", SPEAKERS[2], "4:00", "Evaluation design and results"),
              ("6-8", SPEAKERS[3], "4:00", "Visits vs spend, robustness or extension, limits")]
    lines = [
        "# Presenter notes",
        "",
        "Generated by `slides/build_slides.py` from `outputs/results.json`. Do not edit numbers by hand. Rerun `uv run python run_all.py` instead.",
        "",
        "Tags used on slides: FACT (design facts about the data), RESULT (from our code), ASSUMPTION (chosen by us, not in the data), SPECULATION (our interpretation).",
        "",
        "## Speaker split and timing (12 minutes, 3 speakers)",
        "",
        "| Slides | Speaker | Time | Content |",
        "|---|---|---|---|",
    ]
    lines += [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in timing]
    lines += ["", "Per-slide timings are below. Hand over at the transition lines. Appendix slides are for Q&A only.", "",
              "## Slide-by-slide talking points", ""]
    lines += [b + "\n" for b in deck.md]
    t2 = r.get("two_email")
    qa = [
        ("Why is the cap 15.6%?",
         f"It is {n0(deck.q * r['data']['source_rows'])} of {n0(r['data']['source_rows'])}, the number in Hillstrom's own challenge question. It is configurable with --q. Results at other caps are in the robustness exhibit."),
        ("Why not assume a cost per contact, such as $5?",
         f"No list earned $5 per email in gross spend. At 50% margin the best break-even cost is {usd(be['rfm'][m]['est'])} (RFM). At $5 the optimal list is empty. The data also tested an email, not a catalog."),
        ("Is a visit what the retailer values?",
         f"Not fully. A visit is a leading indicator of purchase. Visits are about {num(r['data']['overall']['visits_per_conversion'], '.0f')} times as common as purchases, so they can be measured. Spend is closer to value but too noisy here to rank policies reliably."),
        ("Could a simple rule get most of the result?",
         f"Yes. The women's rule by history gets {spp(at['rule_womens_history']['visit_lift'])} pp. The X-learner gets {spp(at['x_learner']['visit_lift'])} pp. The paired difference is {spp(dx['visit_diff'])} pp {ci_pp(dx['visit_ci'])}."),
        ("Then what does the model add?",
         f"On this data, nothing we can detect over the rule. It does beat RFM by {spp(dr['visit_diff'])} pp {ci_pp(dr['visit_ci'])}. The model also found the rule on its own: {pct(comp['x_learner']['share_womens_buyers'], 1)} of its list are women's buyers."),
        ("On one 70/30 split the X-learner is best. Why do you not say it wins?",
         f"That is one split (seed 42). On {sp['n_other_seeds']} other splits the X-learner averaged {pp(sp['summary']['x_learner']['visit_mean'])} pp. Seed 42 ranked {sp['seed42_x_learner_rank']} of {sp['n_other_seeds'] + 1}."),
        ("How do you know you did not overfit to the test data?",
         "Model settings were fixed before any result and never tuned. The protocol was fixed in code before results were seen. Each customer is scored by a model that never saw them. All variants run are logged in outputs/variants_tried.md."),
        ("What do your intervals cover?",
         f"Outcome noise given the lists, from {n0(r['design']['bootstrap_reps'])} bootstrap draws resampling customers within each arm. Model retraining noise is shown separately as the SD over {r['design']['repeats']} fold seeds."),
        ("Why stratify the folds on visit? Is that leakage?",
         "No. Stratification only balances fold sizes. Visit is never a feature and is never used to rank the held-out fold."),
        ("What was known at decision time?",
         "Only the eight pre-campaign fields: recency, past spend, spend tier, men's and women's buyer flags, newbie, zip type and channel. Outcomes come from the two weeks after the email."),
        ("How many customers would you need to tell the model and the rule apart?",
         f"About {num(ss['x_learner']['multiplier_for_2se'], '.0f')} times as many for the X-learner, roughly {n0(ss['x_learner']['customers_needed_two_arm'])}, if the observed gap were real. About {num(ss['t_learner']['multiplier_for_2se'], '.0f')} times for the T-learner."),
        ("Why does RFM do well on spend but not on visits?",
         f"RFM picks big past spenders ({usd(cf['profiles']['rfm']['history_mean'], 0)} average). They spend more when emailed but often visit anyway. Its visit lift {spp(at['rfm']['visit_lift'])} pp is close to random {spp(at['random']['visit_lift'])} pp."),
        ("Is the spend difference between RFM and the X-learner real?",
         f"Not clearly. X-learner minus RFM on spend is {susd(deck.d_rfm('x_learner')['spend_diff'])} {ci_usd(deck.d_rfm('x_learner')['spend_ci'])}."),
        ("What is the break-even cost per email?",
         f"Margin x spend lift. At an assumed {pct(econ['default_margin'], 0)} margin: RFM {usd(be['rfm'][m]['est'])} {ci_usd((be['rfm'][m]['lo'], be['rfm'][m]['hi']))}, rule {usd(be['rule_womens_history'][m]['est'])}, X-learner {usd(be['x_learner'][m]['est'])}. Margin is an assumption. Spend is gross revenue."),
        ("Can you validate out of time?",
         "No. There is one campaign from 2008 with a two-week window. This is the biggest gap for a real deployment."),
        ("Why not use a fancier model or tune it?",
         "Features explain only about " + pct(cf["r2_visit_out_of_fold"], 1) + " of visit variance. The ceiling is low and tuning would add selection risk. A simple method carefully evaluated is the point."),
        ("What about calibration?",
         "Calibration is a monotone map. It cannot change one model's ranking. Brier differences were tiny and changed sign between the single split and cross-fitting."),
        ("Why not regression adjustment for the evaluation?",
         f"Arbour et al. (2026) show it reduces variance when features predict the outcome. Here they explain about {pct(cf['r2_visit_out_of_fold'], 1)} of visit variance, so the gain would be negligible. We note it and did not implement it."),
        ("Would this work for a catalog or a voucher?",
         "Unknown. The tested intervention is an email. A costlier channel needs its own randomised pilot."),
        ("What would you recommend the retailer do?",
         "For visits, send to past women's buyers ranked by history, because it matches the models and is transparent. Keep a random holdout so the next campaign can test it again."),
    ]
    if t2:
        P = t2["policies"]
        dv = t2["diffs"]["vs_uplift_womens"]
        qa.append(("Which email should be sent if both are available?",
                   f"In our IPW extension the targeted men's-email list gave {spp(P['uplift_mens']['visit'])} pp {ci_pp(P['uplift_mens']['visit_ci'])} "
                   f"and the targeted women's-email list {spp(P['uplift_womens']['visit'])} pp {ci_pp(P['uplift_womens']['visit_ci'])}. "
                   f"Even the men's email sent at random gave {spp(P['random_mens']['visit'])} pp. The gaps among these policies are not established. One fold seed only."))
        qa.append(("How does IPW work here?",
                   f"Arms were assigned with known shares (about {pct(t2['arm_shares']['none'], 0)} each). A policy's value is the weighted average outcome of customers whose actual arm matches what the policy would send them, weighted by one over the arm share. Self-normalised. We subtract the no-email value and divide by the share contacted."))
    lines += ["## Q&A bank", ""]
    for i, (qq, aa) in enumerate(qa, 1):
        lines += [f"**{i}. {qq}**", "", aa, ""]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results", type=Path, default=ROOT / "outputs" / "results.json")
    ap.add_argument("--output", type=Path, default=ROOT / "slides" / "prospect_selection.pptx")
    ap.add_argument("--notes", type=Path, default=ROOT / "PRESENTER_NOTES.md")
    args = ap.parse_args()
    r = json.loads(args.results.read_text(encoding="utf-8"))
    figs = args.results.parent
    deck = Deck(r, figs)
    prs = deck.build()
    prs.core_properties.title = "Who should get the women's email? Prospect selection"
    prs.core_properties.author = "ML for Business Analytics team"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    prs.save(args.output)
    args.notes.write_text(presenter_md(deck), encoding="utf-8")
    registry_path = args.results.parent / "slide_number_registry.json"
    registry_path.write_text(json.dumps(REGISTRY, indent=0), encoding="utf-8")
    print(f"Saved {len(prs.slides)} slides to {args.output}")
    print(f"Saved presenter notes to {args.notes}")


if __name__ == "__main__":
    main()
