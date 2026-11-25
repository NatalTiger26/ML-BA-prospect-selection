"""Write PROJECT_GUIDE.html: a detailed, plain-language guide to the whole project.

Every v2 number is read from outputs_v2/results.json. v1 numbers are read from the
untouched outputs/results.json. Slide titles, speaker split and the Q&A bank are read
from the built deck and PRESENTER_NOTES.md. Figures are embedded, so the single HTML
file can be opened anywhere or shared with teammates.

Provenance badges on the page:
  NEW      added in v2
  FROM V1  already in the repo before v2. The page only describes it.
  CHANGED  existed in v1 and was modified in v2

    uv run python make_guide.py
"""

from __future__ import annotations

import base64
import html
import json
import re
import subprocess
from pathlib import Path

from pptx import Presentation

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs_v2"
R = json.loads((OUT / "results.json").read_text(encoding="utf-8"))
V1 = json.loads((ROOT / "outputs" / "results.json").read_text(encoding="utf-8"))
CF = R["crossfit"]
AT = CF["at_cap"]
POL = R["design"]["policies"]
T2 = R.get("tier2")


# ============================================================================ helpers
def pp(x, d=1):
    return f"{100 * x:.{d}f}"


def spp(x, d=1):
    return f"{100 * x:+.{d}f} pp"


def usd(x, d=2):
    return f"-${abs(x):,.{d}f}" if x < 0 else f"${x:,.{d}f}"


def susd(x, d=2):
    return f"-${abs(x):,.{d}f}" if x < 0 else f"+${x:,.{d}f}"


def ci_pp(c, d=1):
    return f'<span class="nw">[{pp(c[0], d)}, {pp(c[1], d)}]</span>'


def ci_usd(c):
    return f'<span class="nw">[{usd(c[0])}, {usd(c[1])}]</span>'


def pct(x, d=1):
    return f"{100 * x:.{d}f}%"


def n0(x):
    return f"{x:,.0f}"


def esc(s):
    return html.escape(str(s))


def img(path: Path, alt: str, badge: str = ""):
    data = base64.b64encode(path.read_bytes()).decode()
    rel = path.relative_to(ROOT).as_posix()
    return (f'<figure><img src="data:image/png;base64,{data}" alt="{esc(alt)}" loading="lazy">'
            f'<figcaption>{badge}{esc(alt)} <span class="src">{rel}</span></figcaption></figure>')


def fig(name, alt, badge=""):
    return img(OUT / name, alt, badge)


def includes_zero(c):
    return c[0] <= 0 <= c[1]


def verdict(c):
    return '<span class="pill no">not clear</span>' if includes_zero(c) else '<span class="pill yes">clear</span>'


NEW = '<span class="b b-new">NEW</span>'
V1B = '<span class="b b-v1">FROM V1</span>'
CHG = '<span class="b b-chg">CHANGED</span>'
FACT = '<span class="tag t-fact">FACT</span>'
RES = '<span class="tag t-result">RESULT</span>'
ASM = '<span class="tag t-assume">ASSUMPTION</span>'
SPEC = '<span class="tag t-spec">SPECULATION</span>'


def table(headers, rows, cls=""):
    th = "".join(f"<th>{h}</th>" for h in headers)
    body = "\n".join(r if r.startswith("<tr") else f"<tr>{r}</tr>" for r in rows)
    return f'<div class="tw"><table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def td(*cells):
    return "".join(f"<td>{c}</td>" for c in cells)


def section(id_, title, badge, body):
    return f'<section id="{id_}"><h2>{title} {badge}</h2>{body}<p class="top"><a href="#top">Back to top</a></p></section>'


def details(summary, body):
    return f"<details><summary>{summary}</summary><div class='det'>{body}</div></details>"


# ============================================================================ derived values
d = R["data"]
o = d["overall"]
des = R["design"]
q = des["q"]
sel_n = des["selected_n_at_cap"]
reps = des["repeats"]
rule, x, t, rfm, rnd = (AT[k] for k in ("rule_womens_history", "x_learner", "t_learner", "rfm", "random"))
dx_rule = CF["diffs"]["vs_rule_womens_history"]["x_learner"]
dx_rfm = CF["diffs"]["vs_rfm"]["x_learner"]
ss = CF["sample_size"]
econ = CF["economics"]
m = str(econ["default_margin"])
be = econ["break_even"]
sp = R["split_sensitivity"]
lg = R["legacy"]
pr = CF["profiles"]
jac = CF["jaccard"]
comp = CF["composition"]
cv = CF["curves"]
ORDER = ["random", "rfm", "rule_womens", "rule_womens_history", "response", "t_learner", "x_learner", "calibrated_ev"]
SHORT = {"random": "Random", "rfm": "RFM", "rule_womens": "Women's", "rule_womens_history": "Women's+hist",
         "response": "Response", "t_learner": "T-learner", "x_learner": "X-learner", "calibrated_ev": "Cal. EV"}


def git_log():
    try:
        out = subprocess.run(["git", "log", "--reverse", "--format=%h|%ad|%s", "--date=short"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout.strip().splitlines()
        return [l.split("|", 2) for l in out]
    except Exception:
        return []


def deck_outline():
    prs = Presentation(ROOT / "slides" / "prospect_selection_v2.pptx")
    rows = []
    main_i = 0
    for i, s in enumerate(prs.slides, 1):
        texts = [sh.text_frame.text for sh in s.shapes if sh.has_text_frame and sh.text_frame.text.strip()]
        eyebrow, title = texts[0], texts[1].replace("\n", " ")
        note = s.notes_slide.notes_text_frame.text.split("\n")[0]
        appendix = eyebrow.upper().startswith("APPENDIX")
        if not appendix:
            main_i += 1
        label = eyebrow.split("/")[-1].strip().capitalize().replace(" ev ", " EV ").replace("Calibrated ev", "Calibrated EV") if "/" in eyebrow else "Title"
        rows.append((i, main_i if not appendix else None, label, title, note, appendix))
    return rows


def qa_bank():
    md = (ROOT / "PRESENTER_NOTES.md").read_text(encoding="utf-8")
    part = md.split("## Q&A bank", 1)[1]
    return re.findall(r"\*\*\d+\. (.+?)\*\*\n\n(.+?)\n", part)


def speaker_table():
    md = (ROOT / "PRESENTER_NOTES.md").read_text(encoding="utf-8")
    return [l for l in md.splitlines() if re.match(r"\| \d-\d \|", l)]


# ============================================================================ sections
def s_tldr():
    return f"""
<p>A retailer can email only {pct(q)} of its customers. We tested seven ways to pick them, using a real experiment where emails were sent at random.</p>
<div class="cards">
<div class="card"><div class="k">Uplift models vs RFM, visits</div><div class="v">{spp(dx_rfm['visit_diff'])}</div><div class="n">X-learner minus RFM {ci_pp(dx_rfm['visit_ci'])}. Clear win.</div></div>
<div class="card orange"><div class="k">Uplift model vs one-line rule</div><div class="v">{spp(dx_rule['visit_diff'])}</div><div class="n">X-learner minus women's rule {ci_pp(dx_rule['visit_ci'])}. No clear difference.</div></div>
<div class="card"><div class="k">Best on spend</div><div class="v">RFM {usd(rfm['spend_lift'])}</div><div class="n">per listed customer {ci_usd(rfm['spend_ci'])}. Wide interval.</div></div>
<div class="card orange"><div class="k">Break-even cost per email</div><div class="v">{usd(be['rfm'][m]['est'])}</div><div class="n">RFM, assumed {pct(econ['default_margin'], 0)} margin. v1 assumed $5.</div></div>
</div>
<h3>Five things to remember</h3>
<ol>
<li><b>Uplift beats RFM on visits.</b> Ranking by past spend gives about the same extra visits as picking at random.</li>
<li><b>A one-line rule matches the models.</b> "Past women's buyers first, then by past spend" is as good as the T-learner and X-learner. The models largely rediscover this rule.</li>
<li><b>RFM leads on spend, but it is uncertain.</b> Spend is very noisy because {pct(o['share_zero_spend'])} of customers spend nothing.</li>
<li><b>v1's "X-learner wins" came from one lucky split.</b> On {sp['n_other_seeds']} other splits the same pipeline did worse.</li>
<li><b>With two emails, the email choice matters as much as targeting.</b> The men's email to random customers did about as well as the targeted women's list.</li>
</ol>
<h3>How to read this page</h3>
<p>Badges show where each piece comes from:</p>
<ul class="legend">
<li>{NEW} Added in v2, during this upgrade.</li>
<li>{V1B} Already in the repo before v2. This page only describes it.</li>
<li>{CHG} Existed in v1 and was modified in v2.</li>
</ul>
<p>Tags show what kind of statement it is: {FACT} a design fact about the data, {RES} produced by our code, {ASM} a choice we made that is not in the data, {SPEC} our interpretation.</p>
<p>A difference marked <span class="pill yes">clear</span> has a 95% interval that does not include zero. <span class="pill no">not clear</span> means the data cannot tell the two apart.</p>"""


def s_brief():
    rows = [
        td("1. Establish the decision", "Organisation, opportunities, K, what good looks like, a ranking",
           "Retailer, customers, cap q, extra visits (primary) and spend (secondary). Seven rankings.", "Slide 1, Section 3"),
        td("2. Dataset and formulation", "Real public data, what a row is, why this method",
           "Hillstrom 2008 RCT. One row = one customer. Uplift fits because the email effect, not response, is what the cap should buy.", "Slides 2 to 3, Sections 4 to 5"),
        td("3. Show whether it works", "Evidence not used to fit, meaningful baseline, what it can and cannot show, decision-time data",
           "Cross-fitting, RFM and two simple rules as baselines, paired intervals, eight pre-email features only, limits listed.", "Slides 4, 5, 8, Sections 6, 7, 10, 13"),
        td("4. Compare two approaches", "Two ways to choose K, how the shortlists differ and why",
           "X-learner vs women's rule vs RFM. Profiles, Jaccard overlap, visits vs spend trade-off.", "Slides 5 to 6, Sections 7 to 8"),
        td("Ground rule: public data, documented", "", "Source URL and MD5 in README and on this page.", "Sections 4, 16"),
        td("Ground rule: no invented ground truth", "", "Outcomes are observed in a randomised experiment. Nothing is labelled by hand or by AI.", "Section 4"),
        td("Ground rule: script reproduces every number", "", "run_all.py plus verify_numbers.py, which traces every slide number to results.json.", "Sections 17 to 18"),
        td("Guiding Q1: is the outcome what the firm values?", "", "Visits are a proxy. Spend is closer but noisy. Profit needs an assumed margin.", "Sections 3, 8, 13"),
        td("Guiding Q2: could a simple rule do as well?", "", "Yes. This is our main finding.", "Section 7"),
        td("Guiding Q3: what was known at decision time?", "", "Eight pre-email fields only. One 2008 campaign, so no test over time.", "Sections 4, 13"),
        td("Guiding Q4: where does it look fine but not help?", "", "Models beat RFM but not the rule. Spend wins are not established. Results may not transfer to other channels.", "Sections 7, 8, 13"),
    ]
    return f"""<p>How v2 answers each requirement of <code>Project_Brief.md</code>.</p>
{table(["Requirement", "What it asks", "How we meet it", "Where"], rows)}"""


def s_problem():
    return f"""
<p>{FACT} The course brief: an organisation has more opportunities than it can pursue. Which ones should it choose, and how do you show the choice is good?</p>
<p>Our setting: an apparel retailer sends a <b>women's-merchandise email</b>. Its contact policy allows emailing at most <b>q = {pct(q)}</b> of customers in one campaign.
That is {n0(q * d['source_rows'])} of {n0(d['source_rows'])}, the number in the dataset author's own challenge question ("the best 10,000 customers"). {ASM}</p>
{table(["Brief term", "Our project"], [
    td("Organisation", "An online apparel retailer"),
    td("Opportunities", "Customers who could receive the email"),
    td("Limit K", f"q = {pct(q)} of customers. In our evaluation sample that is {n0(sel_n)} of {n0(d['two_arm_n'])}."),
    td("Good decision", "Maximise extra website visits caused by the email (primary). Extra spend is secondary."),
    td("Ranking", "Each policy scores customers. The top q get the email."),
])}
<h3>Response vs uplift, with an example</h3>
<p>Imagine two customers:</p>
{table(["Customer", "Visits if emailed", "Visits if not emailed", "Effect of the email"], [
    td("A loyal regular", "90%", "85%", "+5 pp"),
    td("B occasional buyer", "40%", "20%", "+20 pp"),
])}
<p>A <b>response model</b> ranks A first because A is more likely to visit. An <b>uplift model</b> ranks B first because the email changes B's behaviour more.
With a limited number of emails, B is the better use of one. (Illustrative numbers, not from the data.)</p>
<h3>What changed in the framing {CHG}</h3>
<p>v1 framed the decision as "contact 1,500 of 12,808 at an assumed $5 per contact". Two problems:</p>
<ul><li>No list earned anywhere near $5 per contact, so at that cost the best list size is zero.</li>
<li>The experiment tested an email, not a $5 catalog. The $5 was not measured anywhere.</li></ul>
<p>v2 uses a contact cap instead and reports break-even cost per email under an explicit margin assumption. The old setting is still reported for continuity.</p>"""


def s_data():
    shares = T2["arm_shares"] if T2 else None
    arm_rows = []
    return f"""
<p>{FACT} {V1B} Kevin Hillstrom, <i>MineThatData E-Mail Analytics and Data Mining Challenge</i>, 2008. Public.
{n0(d['source_rows'])} customers who bought in the past 12 months. Each was assigned <b>at random</b> to one of three groups (arms). Outcomes were recorded for the next two weeks.</p>
{table(["Field", "Meaning", "Used as"], [
    td("recency", "Months since last purchase", "Feature"),
    td("history", "Dollars spent in the past 12 months", "Feature"),
    td("history_segment", "Spend tier of history", "Feature"),
    td("mens", "Bought men's merchandise in past year (1/0)", "Feature"),
    td("womens", "Bought women's merchandise in past year (1/0)", "Feature"),
    td("newbie", "New customer in past 12 months (1/0)", "Feature"),
    td("zip_code", "Urban, Suburban or Rural", "Feature"),
    td("channel", "Phone, Web or Multichannel", "Feature"),
    td("segment", "No E-Mail, Mens E-Mail or Womens E-Mail (the random arm)", "Treatment"),
    td("visit", "Visited website in the two weeks (1/0)", "Outcome (primary)"),
    td("conversion", "Purchased in the two weeks (1/0)", "Not used for ranking"),
    td("spend", "Dollars spent in the two weeks", "Outcome (secondary)"),
])}
<p>All eight features describe the customer <b>before</b> the email. Outcomes are never used as features.</p>
<h3>The three arms, raw data {RES}</h3>
{table(["Arm", "Share of customers", "Visit rate", "Spend per customer"],
    [td("No E-Mail", pct(shares['none']) if shares else "", pct(o['control_visit_rate']), usd(o['control_spend'])),
     td("Womens E-Mail", pct(shares['womens']) if shares else "", pct(o['treated_visit_rate']), usd(o['treated_spend'])),
     td("Mens E-Mail", pct(shares['mens']) if shares else "", "see section 9", "see section 9")])}
<p>Main analysis uses the women's email and no-email arms: <b>{n0(d['two_arm_n'])}</b> customers ({n0(d['treated_n'])} emailed, {n0(d['control_n'])} not).</p>
<div class="cards">
<div class="card"><div class="k">Visit lift, everyone</div><div class="v">{spp(o['visit_lift'], 2)}</div><div class="n">{pct(o['treated_visit_rate'])} vs {pct(o['control_visit_rate'])}</div></div>
<div class="card"><div class="k">Spend lift, everyone</div><div class="v">{susd(o['spend_lift'])}</div><div class="n">per customer</div></div>
<div class="card orange"><div class="k">Spent nothing</div><div class="v">{pct(o['share_zero_spend'])}</div><div class="n">Largest single spend {usd(o['max_spend'], 0)}</div></div>
<div class="card"><div class="k">Visits per purchase</div><div class="v">about {o['visits_per_conversion']:.0f}</div><div class="n">Visits are far more common, so easier to learn from</div></div>
</div>
<h3>Why a random experiment lets us score any list</h3>
<p>We never see one person both emailed and not emailed. But the email was random. So inside <b>any</b> list chosen using only pre-email fields,
about half the people were emailed and half were not, by chance. The two halves are alike in every other way.
So: <b>visit rate of the emailed half minus visit rate of the not-emailed half = the effect of the email on that list.</b>
This is how we score a list without inventing any ground truth.</p>
<h3>Balance check {V1B}</h3>
<p>{RES} If randomisation worked, the arms should look alike before the email. Standardised mean difference (SMD) below 0.10 is the usual threshold.
All {d['balance']['fields_under_010']} of {d['balance']['fields']} fields pass. Largest: {d['balance']['max_abs_smd']:.3f}.</p>
{fig('balance.png', 'Largest standardised difference per field between emailed and not-emailed customers', V1B + ' ')}"""


def s_policies():
    rows = [
        (V1B, "Random", "Floor", "Pick at random (seeded).", "Anything useful must beat this."),
        (V1B, "RFM (history)", "Simple rule", "Highest past 12-month spend first.", "The classic marketing baseline."),
        (NEW, "Rule: women's buyers", "Simple rule", "Past women's buyers first. Random order within.", "Tests if the buyer flag alone does the work."),
        (NEW, "Rule: women's buyers by history", "Simple rule", "Past women's buyers first, then by past spend.", "Our main simple rule. Deterministic."),
        (NEW, "Response model", "Model", "HGB predicting visit, trained on emailed customers only.", "Shows the response-vs-uplift gap."),
        (NEW, "T-learner", "Uplift model", "Two HGB visit models, one per arm. Score = emailed prediction minus not-emailed prediction.", "Simplest uplift model."),
        (V1B, "X-learner", "Uplift model", "The team's v1 model, kept exactly. Details below.", "The v1 headline model."),
        (CHG, "Calibrated EV", "v1 model", "Calibrated P(visit if emailed) x log(1 + past spend).", "Kept from v1, moved to the appendix."),
    ]
    trs = [f"<tr><td>{b}</td><td><b>{n}</b></td><td>{k}</td><td>{h}</td><td>{w}</td></tr>" for b, n, k, h, w in rows]
    return f"""
<p>Every policy produces a score per customer. The top q by score get the email. All use the same eight features.</p>
{table(["", "Policy", "Type", "How it scores", "Why it is here"], trs)}
<h3>The model settings {V1B}</h3>
<p>All models use scikit-learn's <code>HistGradientBoosting</code> (HGB), a tree-boosting model, with the v1 settings:</p>
{table(["Model", "Iterations", "Max leaves", "Learning rate", "L2 penalty"], [
    td("Classifier (visit models)", "120", "15", "0.07", "1.0"),
    td("Regressor (X-learner effect models)", "100", "10", "0.05", "2.0"),
])}
<p><b>Nothing was tuned.</b> Tuning on the same data we evaluate on would make the models look better than they are.</p>
{details("How the X-learner works, step by step " + V1B, '''
<ol>
<li>Fit a visit model on emailed customers, m1(x), and one on not-emailed customers, m0(x). Both are isotonic-calibrated with 5 internal folds.</li>
<li>For each emailed customer, estimate their personal effect as: actual visit minus m0(x). This fills in "what if not emailed" with the other arm's model.</li>
<li>For each not-emailed customer: m1(x) minus actual visit.</li>
<li>Fit a regressor to each set of personal effects: tau1(x) and tau0(x).</li>
<li>Blend: score = e x tau0(x) + (1 minus e) x tau1(x), where e is the share emailed (about one half).</li>
</ol>
<p>The T-learner skips steps 2 to 5 and uses m1(x) minus m0(x) directly.</p>''')}
{details("Why add the women's-buyer rules? " + NEW, f'''
<p>The email is a women's-merchandise email. Past women's buyers are the obvious target. In v1, the X-learner's list was almost entirely women's buyers.
If a one-line rule does as well as the model, the model adds little. The brief asks exactly this ("could a simple rule achieve much of your result?").</p>
<p>{RES} In v2's lists, {pct(comp['x_learner']['share_womens_buyers'])} of the X-learner list and {pct(comp['t_learner']['share_womens_buyers'])} of the T-learner list are past women's buyers.</p>''')}"""


def s_method():
    return f"""
<h3>The evaluation, step by step {NEW}</h3>
<ol class="steps">
<li>Split the {n0(d['two_arm_n'])} customers into {des['folds']} equal folds. The split keeps the mix of emailed/not and visited/not the same in every fold (stratified).</li>
<li>For each fold: train every model on the other {des['folds'] - 1} folds, then score this fold. Every customer gets a score from models that never saw them.</li>
<li>Inside each fold, rank customers and take the top {pct(q)}. Combine the five lists: {n0(sel_n)} customers.</li>
<li>Inside the combined list: visit rate of emailed minus visit rate of not emailed = <b>visit lift</b>. Same for spend.</li>
<li>Repeat steps 1 to 4 with {reps} different random fold splits (fold seeds {des['fold_seeds'][0]} to {des['fold_seeds'][-1]}). Report the mean and SD.</li>
<li>For the canonical split (seed {des['canonical_seed']}): draw {n0(des['bootstrap_reps'])} bootstrap samples. Each resamples customers with replacement inside each arm, keeping the lists fixed. The 2.5th and 97.5th percentiles give the 95% interval.</li>
<li>Paired differences: on each bootstrap sample, compute policy A's lift minus policy B's lift. The interval of those differences says whether A really beats B.</li>
</ol>
<h3>Worked example: X-learner at the cap {RES}</h3>
{table(["", "Emailed", "Not emailed", "Difference"], [
    td("Customers in the list", n0(x['treated_n']), n0(x['control_n']), ""),
    td("Visit rate", pct(x['treated_visit_rate']), pct(x['control_visit_rate']), f"<b>{spp(x['visit_lift'])}</b>"),
    td("Spend per customer", usd(x['treated_spend']), usd(x['control_spend']), f"<b>{susd(x['spend_lift'])}</b>"),
])}
<p>Same calculation for RFM: {pct(rfm['treated_visit_rate'])} vs {pct(rfm['control_visit_rate'])}, lift {spp(rfm['visit_lift'])}.
For the women's rule: {pct(rule['treated_visit_rate'])} vs {pct(rule['control_visit_rate'])}, lift {spp(rule['visit_lift'])}.</p>
<h3>Formulas</h3>
{table(["Quantity", "Formula"], [
    td("Lift in a list S", "mean(outcome | S, emailed) minus mean(outcome | S, not emailed)"),
    td("95% interval", "2.5th to 97.5th percentile of the lift over bootstrap samples"),
    td("Paired difference A vs B", "On each bootstrap sample: lift(A) minus lift(B). Interval from those values."),
    td("Break-even cost per email", "margin x spend lift"),
    td("Sample size multiplier", "(2 x SE of paired difference / observed difference) squared"),
    td("Jaccard overlap of lists A and B", "customers in both / customers in either"),
    td("SMD", "(mean emailed minus mean not emailed) / pooled SD"),
])}
<h3>Design decisions and why {NEW}</h3>
{table(["Decision", "Why"], [
    td("Cap q = 10,000 / 64,000", "The dataset author's own question. A real, external number, not tuned."),
    td("Visits primary, spend secondary", "Visits are common enough to measure differences. Spend is almost always zero, so it is too noisy to rank policies."),
    td("Cross-fitting, not one split", "Uses all customers for evaluation. One split left only about 750 per arm per list and was very luck-dependent."),
    td("Select top q inside each fold", "Scores from different fold models may sit on different scales. Ranking within fold avoids mixing them."),
    td("Stratify folds on (treatment, visit)", "Keeps folds comparable. Visit is never a feature and never used to rank."),
    td(f"{reps} fold seeds", "Shows how much results move when models are retrained on different data."),
    td("Bootstrap inside each arm, lists fixed", "Mirrors the experiment's design. Same draws for all policies make comparisons paired and sharper."),
    td("Seeded tie-breaks", "Many customers share the same score (for example the rules). A random but seeded tie-break is fair and reproducible."),
    td("No tuning", "Avoids fitting the method to the evaluation data."),
    td("Keep the v1 X-learner exactly", "So v2 can reproduce v1 and differences come only from the evaluation."),
    td("Margin 50%, with 30% and 60%", "Margin is not in the data. A round central value plus a sensitivity range."),
])}
<h3>What the intervals cover, and what they do not</h3>
<ul>
<li>The bootstrap interval covers <b>outcome noise</b> for the fixed lists: which customers happened to be in which arm.</li>
<li>It does <b>not</b> cover <b>model noise</b>: lists change when models are retrained on different folds. The SD across the {reps} fold seeds shows that part.</li>
<li>Both are reported side by side in the results table.</li>
</ul>"""


def s_results():
    rows = []
    for p in ORDER:
        a = AT[p]
        cls = ' class="hl"' if p in ("rule_womens_history", "x_learner") else ""
        rows.append(f"<tr{cls}>" + td(esc(POL[p]), n0(a['treated_n']), n0(a['control_n']),
                                      pct(a['treated_visit_rate']), pct(a['control_visit_rate']),
                                      f"<b>{spp(a['visit_lift'])}</b>", ci_pp(a['visit_ci']),
                                      f"{pp(a['repeat_visit_mean'])} ± {pp(a['repeat_visit_sd'])}") + "</tr>")
    srows = []
    for p in ORDER:
        a = AT[p]
        srows.append(td(esc(POL[p]), usd(a['treated_spend']), usd(a['control_spend']), f"<b>{susd(a['spend_lift'])}</b>",
                        ci_usd(a['spend_ci']), f"{usd(a['repeat_spend_mean'])} ± {usd(a['repeat_spend_sd'])}"))
    reprows = []
    for p in ORDER:
        vals = AT[p]["repeat_visit_values"]
        reprows.append(td(esc(POL[p]), *[pp(v) for v in vals]))
    diff_rows = []
    for ref, rname in [("vs_rfm", "RFM"), ("vs_rule_womens_history", "women's rule by history")]:
        for p, dd in CF["diffs"][ref].items():
            diff_rows.append(td(f"{esc(POL[p])} minus {rname}", f"{spp(dd['visit_diff'])} {ci_pp(dd['visit_ci'])}", verdict(dd['visit_ci']),
                                pct(dd['visit_share_draws_positive'], 0),
                                f"{susd(dd['spend_diff'])} {ci_usd(dd['spend_ci'])}", verdict(dd['spend_ci'])))
    return f"""
<p>{RES} Canonical fold seed {des['canonical_seed']}. Each policy picks {n0(sel_n)} customers.</p>
<h3>Visits (primary) {NEW}</h3>
{table(["Policy", "Emailed in list", "Not emailed", "Visit rate emailed", "Visit rate not", "Visit lift", "95% CI", f"Mean ± SD over {reps} seeds"], rows)}
<h3>Spend (secondary) {NEW}</h3>
{table(["Policy", "Spend emailed", "Spend not", "Spend lift", "95% CI", f"Mean ± SD over {reps} seeds"], srows)}
<div class="callout"><b>Reading the tables.</b>
<ul>
<li>RFM gets {spp(rfm['visit_lift'])} visits, no better than random ({spp(rnd['visit_lift'])}).</li>
<li>Women's rule {spp(rule['visit_lift'])}, X-learner {spp(x['visit_lift'])}, T-learner {spp(t['visit_lift'])}. Across {reps} seeds they average {pp(rule['repeat_visit_mean'])}, {pp(x['repeat_visit_mean'])} and {pp(t['repeat_visit_mean'])}. A tie.</li>
<li>The plain women's rule (random order within) has a high single-seed value but SD {pp(AT['rule_womens']['repeat_visit_sd'])}, because its order is random. That is why the history version is the main rule.</li>
<li>On spend, RFM is highest ({usd(rfm['spend_lift'])}). The T-learner and response model are close to zero.</li>
</ul></div>
{details("Visit lift for every fold seed", table(["Policy"] + [f"Seed {s}" for s in des['fold_seeds']], reprows))}
<h3>Are the differences real? Paired comparisons {NEW}</h3>
<p>"Share of draws above 0" = in what share of bootstrap samples the first policy beat the second.</p>
{table(["Comparison", "Visit difference [95% CI]", "", "Share of draws above 0", "Spend difference [95% CI]", ""], diff_rows)}
<h3>How many customers would settle "model vs rule"? {NEW}</h3>
{table(["Model", "Visit gap vs rule", "SE of gap", "z", "Customers needed (multiple of now)", "Approx. customers"],
       [td(esc(POL[p]), spp(v['visit_diff']), f"{pp(v['visit_se'], 2)} pp", f"{v['z']:.2f}", f"{v['multiplier_for_2se']:.1f} x", n0(v['customers_needed_two_arm']))
        for p, v in ss['by_model'].items()])}
<p>{ASM} This assumes the observed gap is the true gap. A negative gap means the model is below the rule. The point: with this data, model and rule cannot be told apart.</p>
<h3>Qini curves {CHG}</h3>
<p>Rank everyone by score. Walk down the ranking and add up extra visits. A better ranking climbs faster at the start. v1 had a Qini plot on one split. v2 is cross-fitted, adds the new policies and marks the cap.</p>
{fig('qini_v2.png', 'Qini curves. Dotted line = the cap', CHG + ' ')}
{table(["Policy", "Qini value at the cap (extra visits)"], [td(esc(POL[p]), f"{v:.0f}") for p, v in CF['qini_at_cap'].items()])}
<p>{FACT} {pr['all_customers']['womens_buyer_pct']:.0f}% of customers are past women's buyers. Beyond that share, the rule runs out of women's buyers and its curve flattens.</p>"""


def s_tradeoff():
    prow = []
    lab = dict(POL, all_customers="All customers")
    for p in ["all_customers"] + ORDER:
        v = pr[p]
        prow.append(td(esc(lab[p]), usd(v['history_mean'], 0), f"{v['recency_mean']:.1f}", f"{v['womens_buyer_pct']:.1f}%",
                       f"{v['mens_buyer_pct']:.0f}%", f"{v['both_buyer_pct']:.0f}%", f"{v['newbie_pct']:.0f}%",
                       f"{v['web_pct']:.0f}%", f"{v['phone_pct']:.0f}%", f"{v['multichannel_pct']:.0f}%"))
    jrows = [td(f"<b>{SHORT[a]}</b>", *[f"{jac[a][b]:.2f}" for b in ORDER]) for a in ORDER]
    berows = []
    for p in ORDER:
        cells = [usd(be[p][str(mg)]['est']) for mg in econ['margins']]
        b = be[p][m]
        berows.append(td(esc(POL[p]), *cells, ci_usd((b['lo'], b['hi']))))
    return f"""
<p>The brief asks how the shortlists differ and why. Here the answer is clear: different policies pick very different customers.</p>
{fig('tradeoff_visit_vs_spend.png', 'Visit lift vs spend lift per policy, with 95% intervals', NEW + ' ')}
<h3>Who is on each list {CHG}</h3>
<p>v1 showed four profile columns for three policies. v2 shows all policies and more fields.</p>
{table(["List", "Past spend", "Months since purchase", "Women's buyers", "Men's buyers", "Both", "New customers", "Web", "Phone", "Multi-channel"], prow)}
<h3>Why the lists differ {SPEC}</h3>
<ul>
<li><b>RFM</b> picks the biggest past spenders ({usd(pr['rfm']['history_mean'], 0)} on average), many of whom buy both categories and use several channels. They spend more when emailed, but they would often visit anyway.</li>
<li><b>The rule and uplift models</b> pick women's buyers. A women's email changes their visiting the most.</li>
<li><b>The X-learner</b> picks lower past spenders ({usd(pr['x_learner']['history_mean'], 0)}) who are almost all women's buyers.</li>
</ul>
<h3>Overlap between lists (Jaccard, 1 = identical) {CHG}</h3>
<p>v1 reported one overlap (Calibrated EV vs X-learner). v2 reports every pair.</p>
{table([""] + [SHORT[p] for p in ORDER], jrows, "small")}
<h3>Money: break-even cost per email {NEW}</h3>
<p>{ASM} Spend is revenue, not profit. To get profit we need the margin (share of revenue left after product cost). It is not in the data.
Break-even cost = margin x spend lift. If one email costs more than this, sending it loses money.</p>
{table(["Policy"] + [f"Margin {pct(mg, 0)}" for mg in econ['margins']] + [f"95% CI at {pct(econ['default_margin'], 0)}"], berows)}
<p>Emails usually cost cents, so these can be worthwhile. But v1's $5 per contact is far above every value here, which is why every v1 list "lost money".</p>"""


def s_two_email():
    if not T2:
        return "<p>Not run. Run without <code>--skip-tier2</code>.</p>"
    P = T2["policies"]
    order = ["uplift_mens", "uplift_best_email", "rule_buyer_category", "uplift_womens", "random_mens", "random_womens"]
    rows = [td(esc(P[k]['label']), f"{spp(P[k]['visit'])}", ci_pp(P[k]['visit_ci']), usd(P[k]['spend']), ci_usd(P[k]['spend_ci']),
               pct(P[k]['share_sent_mens'], 0)) for k in order]
    drows = []
    names = {"vs_uplift_womens": "targeted women's list", "vs_rule_buyer_category": "buyer-category rule", "vs_random_mens": "random men's email"}
    for ref, block in T2["diffs"].items():
        for p, dd in block.items():
            drows.append(td(f"{esc(P[p]['label'])} minus {names[ref]}", f"{spp(dd['visit_diff'])} {ci_pp(dd['visit_ci'])}", verdict(dd['visit_ci']),
                            f"{susd(dd['spend_diff'])} {ci_usd(dd['spend_ci'])}", verdict(dd['spend_ci'])))
    dv = T2["diffs"]["vs_uplift_womens"]
    return f"""
<p><b>Question:</b> if the retailer could send <b>either</b> email to the same {pct(T2['q'])} of customers, which email, and to whom?
Uses all {n0(T2['n'])} customers and all three arms.</p>
<h3>How it works</h3>
<ol class="steps">
<li>Cross-fit one visit model per arm (no email, women's, men's). Fold seed {T2['fold_seed']}.</li>
<li>Each policy decides, per customer: men's email, women's email or nothing. It contacts the top {pct(T2['q'])} in each fold.</li>
<li>Score each policy by <b>inverse-probability weighting (IPW)</b>: keep customers whose real random arm matches what the policy would send them. Weight each by 1 / (share of that arm). Normalise.</li>
<li>Subtract the no-email result and divide by the share contacted. Result: extra visits and spend per contacted customer.</li>
<li>Bootstrap {n0(des['bootstrap_reps'])} times, stratified by arm, for intervals and paired differences.</li>
</ol>
{table(["Policy", "Extra visits", "95% CI", "Extra spend", "95% CI", "Share sent men's email"], rows)}
{fig('two_email.png', 'Two-email decision on all customers, with 95% intervals', NEW + ' ')}
<h3>Paired differences</h3>
{table(["Comparison", "Visits [95% CI]", "", "Spend [95% CI]", ""], drows)}
<div class="callout"><b>What it means.</b> The men's email to a <i>random</i> list ({spp(P['random_mens']['visit'])}) is close to the <i>targeted</i> women's list
({spp(P['uplift_womens']['visit'])}). The difference is {spp(dv['random_mens']['visit_diff'])} {ci_pp(dv['random_mens']['visit_ci'])}.
So which email you send matters about as much as who gets it. The uplift models prefer the men's email for {pct(T2['share_customers_men_better'], 0)} of customers.
Among the good policies, no gap is clear. Caution: one fold seed only, and this is an extension, not the main decision.</div>
<p>{RES} The raw data agrees: in the men's arm the visit rate is higher than in the women's arm. You can check this with the command in section 18.</p>"""


def s_v1_wrong():
    rows = []
    for p in ORDER:
        a, s = lg["policies"][p], sp["summary"][p]
        rows.append(td(esc(POL[p]), spp(a['visit_lift']), usd(a['spend_lift']), f"{pp(s['visit_mean'])} pp",
                       f"{pp(s['visit_min'])} to {pp(s['visit_max'])}", usd(s['spend_mean'])))
    bv, bs, bs1 = sp["best_visit_counts"], sp["best_spend_counts"], sp["best_spend_counts_v1_policies"]
    return f"""
<p>v1 used <b>one</b> 70/30 split (seed 42) and kept {n0(lg['test_n'])} customers for testing. Each list had {n0(lg['k'])} customers, about half emailed.
It found the X-learner best on visits. We reran the exact v1 pipeline on {sp['n_other_seeds']} other split seeds {NEW}.</p>
{table(["Policy", "Seed 42 visit lift", "Seed 42 spend lift", f"Mean visit over {sp['n_other_seeds']} other seeds", "Range", "Mean spend"], rows)}
{fig('split_sensitivity.png', 'Visit lift of the v1 pipeline on many splits. Circle = v1 split (seed 42)', NEW + ' ')}
<ul>
<li>{RES} Seed 42 was rank <b>{sp['seed42_x_learner_rank']} of {sp['n_other_seeds'] + 1}</b> for the X-learner: its luckiest split.</li>
<li>The X-learner beat RFM on visits in {sp['x_beats_rfm_visit_count']} of {sp['n_other_seeds']} other splits, and beat the women's rule in {sp['x_beats_rule_visit_count']} of {sp['n_other_seeds']}.</li>
<li>Among v1's four policies, RFM had the highest spend lift in {bs1['rfm']} of {sp['n_other_seeds']} splits.</li>
<li>Note: on seed 42 the women's rule by history scored {spp(lg['policies']['rule_womens_history']['visit_lift'])}, above the X-learner. v1 did not test it.</li>
</ul>
{details("Which policy came first in each split", table(["Policy", "Best on visits (splits)", "Best on spend (splits)"],
        [td(esc(POL[p]), bv[p], bs[p]) for p in bv]))}
<h3>v2 reproduces v1 exactly {NEW}</h3>
<p>{RES} When run the v1 way (seed 42, top 1,500): X-learner visit lift {lg['reproduces_v1']['x_learner_visit_lift']:.4f} (v1: {lg['reproduces_v1']['v1_x_learner_visit_lift']:.4f}),
RFM spend lift {lg['reproduces_v1']['rfm_spend_lift']:.4f} (v1: {lg['reproduces_v1']['v1_rfm_spend_lift']:.4f}). Match: <b>{'yes' if lg['reproduces_v1']['match'] else 'no'}</b>.
So every difference between v1 and v2 comes from the evaluation, not from changed models.</p>"""


def s_v1_original():
    lk = {e["method"]: e for e in V1["shortlists"]}
    rows = [td(esc(k), spp(e['visit_lift'], 2), usd(e['spend_lift_per_customer']), ci_usd((e['spend_ci_low'], e['spend_ci_high'])),
               usd(e['net_contribution'], 0)) for k, e in lk.items()]
    return f"""
<p>{V1B} For comparison, here is what the original team version reported. Read from the untouched <code>outputs/results.json</code>.</p>
{table(["v1 policy", "Visit lift", "Spend lift", "95% CI (spend)", "Net at $5 per contact"], rows)}
<p>v1 setup: one split, seed {V1['design']['seed']}, K = {n0(V1['design']['k'])} of {n0(V1['data']['test_n'])}, assumed cost ${V1['design']['unit_cost']:.0f} per contact.
v1 calibration: Brier {V1['calibration']['brier_uncalibrated']:.5f} raw vs {V1['calibration']['brier_isotonic']:.5f} isotonic.
Overlap of Calibrated EV and X-learner lists: Jaccard {V1['overlap']['jaccard']:.2f}.</p>
<div class="grid2">
{img(ROOT / 'outputs' / 'qini.png', 'v1 Qini plot (single split)', V1B + ' ')}
{img(ROOT / 'outputs' / 'calibration.png', 'v1 calibration plot (single split)', V1B + ' ')}
</div>
<h3>What v1 got right and what it got wrong</h3>
{table(["", "v1"], [
    td('<span class="pill yes">kept</span>', "Good dataset choice. Randomised experiment, honest about email vs catalog. X-learner implementation. Balance check. Clear explainer."),
    td('<span class="pill no">fixed</span>', "$5 cost made the best list size zero. Trained on visits, concluded on spend. One lucky split. No simple rule baseline. Calibration claim mixed calibration with averaging."),
])}"""


def s_robust():
    qg = cv["q_grid"]
    pols = ["random", "rfm", "rule_womens_history", "response", "t_learner", "x_learner"]
    rows = [td(f"{pct(qq, 0)}", *[pp(cv[p]['visit'][i]) for p in pols]) for i, qq in enumerate(qg)]
    srows = [td(f"{pct(qq, 0)}", *[usd(cv[p]['spend'][i]) for p in pols]) for i, qq in enumerate(qg)]
    oc = CF["old_cap"]
    orows = [td(esc(POL[p]), spp(oc[p]['visit_lift']), ci_pp(oc[p]['visit_ci']), f"{pp(oc[p]['repeat_visit_mean'])} pp",
                usd(oc[p]['spend_lift']), ci_usd(oc[p]['spend_ci'])) for p in ORDER]
    cal = CF["calibration"]
    return f"""
<h3>Other caps {NEW}</h3>
<p>Same evaluation at caps from {pct(qg[0], 0)} to {pct(qg[-1], 0)}. Bands are 95% bootstrap intervals for RFM, the rule and the X-learner.</p>
{fig('uplift_at_q.png', 'Visit and spend lift at each cap', NEW + ' ')}
{details("Visit lift (pp) at each cap", table(["Cap"] + [SHORT[p] for p in pols], rows, "small"))}
{details("Spend lift at each cap", table(["Cap"] + [SHORT[p] for p in pols], srows, "small"))}
<p>{RES} RFM is at or below random on visits at {len(cv['rfm_at_or_below_random_visit'])} of {len(qg)} caps.</p>
<h3>The old v1 cap, evaluated the v2 way {NEW}</h3>
<p>Cap {pct(des['legacy_q'])} ({n0(des['legacy_k'])} of {n0(des['legacy_test_n'])}), cross-fitted on all customers: {n0(des['selected_n_at_old_cap'])} selected.</p>
{table(["Policy", "Visit lift", "95% CI", f"Mean over {reps} seeds", "Spend lift", "95% CI"], orows)}
<h3>Calibration {CHG}</h3>
<p>Calibration adjusts predicted probabilities to match observed rates. It is a monotone map, so it <b>cannot change the order</b> of one model's scores.
It does not change which customers a single model picks.</p>
{table(["Setting", "Single model Brier", "Isotonic Brier"], [
    td("v1 split (seed 42)", f"{lg['calibration']['brier_uncalibrated']:.5f}", f"{lg['calibration']['brier_isotonic']:.5f}"),
    td("v2 cross-fitted", f"{cal['brier_single_model']:.5f}", f"{cal['brier_isotonic_5model']:.5f}"),
])}
<p>Lower is better. Differences are tiny and change sign. Also, the isotonic version averages five models, so it mixes calibration with averaging.</p>
{fig('calibration_v2.png', 'Calibration of predicted visit probability, emailed customers, out of fold', CHG + ' ')}
<h3>How much do features explain? {NEW}</h3>
<p>{RES} Out of fold, the arm visit models explain {pct(CF['r2_visit_out_of_fold'])} of the variation in visits
(emailed arm {pct(CF['r2_visit_by_arm']['treated'])}, not-emailed arm {pct(CF['r2_visit_by_arm']['control'])}). Visits are mostly unpredictable from these eight fields.
That limits what any model can do, and is why regression adjustment (Arbour et al. 2026) would add little.</p>"""


def s_limits():
    return f"""
<ul class="limits">
<li>{RES} <b>Model vs rule is unresolved.</b> To separate them we would need about {ss['by_model']['x_learner']['multiplier_for_2se']:.0f} times more customers for the X-learner, {ss['by_model']['t_learner']['multiplier_for_2se']:.0f} times for the T-learner.</li>
<li>{FACT} <b>No test over time.</b> One campaign from 2008, a two-week window. We cannot check if rankings hold for the next campaign.</li>
<li>{ASM} <b>Spend is not profit.</b> Margin, returns and email cost are not in the data.</li>
<li>{FACT} <b>Email, not catalog.</b> Costlier channels or offers may behave differently.</li>
<li>{RES} <b>Little signal.</b> Features explain {pct(CF['r2_visit_out_of_fold'])} of visit variation.</li>
<li>{FACT} <b>Two weeks only.</b> No long-term value, repeat purchases or unsubscribes.</li>
<li>{RES} <b>Intervals do not include model noise.</b> Shown separately as SD across fold seeds.</li>
<li>{RES} <b>Two-email results use one fold seed.</b></li>
<li>{SPEC} <b>Next step.</b> A larger random pilot of the women's rule vs the best model, with a no-email holdout and a margin field.</li>
</ul>"""


def s_provenance():
    rows = [
        (V1B, "data/hillstrom.csv", "Raw data. Unchanged. v2 adds an MD5 check."),
        (V1B, "Women's vs no-email arms, 8 features", "Same population and features as v1."),
        (V1B, "HGB settings, model seed 42", "Copied exactly."),
        (V1B, "Random, RFM, X-learner", "Same definitions. X-learner code path identical."),
        (CHG, "Calibrated EV", "Same definition. Moved to the appendix."),
        (V1B, "Covariate balance (SMD) table and plot", "Kept. Plot restyled."),
        (CHG, "Decision framing", "$5 cost per contact removed. Contact cap q added."),
        (CHG, "Objective", "Visits primary, spend secondary, both with intervals."),
        (CHG, "Single 70/30 split", "Kept only as a legacy mode that reproduces v1."),
        (NEW, "5-fold cross-fitting x 5 seeds", "Main evaluation."),
        (NEW, "Paired stratified bootstrap", "Replaces v1's normal-approximation visit interval and per-list spend bootstrap."),
        (NEW, "Women's-buyer rules, response model, T-learner", "New baselines and models."),
        (CHG, "Qini plot", "Cross-fitted, more policies, cap marked."),
        (CHG, "Calibration plot", "Out of fold instead of one split."),
        (CHG, "Shortlist profiles and overlap", "All policies, more fields, full Jaccard matrix."),
        (NEW, "Uplift at caps 5% to 50%", "Robustness."),
        (NEW, "Visits vs spend scatter", "Trade-off exhibit."),
        (NEW, "Break-even cost with margin sensitivity", "Replaces the $5 net contribution."),
        (NEW, "Sample-size calculation", "How much data would settle model vs rule."),
        (NEW, "Split sensitivity (20 other seeds)", "Shows v1's split was lucky."),
        (NEW, "Two-email extension (IPW)", "All 64,000 customers."),
        (NEW, "R squared of visit models", "Supports the regression-adjustment note."),
        (NEW, "prospect_selection_v2.py", "The v2 analysis."),
        (NEW, "slides/build_slides_v2.py, prospect_selection_v2.pptx", "New deck. Visual style copied from v1."),
        (NEW, "PRESENTER_NOTES.md", "Talking points, 3-speaker split, Q&A."),
        (NEW, "verify_numbers.py", "Checks every slide number against results.json."),
        (NEW, "run_all.py, make_guide.py, PROJECT_GUIDE.html", "One-command run and this page."),
        (NEW, "pyproject.toml, uv.lock, .python-version", "uv environment."),
        (CHG, "requirements.txt", "Now exported from the uv lock file."),
        (CHG, "README.md", "Rewritten: uv first, pip fallback, outputs, what changed."),
        (NEW, "CHANGES.md, WORKFLOW.md, outputs_v2/variants_tried.md", "Change list, code walkthrough, log of every run."),
        (NEW, "Git repository", "First commit is the untouched original."),
        (V1B, "prospect_selection.py, outputs/, slides/build_slides.py, slides/prospect_selection.pptx", "Unchanged."),
        (V1B, "explainer.md", "Unchanged. Written for v1."),
        (V1B, "mlba_prospect_selection_project_playbook.md", "Unchanged. AI-written plan with unverified claims. Not used as evidence."),
        (V1B, "Project_Brief.md", "The course brief. Unchanged."),
    ]
    trs = [f"<tr><td>{b}</td><td><b>{esc(n)}</b></td><td>{esc(w)}</td></tr>" for b, n, w in rows]
    commits = git_log()
    crow = [td(f"<code>{h}</code>", dt, esc(s)) for h, dt, s in commits]
    return f"""
<p>Everything in the project, marked by where it came from.</p>
{table(["", "Item", "Notes"], trs)}
<h3>Git history</h3>
<p>Each step is a separate commit, so every change can be reviewed with <code>git diff</code>. Nothing was pushed anywhere.</p>
{table(["Commit", "Date", "Message"], crow) if crow else "<p>Git log unavailable.</p>"}
<h3>Log of changes made after seeing results {NEW}</h3>
<p>Kept in <code>outputs_v2/variants_tried.md</code>. Summary:</p>
<ul>
<li>Display-only changes: figure labels, a mean bar, legends.</li>
<li>Sample-size reported for every model, not only the "best" one, to avoid picking the most favourable comparison.</li>
<li>A comparison count using v1's four policies, to match the independent review.</li>
<li>The two-email rule was fixed to match the specification (all men's buyers get the men's email). Both versions are logged.</li>
<li>Optional model-switch test (logistic regression vs HGB) was not run.</li>
</ul>"""


def s_deck():
    outline = deck_outline()
    rows = []
    for i, mi, label, title, note, appx in outline:
        num = f"A{i - 8}" if appx else str(mi)
        rows.append(td(num, esc(label), esc(title), esc(note)))
    sp_rows = []
    for l in speaker_table():
        cells = [c.strip() for c in l.strip("|").split("|")]
        sp_rows.append(td(*[esc(c) for c in cells]))
    qa = qa_bank()
    qa_html = "".join(f"<details><summary>{esc(qq)}</summary><div class='det'><p>{esc(aa)}</p></div></details>" for qq, aa in qa)
    return f"""
<p>{NEW} <code>slides/prospect_selection_v2.pptx</code>: 8 main slides plus appendix. Every slide has speaker notes. Every number on it is checked against <code>results.json</code>.</p>
{table(["Slide", "Section", "Title", "Speaker notes start"], rows)}
<h3>Speaker split (12 minutes, 3 speakers)</h3>
{table(["Slides", "Speaker", "Time", "Content"], sp_rows)}
<p>Replace "Speaker 1/2/3" with names in <code>SPEAKERS</code> at the top of <code>slides/build_slides_v2.py</code>, then rebuild.</p>
<h3>Q&amp;A bank ({len(qa)} questions) {NEW}</h3>
<p>Click a question to see the answer. Same text as <code>PRESENTER_NOTES.md</code>.</p>
{qa_html}"""


def s_files():
    rows = [
        (V1B, "data/hillstrom.csv", f"Raw public data. MD5 {d['md5']}."),
        (NEW, "prospect_selection_v2.py", "The whole analysis. Writes outputs_v2/."),
        (NEW, "slides/build_slides_v2.py", "Builds the deck and PRESENTER_NOTES.md from results."),
        (NEW, "slides/prospect_selection_v2.pptx", "The presentation."),
        (NEW, "PRESENTER_NOTES.md", "Talking points, timing, Q&A bank."),
        (NEW, "verify_numbers.py", "Checks every slide number traces to results.json."),
        (NEW, "run_all.py", "Runs everything in order."),
        (NEW, "make_guide.py", "Builds this page."),
        (NEW, "outputs_v2/results.json", "Every v2 number."),
        (NEW, "outputs_v2/canonical_scores.csv", "One row per customer: score, rank in fold and selected flag for every policy."),
        (NEW, "outputs_v2/shortlist_metrics_at_cap.csv", "Results table at the cap."),
        (NEW, "outputs_v2/shortlist_metrics_old_cap.csv", "Results at the v1 cap."),
        (NEW, "outputs_v2/paired_differences.csv", "All paired comparisons."),
        (NEW, "outputs_v2/uplift_at_q.csv", "Lift at each cap."),
        (NEW, "outputs_v2/shortlist_profiles.csv, jaccard.csv", "Who is on each list, and overlap."),
        (NEW, "outputs_v2/legacy_single_split_seed42.csv, split_sensitivity.csv", "v1 reproduction and the 21-split check."),
        (NEW, "outputs_v2/two_email_policies.csv", "Two-email results."),
        (CHG, "outputs_v2/covariate_balance.csv", "Same as v1's balance table."),
        (NEW, "outputs_v2/*.png", "All v2 figures."),
        (NEW, "outputs_v2/slide_number_registry.json", "Every number the slide builder printed. Used by the checker."),
        (NEW, "outputs_v2/variants_tried.md", "Log of runs and changes."),
        (NEW, "README.md (rewritten), WORKFLOW.md, CHANGES.md", "Run instructions, code walkthrough, change list."),
        (V1B, "prospect_selection.py, outputs/, slides/build_slides.py, slides/prospect_selection.pptx, explainer.md", "Original v1. Unchanged."),
    ]
    trs = [f"<tr><td>{b}</td><td><code>{esc(n)}</code></td><td>{esc(w)}</td></tr>" for b, n, w in rows]
    return table(["", "File", "What it is"], trs)


def s_run():
    return f"""
<p>You need <b>uv</b>, a Python project tool. It keeps everything inside the project folder in <code>.venv</code>. Nothing is installed globally.
Install it from <a href="https://docs.astral.sh/uv/">docs.astral.sh/uv</a> if you do not have it.</p>
<p>Open a terminal in the project folder, then:</p>
<pre>uv sync                      # once: create .venv with the locked package versions
uv run python run_all.py     # analysis, slides, notes, number check, this page (2 to 4 min)</pre>
<p>It should end with <code>All numbers trace to results.json</code> and <code>Saved .../PROJECT_GUIDE.html</code>. Runs are seeded, so you get the same numbers every time.</p>
{table(["I want to", "Command"], [
    td("Quick test (numbers differ, do not present them)", "<code>uv run python run_all.py --quick</code>"),
    td("Redraw all figures in seconds, no model fitting", "<code>uv run python prospect_selection_v2.py --figures-only</code>"),
    td("Rebuild slides and notes only", "<code>uv run python slides/build_slides_v2.py</code>"),
    td("Rebuild this page only", "<code>uv run python make_guide.py</code>"),
    td("Check every slide number", "<code>uv run python verify_numbers.py</code>"),
    td("See all options", "<code>uv run python prospect_selection_v2.py --help</code>"),
    td("Run the original v1", "<code>uv run python prospect_selection.py</code> (overwrites outputs/ with the same numbers)"),
])}
<h3>Options</h3>
{table(["Option", "Default", "Meaning"], [
    td("<code>--q</code>", f"{q}", "Contact cap as a share of customers"),
    td("<code>--folds</code>", str(des['folds']), "Cross-fitting folds"),
    td("<code>--repeats</code>", str(reps), "Number of fold seeds"),
    td("<code>--canonical-seed</code>", str(des['canonical_seed']), "Fold seed used for intervals and figures"),
    td("<code>--bootstrap-reps</code>", n0(des['bootstrap_reps']), "Bootstrap draws"),
    td("<code>--split-seeds</code>", str(sp['n_other_seeds']), "Extra 70/30 splits for the v1 check"),
    td("<code>--margin</code>", str(econ['default_margin']), "Assumed margin for break-even"),
    td("<code>--skip-tier2</code>", "off", "Skip the two-email extension"),
    td("<code>--output-dir</code>", "outputs_v2", "Where to write. Use a scratch folder for experiments"),
])}
{details("No uv? Use plain Python 3.12", '''<p>macOS or Linux:</p><pre>python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run_all.py</pre>
<p>Windows (PowerShell):</p><pre>py -3.12 -m venv .venv
.venv\\\\Scripts\\\\python.exe -m pip install -r requirements.txt
.venv\\\\Scripts\\\\python.exe run_all.py</pre>''')}
<h3>What happens inside run_all.py</h3>
<pre>data/hillstrom.csv
   |
   v
prospect_selection_v2.py  --&gt;  outputs_v2/results.json, *.csv, *.png
   |
   v
slides/build_slides_v2.py --&gt;  slides/prospect_selection_v2.pptx, PRESENTER_NOTES.md
   |
   v
verify_numbers.py         --&gt;  pass or fail
   |
   v
make_guide.py             --&gt;  PROJECT_GUIDE.html (this page)</pre>"""


def s_check():
    return """
<p>Independent checks using only pandas and the saved files. Copy into a terminal in the project folder.</p>
<h3>Recompute the results table from raw rows</h3>
<pre>uv run python - &lt;&lt;'EOF'
import pandas as pd
d = pd.read_csv("outputs_v2/canonical_scores.csv")
for p in ["random", "rfm", "rule_womens_history", "t_learner", "x_learner"]:
    s = d[d[f"selected_{p}"] == 1]
    em, no = s[s.treatment == 1], s[s.treatment == 0]
    print(p, round(100*(em.visit.mean()-no.visit.mean()), 2), "pp", round(em.spend.mean()-no.spend.mean(), 2), "$")
EOF</pre>
<h3>See that each list is "top q inside each fold"</h3>
<pre>uv run python -c "import pandas as pd; d=pd.read_csv('outputs_v2/canonical_scores.csv'); print(d.groupby('fold').selected_x_learner.agg(['size','sum']))"</pre>
<h3>Effect of each email in the raw data</h3>
<pre>uv run python -c "import pandas as pd; print(pd.read_csv('data/hillstrom.csv').groupby('segment')[['visit','conversion','spend']].mean())"</pre>
<h3>Print any stored number</h3>
<pre>uv run python -c "import json; r=json.load(open('outputs_v2/results.json')); print(r['crossfit']['at_cap']['x_learner'])"</pre>
<h3>Check v1 is untouched</h3>
<pre>git diff --stat $(git rev-list --max-parents=0 HEAD) -- prospect_selection.py outputs slides/build_slides.py slides/prospect_selection.pptx explainer.md data</pre>
<p>Empty output means unchanged. <code>WORKFLOW.md</code> maps every slide number to its place in <code>results.json</code> and walks through the code function by function.</p>"""


def s_next():
    return """
<h3>Experiments (write to a scratch folder so the real outputs stay intact)</h3>
<pre>uv run python prospect_selection_v2.py --q 0.3 --skip-tier2 --output-dir scratch_q30   # bigger cap
uv run python prospect_selection_v2.py --margin 0.4 --output-dir scratch_m40           # other margin
uv run python prospect_selection_v2.py --canonical-seed 3 --output-dir scratch_seed3   # other split for intervals</pre>
<p>Delete scratch folders afterwards. They are not part of the submission.</p>
<h3>Before presenting</h3>
<ul>
<li>Open the .pptx in PowerPoint. Check fonts and "+" signs render. (LibreOffice swaps the Aptos font.)</li>
<li>Put names in place of "Speaker 1/2/3" and rebuild.</li>
<li>Read the Q&amp;A bank together. Everyone may be asked about any part.</li>
<li>Check the Arbour et al. (2026) citation on slide 8.</li>
</ul>
<h3>Before the 1 December submission</h3>
<ul>
<li>Run <code>uv run python run_all.py</code> once more from a fresh clone.</li>
<li><code>outputs_v2/canonical_scores.csv</code> is about 14 MB. If size is a problem, leave it out. The script recreates it.</li>
</ul>
<h3>Deliberately not done</h3>
<ul>
<li>Choosing logistic regression vs HGB by inner-fold Qini (optional). Features explain little, and a selection step adds risk.</li>
<li>Regression adjustment for the evaluation. Mentioned on the limits slide, not implemented.</li>
<li>Training models on spend. Spend is too sparse here.</li>
</ul>"""


GLOSSARY = [
    ("RCT (randomised controlled trial)", "People are assigned to groups at random. Groups differ only by chance and by the treatment, so outcome gaps are caused by the treatment."),
    ("Arm", "One random group: no email, men's email, women's email."),
    ("Treated / emailed", "Got the women's email."),
    ("Control / not emailed", "Got no email."),
    ("Visit", "Customer visited the website within two weeks. Primary outcome."),
    ("Conversion", "Customer bought within two weeks."),
    ("Spend", "Dollars spent in two weeks. Gross revenue, not profit."),
    ("Cap q", "Maximum share of customers the retailer may email. Default 15.6%."),
    ("K", "The brief's name for the limit. Here K = q x number of customers."),
    ("Policy", "A rule or model that ranks customers. The top q get the email."),
    ("Shortlist / list", "The customers a policy picks."),
    ("Lift", "Inside a list: mean outcome of emailed minus mean outcome of not emailed. The email's effect on that list."),
    ("pp (percentage points)", "Difference between two percentages. 15% minus 10% = 5 pp."),
    ("Response model", "Predicts the chance of visiting if emailed. Favours people who would visit anyway."),
    ("Uplift model", "Predicts the change in visit chance caused by the email."),
    ("CATE", "Conditional average treatment effect. The uplift for customers with given features."),
    ("T-learner", "Uplift model using two models, one per arm. Score = difference."),
    ("X-learner", "Uplift model that imputes each customer's missing outcome, then models the difference. The v1 model."),
    ("RFM", "Recency, frequency, monetary. Classic marketing ranking. Here: past 12-month spend."),
    ("HGB", "HistGradientBoosting. A tree-boosting model from scikit-learn."),
    ("Isotonic calibration", "A monotone adjustment of predicted probabilities so they match observed rates."),
    ("Brier score", "Mean squared error of predicted probabilities. Lower is better."),
    ("Cross-fitting", "Score each fold with models trained on the other folds. No customer is scored by a model that saw them."),
    ("Fold", "One of the equal parts the data is split into."),
    ("Stratified split", "A split that keeps the mix of key groups the same in every part."),
    ("Fold seed / repeat", "The random number that decides the fold split. Different seeds give different splits."),
    ("Canonical repeat", "The one fold seed used for intervals and figures (seed 0)."),
    ("Bootstrap", "Resample the data with replacement many times and recompute. The spread shows uncertainty."),
    ("95% CI (confidence interval)", "A range of plausible values. If it includes 0, we cannot say the effect or difference is real."),
    ("Paired difference", "Two policies compared on the same bootstrap samples. Sharper than comparing separate intervals."),
    ("SD (standard deviation)", "How spread out values are. Here: how much a result moves across fold seeds."),
    ("SE (standard error)", "SD of an estimate across bootstrap samples. Its uncertainty."),
    ("z", "Difference divided by its SE. Around 2 or more usually counts as clear."),
    ("Jaccard overlap", "Customers in both lists divided by customers in either. 1 = identical, 0 = no overlap."),
    ("Profile", "Average features of the customers on a list."),
    ("Qini curve", "Cumulative extra visits as you email more customers in ranked order."),
    ("SMD", "Standardised mean difference between arms. Below 0.10 means they look alike."),
    ("Margin", "Share of revenue left after product cost. Not in the data. Assumed 50%."),
    ("Break-even cost", "Margin x spend lift. The most one email can cost without losing money."),
    ("IPW (inverse-probability weighting)", "Scores a policy using customers whose random arm matched the policy's choice, weighted by 1 / arm share."),
    ("Hajek estimator", "IPW where weights are normalised to sum to one. More stable."),
    ("R squared", "Share of outcome variation the features explain. Here very small."),
    ("Regression adjustment", "Using features to reduce noise when comparing groups. Helps only if features predict the outcome well."),
    ("Out of fold", "Predictions made by models that did not train on that row."),
    ("Legacy mode", "v2 running the v1 protocol (one split, seed 42, top 1,500) to reproduce v1 exactly."),
    ("uv", "A Python tool that creates a project-local environment from a lock file."),
    ("Seed", "A fixed starting number for randomness. Same seed, same result."),
]


def s_glossary():
    return "<dl>" + "\n".join(f"<dt>{esc(a)}</dt><dd>{esc(b)}</dd>" for a, b in GLOSSARY) + "</dl>"


# ============================================================================ page
CSS = """
:root{--bg:#f6f7f9;--card:#ffffff;--ink:#17202b;--muted:#5b6675;--line:#e2e6eb;--accent:#0b6e99;--accent2:#c2570c;
--good:#0a7a4f;--goodbg:#e2f4ea;--warn:#8f5400;--warnbg:#fcefdb;--hl:#fff6dc;--code:#eef1f5;--navbg:#ffffff}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#10151c;--card:#171f29;--ink:#e6ebf1;--muted:#9aa7b6;
--line:#29333f;--accent:#62b6e3;--accent2:#ff9a52;--good:#63d6a3;--goodbg:#143126;--warn:#f2b762;--warnbg:#382912;--hl:#2a2614;--code:#212a35;--navbg:#141b24}}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.layout{display:grid;grid-template-columns:250px minmax(0,1fr);gap:24px;max-width:1320px;margin:0 auto;padding:20px 16px 80px}
aside{position:sticky;top:16px;align-self:start;max-height:calc(100vh - 32px);overflow:auto;background:var(--navbg);border:1px solid var(--line);border-radius:12px;padding:14px 12px;font-size:14px}
aside b{display:block;margin:10px 6px 4px;font-size:11.5px;text-transform:uppercase;letter-spacing:.05em;color:var(--muted)}
aside a{display:block;padding:3px 6px;border-radius:6px;color:var(--ink);text-decoration:none}
aside a:hover{background:var(--code)}
main{min-width:0}
header{padding:10px 0 4px}
h1{font-size:30px;line-height:1.2;margin:0 0 8px}
h2{font-size:22px;margin:0 0 12px}
h3{font-size:17px;margin:22px 0 6px}
p{margin:8px 0}
a{color:var(--accent)}
.sub{color:var(--muted);margin:0}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px 22px;margin:18px 0;scroll-margin-top:12px}
.part{margin:34px 0 6px;font-size:13px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--accent2)}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:14px 0}
.card{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:10px;padding:12px 14px}
.card .k{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}
.card .v{font-size:23px;font-weight:700;margin:2px 0}
.card .n{font-size:13px;color:var(--muted)}
.card.orange{border-left-color:var(--accent2)}
.tw{overflow-x:auto;margin:10px 0}
table{border-collapse:collapse;width:100%;font-size:14.5px}
table.small{font-size:13px}
th,td{text-align:left;padding:7px 9px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12px;text-transform:uppercase;letter-spacing:.03em;color:var(--muted);white-space:nowrap}
tr.hl td{background:var(--hl)}
figure{margin:14px 0}
figure img{width:100%;height:auto;border:1px solid var(--line);border-radius:8px;background:#fff}
figcaption{font-size:13px;color:var(--muted);margin-top:4px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.nw{white-space:nowrap}
.src{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px;opacity:.8}
.callout{background:var(--goodbg);border-radius:10px;padding:12px 16px;margin:12px 0}
.callout ul{margin:6px 0}
.pill{display:inline-block;font-size:12px;font-weight:600;padding:1px 8px;border-radius:999px;white-space:nowrap}
.pill.yes{background:var(--goodbg);color:var(--good)}
.pill.no{background:var(--warnbg);color:var(--warn)}
.b{display:inline-block;font-size:10.5px;font-weight:800;letter-spacing:.05em;padding:2px 7px;border-radius:4px;vertical-align:middle;white-space:nowrap}
.b-new{background:#0a8f76;color:#fff}.b-v1{background:#6b7785;color:#fff}.b-chg{background:#c98200;color:#fff}
h2 .b,h3 .b{font-size:11px;margin-left:6px}
.tag{display:inline-block;font-size:10.5px;font-weight:700;padding:1px 7px;border-radius:4px;margin-right:4px;color:#fff;vertical-align:middle}
.t-fact{background:#3b7bd8}.t-result{background:#0a8f76}.t-assume{background:#c98200}.t-spec{background:#c8503f}
code,pre{font-family:ui-monospace,Menlo,Consolas,monospace;background:var(--code);border-radius:6px}
code{padding:1px 5px;font-size:13px}
pre{padding:12px 14px;overflow-x:auto;font-size:13px;line-height:1.5}
dl{display:grid;grid-template-columns:minmax(150px,230px) 1fr;gap:6px 16px;margin:8px 0}
dt{font-weight:600}dd{margin:0}
details{border:1px solid var(--line);border-radius:8px;padding:8px 12px;margin:8px 0}
details summary{cursor:pointer;font-weight:600;color:var(--accent)}
.det{padding-top:6px}
.steps{counter-reset:s;list-style:none;padding:0}
.steps li{counter-increment:s;position:relative;padding:5px 0 5px 38px}
.steps li::before{content:counter(s);position:absolute;left:0;top:5px;width:26px;height:26px;border-radius:50%;background:var(--accent);color:#fff;font-weight:700;font-size:14px;display:flex;align-items:center;justify-content:center}
ul.legend{list-style:none;padding-left:0}ul.legend li{margin:4px 0}
ul.limits li{margin:6px 0}
.top{text-align:right;font-size:13px;margin:12px 0 0}.top a{color:var(--muted)}
footer{color:var(--muted);font-size:13px;margin-top:24px}
@media (max-width:900px){.layout{grid-template-columns:1fr}aside{position:static;max-height:none}.grid2{grid-template-columns:1fr}}
@media (max-width:640px){dl{grid-template-columns:1fr}dd{margin-bottom:8px}h1{font-size:25px}section{padding:16px 14px}}
"""

PARTS = [
    ("Overview", [("tldr", "1. The short version", "", s_tldr), ("brief", "2. Course brief: where each part is met", NEW, s_brief)]),
    ("The problem and the data", [("problem", "3. The problem", CHG, s_problem), ("data", "4. The data", V1B, s_data),
                                  ("policies", "5. The policies", CHG, s_policies)]),
    ("Method and results", [("method", "6. How we tested them", NEW, s_method), ("results", "7. Results", NEW, s_results),
                            ("tradeoff", "8. Visits vs spend, and money", NEW, s_tradeoff), ("twoemail", "9. Two-email extension", NEW, s_two_email)]),
    ("Checks and honesty", [("v1wrong", "10. Why v1's answer was wrong", NEW, s_v1_wrong), ("v1orig", "11. v1's original results", V1B, s_v1_original),
                            ("robust", "12. Robustness checks", NEW, s_robust), ("limits", "13. What we cannot claim", NEW, s_limits)]),
    ("What we did", [("provenance", "14. What is new, changed or from v1", NEW, s_provenance), ("deck", "15. The presentation", NEW, s_deck)]),
    ("Using the project", [("files", "16. Files: what is where", "", s_files), ("run", "17. How to run and reproduce", NEW, s_run),
                           ("check", "18. Check any number yourself", NEW, s_check), ("next", "19. What you can do next", "", s_next),
                           ("glossary", "20. Glossary", "", s_glossary)]),
]


def build():
    nav, body = [], []
    for part, secs in PARTS:
        nav.append(f"<b>{esc(part)}</b>")
        body.append(f'<div class="part">{esc(part)}</div>')
        for id_, title, badge, fn in secs:
            nav.append(f'<a href="#{id_}">{esc(title)}</a>')
            body.append(section(id_, title, badge, fn()))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Prospect Selection Guide</title><style>{CSS}</style></head><body id="top">
<div class="layout">
<aside><b>Contents</b>{''.join(nav)}</aside>
<main>
<header>
<h1>Who should get the women's email?</h1>
<p class="sub">Detailed, plain-language guide to the team project (v2). For the whole team. Every v2 number is read from <code>outputs_v2/results.json</code>,
v1 numbers from the untouched <code>outputs/results.json</code>. Rebuild with <code>uv run python make_guide.py</code>.</p>
</header>
{''.join(body)}
<footer>Generated by <code>make_guide.py</code>. Analysis run time {R['meta']['run_seconds']} s.
Data: Kevin Hillstrom, MineThatData E-Mail Analytics and Data Mining Challenge (2008), {esc(d['source'])}.</footer>
</main></div></body></html>
"""


if __name__ == "__main__":
    (ROOT / "PROJECT_GUIDE.html").write_text(build(), encoding="utf-8")
    print(f"Saved {ROOT / 'PROJECT_GUIDE.html'}")
