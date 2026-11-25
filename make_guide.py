"""Write PROJECT_GUIDE.html: the complete, final document for the project.

Every result is read from outputs/results.json. Raw arm statistics are computed from
data/hillstrom.csv. Slide titles, speaker notes and the Q&A bank are read from the built
deck and PRESENTER_NOTES.md. Figures are embedded, so the single HTML file can be shared.

    uv run python make_guide.py
"""

from __future__ import annotations

import base64
import html
import json
import re
from pathlib import Path

import pandas as pd
from pptx import Presentation

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"
R = json.loads((OUT / "results.json").read_text(encoding="utf-8"))
RAW = pd.read_csv(ROOT / "data" / "hillstrom.csv")
CF = R["crossfit"]
AT = CF["at_cap"]
POL = R["design"]["policies"]
T2 = R.get("two_email")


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


def fig(name, caption):
    data = base64.b64encode((OUT / name).read_bytes()).decode()
    return (f'<figure><img src="data:image/png;base64,{data}" alt="{esc(caption)}" loading="lazy">'
            f'<figcaption>{esc(caption)} <span class="src">outputs/{name}</span></figcaption></figure>')


def clear(c):
    return '<span class="pill no">not clear</span>' if c[0] <= 0 <= c[1] else '<span class="pill yes">clear</span>'


FACT = '<span class="tag t-fact">FACT</span>'
RES = '<span class="tag t-result">RESULT</span>'
ASM = '<span class="tag t-assume">ASSUMPTION</span>'
SPEC = '<span class="tag t-spec">INTERPRETATION</span>'


def table(headers, rows, cls=""):
    th = "".join(f"<th>{h}</th>" for h in headers)
    body = "\n".join(r if r.startswith("<tr") else f"<tr>{r}</tr>" for r in rows)
    return f'<div class="tw"><table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def td(*cells):
    return "".join(f"<td>{c}</td>" for c in cells)


def details(summary, body):
    return f"<details><summary>{summary}</summary><div class='det'>{body}</div></details>"


def callout(body):
    return f'<div class="callout">{body}</div>'


def qa_block(pairs):
    return "".join(f'<div class="qa"><p class="q">{q_}</p><p>{a_}</p></div>' for q_, a_ in pairs)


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
lg = R["single_split"]
pr = CF["profiles"]
jac = CF["jaccard"]
comp = CF["composition"]
cv = CF["curves"]
sc = CF["single_split_cap"]
ORDER = ["random", "rfm", "rule_womens", "rule_womens_history", "response", "t_learner", "x_learner", "calibrated_ev"]
SHORT = {"random": "Random", "rfm": "RFM", "rule_womens": "Women's", "rule_womens_history": "Women's+hist",
         "response": "Response", "t_learner": "T-learner", "x_learner": "X-learner", "calibrated_ev": "Cal. EV"}
PNAME = dict(POL)

ARM = RAW.groupby("segment").agg(n=("visit", "size"), visit=("visit", "mean"), conversion=("conversion", "mean"),
                                 spend=("spend", "mean"))
ARM["share"] = ARM["n"] / ARM["n"].sum()
NONE, MENS, WOM = (ARM.loc[a] for a in ("No E-Mail", "Mens E-Mail", "Womens E-Mail"))


def deck_outline():
    prs = Presentation(ROOT / "slides" / "prospect_selection.pptx")
    rows, main_i, app_i = [], 0, 0
    for s in prs.slides:
        texts = [sh.text_frame.text for sh in s.shapes if sh.has_text_frame and sh.text_frame.text.strip()]
        eyebrow, title = texts[0], texts[1].replace("\n", " ")
        appendix = eyebrow.upper().startswith("APPENDIX")
        if appendix:
            app_i += 1
            num = f"A{app_i}"
        else:
            main_i += 1
            num = str(main_i)
        label = eyebrow.split("/")[-1].strip().capitalize().replace("Calibrated ev", "Calibrated EV")
        rows.append((num, label, title, s.notes_slide.notes_text_frame.text, appendix))
    return rows


def notes_html(txt):
    lines = [l for l in txt.split("\n") if l.strip()]
    head, items, trans = lines[0], [], ""
    for l in lines[1:]:
        if l.startswith("Transition:"):
            trans = l
        else:
            items.append(l[2:] if l.startswith("- ") else l)
    out = f"<p class='muted'>{esc(head)}</p><ul>" + "".join(f"<li>{esc(i)}</li>" for i in items) + "</ul>"
    if trans:
        out += f"<p><i>{esc(trans)}</i></p>"
    return out


def qa_bank():
    md = (ROOT / "PRESENTER_NOTES.md").read_text(encoding="utf-8")
    part = md.split("## Q&A bank", 1)[1]
    return re.findall(r"\*\*\d+\. (.+?)\*\*\n\n(.+?)\n", part)


def speaker_rows():
    md = (ROOT / "PRESENTER_NOTES.md").read_text(encoding="utf-8")
    return [[c.strip() for c in l.strip().strip("|").split("|")] for l in md.splitlines() if re.match(r"\| \d-\d \|", l)]


# ============================================================================ sections
def s_summary():
    return f"""
<p class="lead">A retailer may email only <b>{pct(q)}</b> of its customers. We tested seven ways to choose them on a real experiment in which the email was sent at random.
The randomisation lets us measure, for any list, how many extra visits and how much extra spend the email caused.</p>
<div class="cards">
<div class="card"><div class="k">Uplift model vs RFM, visits</div><div class="v">{spp(dx_rfm['visit_diff'])}</div><div class="n">X-learner minus RFM {ci_pp(dx_rfm['visit_ci'])}. Clear.</div></div>
<div class="card orange"><div class="k">Uplift model vs one-line rule</div><div class="v">{spp(dx_rule['visit_diff'])}</div><div class="n">X-learner minus women's rule {ci_pp(dx_rule['visit_ci'])}. Not clear.</div></div>
<div class="card"><div class="k">Highest spend lift</div><div class="v">RFM {usd(rfm['spend_lift'])}</div><div class="n">per listed customer {ci_usd(rfm['spend_ci'])}. Wide.</div></div>
<div class="card orange"><div class="k">Break-even cost per email</div><div class="v">{usd(be['rfm'][m]['est'])}</div><div class="n">RFM list, assumed {pct(econ['default_margin'], 0)} margin.</div></div>
</div>
<h3>The five findings</h3>
<ol class="findings">
<li><b>Uplift models beat RFM on visits.</b> Ranking by past spend (RFM) gives {spp(rfm['visit_lift'])}, about the same as a random list ({spp(rnd['visit_lift'])}). The X-learner gives {spp(x['visit_lift'])}. The paired difference is {spp(dx_rfm['visit_diff'])} {ci_pp(dx_rfm['visit_ci'])}.</li>
<li><b>A one-line rule does as well as the models.</b> "Past women's buyers first, then by past spend" gives {spp(rule['visit_lift'])}. Over {reps} fold seeds the rule, X-learner and T-learner average {pp(rule['repeat_visit_mean'])}, {pp(x['repeat_visit_mean'])} and {pp(t['repeat_visit_mean'])} pp. {pct(comp['x_learner']['share_womens_buyers'])} of the X-learner's list are past women's buyers. The models mostly rediscover the rule.</li>
<li><b>RFM leads on spend, but the evidence is weak.</b> {pct(o['share_zero_spend'])} of customers spend nothing in the two weeks, so spend is very noisy and most spend differences are not clear.</li>
<li><b>One train/test split is not enough.</b> On one 70/30 split (seed 42) the X-learner looks best. On {sp['n_other_seeds']} other splits the same pipeline did worse on average. Seed 42 was its luckiest of {sp['n_other_seeds'] + 1}.</li>
<li><b>With two emails available, which email you send matters as much as who gets it.</b> The men's email to a random list did about as well as the targeted women's list.</li>
</ol>
{callout(f'''<b>Recommendation.</b> Use the women's-buyer rule ranked by past spend. It is as good as the models on visits, needs no model, and anyone can check it.
Do not claim a spend advantage for any list. If the retailer wants to know whether a model can beat the rule, it needs a larger test: about
{ss['by_model']['x_learner']['multiplier_for_2se']:.0f} times more customers for the X-learner (section 7). If both emails are available, test the men's email too (section 9).''')}"""


def s_howto():
    return f"""
<p>Every statement is tagged by what kind of claim it is:</p>
{table(["Tag", "Meaning", "Example"], [
    td(FACT, "A design fact about the data or the experiment", "Customers were assigned to arms at random."),
    td(RES, "Produced by our code and stored in outputs/results.json", f"RFM visit lift {spp(rfm['visit_lift'])}."),
    td(ASM, "A choice we made that is not in the data", "Margin is 50%."),
    td(SPEC, "Our reading of the results. Plausible, not proven", "RFM picks people who would visit anyway."),
])}
<p>Comparisons are marked <span class="pill yes">clear</span> when the 95% interval of the difference does not include zero, and <span class="pill no">not clear</span> when it does.
Not clear does not mean equal. It means the data cannot tell the two apart.</p>
<h3>Units</h3>
<ul>
<li><b>pp</b> = percentage points. If the emailed half visits at 18% and the other half at 11%, the lift is 7 pp.</li>
<li><b>Spend lift</b> is in dollars per customer on the list, over two weeks. It is revenue, not profit.</li>
<li><b>[a, b]</b> after a number is its 95% interval.</li>
<li><b>Mean ± SD</b> is the average and spread over {reps} different random fold splits.</li>
</ul>
<p>All numbers come from one seeded run. Rerunning gives identical numbers. Section 17 shows how to check any of them yourself.</p>"""


def s_decision():
    return f"""
<p>{FACT} The course brief: an organisation has more opportunities than it can pursue. It must choose K. How should it choose, and how do we show the choice is good?</p>
{table(["Brief term", "Our project"], [
    td("Organisation", "An online apparel retailer"),
    td("Opportunities", "Customers who could receive a women's-merchandise email"),
    td("The limit K", f"At most q = {pct(q)} of customers per campaign. In our sample that is {n0(sel_n)} of {n0(d['two_arm_n'])}."),
    td("What good means", "Most extra website visits caused by the email (primary). Most extra spend (secondary)."),
    td("The ranking", "Each policy scores every customer. The top q get the email."),
])}
<h3>Why a cap of {pct(q)}</h3>
<p>{ASM} It is {n0(q * d['source_rows'])} of {n0(d['source_rows'])} customers, the number in the dataset author's own challenge question ("the best 10,000 customers").
It stands for a real contact policy: marketing teams limit how often each customer is emailed to avoid fatigue and unsubscribes. Section 10 shows the conclusions hold at caps from 10% to 50%.</p>
<h3>Why not a cost per contact</h3>
<p>A common alternative is "contact everyone whose expected profit exceeds the cost". That needs a cost and a margin, and neither is in the data.
If we assumed a catalog-style cost such as $5 per contact, every list would lose money, because no list earns close to $5 per customer (section 8). So we use a cap, and report the
<b>break-even cost per email</b>: the most one email may cost before the list loses money.</p>
<h3>Response vs uplift: the key idea</h3>
{table(["Customer", "Visits if emailed", "Visits if not emailed", "Effect of the email"], [
    td("A, loyal regular", "90%", "85%", "+5 pp"),
    td("B, occasional buyer", "40%", "20%", "+20 pp"),
])}
<p>(Illustrative numbers.) A <b>response model</b> ranks A first because A is more likely to visit. An <b>uplift model</b> ranks B first because the email changes B's behaviour more.
With a limited number of emails, B is the better use of one. Only the difference is worth paying for.</p>
<h3>Why visits are the primary goal</h3>
<ul>
<li>{RES} Visits are common ({pct(o['visit_rate_all'])} of customers) while purchases are rare ({pct(o['conversion_rate_all'], 2)}). There are about {o['visits_per_conversion']:.0f} visits per purchase, so visit differences can be measured.</li>
<li>{RES} {pct(o['share_zero_spend'])} of customers spend nothing. Spend averages are driven by a few large orders (largest {usd(o['max_spend'], 0)}), so spend differences are very noisy.</li>
<li>{ASM} A visit is a leading indicator of buying, not value itself. So we always report spend next to visits.</li>
</ul>"""


def s_data():
    arm_rows = [td(esc(a), n0(r["n"]), pct(r["share"]), pct(r["visit"], 2), pct(r["conversion"], 2), usd(r["spend"], 3))
                for a, r in ARM.loc[["No E-Mail", "Womens E-Mail", "Mens E-Mail"]].iterrows()]
    return f"""
<p>{FACT} Kevin Hillstrom, <i>MineThatData E-Mail Analytics and Data Mining Challenge</i>, 2008. Public. {n0(d['source_rows'])} customers who bought in the past 12 months.
Each was assigned <b>at random</b> to one of three groups, called arms. Outcomes were recorded for the next two weeks.
File <code>data/hillstrom.csv</code>, MD5 <code>{d['md5']}</code> (checked on every run).</p>
{table(["Field", "Meaning", "Role"], [
    td("recency", "Months since last purchase", "Feature"),
    td("history", "Dollars spent in the past 12 months", "Feature"),
    td("history_segment", "Spend band of history (for example $100 to $200)", "Feature"),
    td("mens", "Bought men's merchandise in the past year (1/0)", "Feature"),
    td("womens", "Bought women's merchandise in the past year (1/0)", "Feature"),
    td("newbie", "New customer in the past 12 months (1/0)", "Feature"),
    td("zip_code", "Urban, Suburban or Rural", "Feature"),
    td("channel", "Bought by Phone, Web or Multichannel", "Feature"),
    td("segment", "No E-Mail, Mens E-Mail or Womens E-Mail (the random arm)", "Treatment"),
    td("visit", "Visited the website in the two weeks (1/0)", "Primary outcome"),
    td("conversion", "Bought in the two weeks (1/0)", "Reported, not used to rank"),
    td("spend", "Dollars spent in the two weeks", "Secondary outcome"),
])}
<p>{FACT} All eight features describe the customer <b>before</b> the email. That is what the retailer would know at decision time. Outcomes are never used as features.</p>
<h3>The three arms {RES}</h3>
{table(["Arm", "Customers", "Share", "Visit rate", "Purchase rate", "Spend per customer"], arm_rows)}
<p>The main analysis uses the women's email and no-email arms: <b>{n0(d['two_arm_n'])}</b> customers ({n0(d['treated_n'])} emailed, {n0(d['control_n'])} not).
Section 9 uses all three arms.</p>
<div class="cards">
<div class="card"><div class="k">Women's email, everyone</div><div class="v">{spp(o['visit_lift'], 2)}</div><div class="n">visits, {pct(o['treated_visit_rate'])} vs {pct(o['control_visit_rate'])}</div></div>
<div class="card"><div class="k">Spend, everyone</div><div class="v">{susd(o['spend_lift'])}</div><div class="n">per customer</div></div>
<div class="card orange"><div class="k">Spent nothing</div><div class="v">{pct(o['share_zero_spend'])}</div><div class="n">largest spend {usd(o['max_spend'], 0)}</div></div>
<div class="card"><div class="k">Visits per purchase</div><div class="v">about {o['visits_per_conversion']:.0f}</div><div class="n">visits are far easier to learn from</div></div>
</div>
<h3>Why a random experiment lets us score any list</h3>
<p>We never see one person both emailed and not emailed. But the email was assigned at random. So inside <b>any</b> list chosen from pre-email fields,
some people were emailed and some were not, purely by chance, and the two groups are alike in everything else.
Therefore <b>visit rate of the emailed group minus visit rate of the not-emailed group = the effect of the email on that list.</b>
No outcome is guessed, labelled by hand or produced by a model.</p>
<h3>Did the randomisation work? {RES}</h3>
<p>The standardised mean difference (SMD) compares each field between emailed and not-emailed customers. Below 0.10 counts as balanced.
All {d['balance']['fields_under_010']} of {d['balance']['fields']} fields pass. The largest is {d['balance']['max_abs_smd']:.3f}.</p>
{fig('balance.png', "Largest standardised difference per field, women's email vs no email")}"""


def s_policies():
    rows = [
        ("Random", "Floor", "Pick at random (seeded).", "Anything useful must beat this. Its lift estimates the average effect of the email."),
        ("RFM (history)", "Simple rule", "Highest past 12-month spend first.", "The classic marketing ranking. RFM stands for recency, frequency, monetary."),
        ("Rule: women's buyers", "Simple rule", "Past women's buyers first, random order within.", "Tests whether one flag does the work."),
        ("Rule: women's buyers by history", "Simple rule", "Past women's buyers first, then by past spend.", "Our main simple rule. Same result every time."),
        ("Response model", "Model", "Predicts P(visit) for emailed customers only.", "Shows the cost of ignoring the no-email arm."),
        ("T-learner", "Uplift model", "Two visit models, one per arm. Score = emailed prediction minus not-emailed prediction.", "The simplest uplift model."),
        ("X-learner", "Uplift model", "Imputes each customer's missing outcome, then models the effect. Details below.", "A stronger uplift model for noisy or unequal arms."),
        ("Calibrated EV (appendix)", "Model", "Calibrated P(visit if emailed) x log(1 + past spend).", "An expected-value score: likely visitors who spent a lot before."),
    ]
    trs = [td(f"<b>{n}</b>", k, h, w) for n, k, h, w in rows]
    xl = '''
<ol>
<li>Fit a visit model on emailed customers, m1(x), and one on not-emailed customers, m0(x). Both are isotonic-calibrated with 5 internal folds.</li>
<li>For each emailed customer, their personal effect estimate is: actual visit minus m0(x). The other arm's model fills in "what if not emailed".</li>
<li>For each not-emailed customer: m1(x) minus actual visit.</li>
<li>Fit a regressor to each set of personal effects: tau1(x) and tau0(x).</li>
<li>Blend: score = e x tau0(x) + (1 minus e) x tau1(x), where e is the share emailed (about one half).</li>
</ol>
<p>The T-learner stops at step 1 and uses m1(x) minus m0(x). The response model uses only m1(x).</p>'''
    why = (f"<p>The email sells women's merchandise, so past women's buyers are the obvious list. The brief asks \"could a simple rule achieve much of your result?\". "
           f"If a one-line rule matches the model, the model adds little.</p>"
           f"<p>{RES} {pct(comp['x_learner']['share_womens_buyers'])} of the X-learner list and {pct(comp['t_learner']['share_womens_buyers'])} of the T-learner list are past women's buyers. "
           f"{pct(comp['x_learner']['share_womens_only'])} of the X-learner list bought only women's items. So the models largely pick the same group the rule picks.</p>")
    return f"""
<p>Every policy gives each customer a score. The top q by score get the email. All use the same eight pre-email features.</p>
{table(["Policy", "Type", "How it scores", "Why it is here"], trs)}
<h3>Model settings {ASM}</h3>
<p>All models use scikit-learn's <code>HistGradientBoosting</code> (HGB), a tree-boosting method that handles mixed numeric and category fields well. Settings were fixed in advance:</p>
{table(["Model", "Iterations", "Max leaves", "Learning rate", "L2 penalty", "Seed"], [
    td("Classifier (visit models)", "120", "15", "0.07", "1.0", "42"),
    td("Regressor (X-learner effect models)", "100", "10", "0.05", "2.0", "42"),
])}
<p><b>Nothing was tuned.</b> Tuning on the data we evaluate on would make models look better than they are. Category fields are one-hot encoded inside each training fold.</p>
{details("How the X-learner works, step by step", xl)}
{details("Why include the women's-buyer rules?", why)}"""


def s_method():
    return f"""
<h3>The evaluation, step by step</h3>
<ol class="steps">
<li>Split the {n0(d['two_arm_n'])} customers into {des['folds']} equal folds. Each fold keeps the same mix of emailed/not and visited/not (stratified).</li>
<li>For each fold: train every model on the other {des['folds'] - 1} folds, then score this fold. Every customer is scored by models that never saw them. This is called <b>cross-fitting</b>.</li>
<li>Inside each fold, rank customers and take the top {pct(q)}. Combine the five lists: {n0(sel_n)} customers per policy.</li>
<li>Inside the combined list: visit rate of emailed minus visit rate of not emailed = <b>visit lift</b>. Same for spend.</li>
<li>Repeat steps 1 to 4 with {reps} different random fold splits (fold seeds {des['fold_seeds'][0]} to {des['fold_seeds'][-1]}). Report the mean and SD.</li>
<li>For fold seed {des['canonical_seed']} (the <b>canonical</b> repeat): draw {n0(des['bootstrap_reps'])} bootstrap samples. Each resamples customers with replacement inside each arm, keeping the lists fixed. The 2.5th and 97.5th percentiles give the 95% interval.</li>
<li>Paired differences: on each bootstrap sample, compute policy A's lift minus policy B's lift. The interval of those differences says whether A really beats B.</li>
</ol>
<h3>Worked example: the X-learner list {RES}</h3>
{table(["", "Emailed", "Not emailed", "Difference"], [
    td("Customers in the list", n0(x['treated_n']), n0(x['control_n']), f"total {n0(x['treated_n'] + x['control_n'])}"),
    td("Visit rate", pct(x['treated_visit_rate']), pct(x['control_visit_rate']), f"<b>{spp(x['visit_lift'])}</b>"),
    td("Spend per customer", usd(x['treated_spend']), usd(x['control_spend']), f"<b>{susd(x['spend_lift'])}</b>"),
])}
<p>Read it as: among the {n0(sel_n)} customers the X-learner would pick, the email raised the visit rate by {spp(x['visit_lift'])}.
If the retailer emailed all of them, it would expect about {n0(x['visit_lift'] * sel_n)} extra visits ({pp(x['visit_lift'])}% of {n0(sel_n)}).</p>
<h3>Formulas</h3>
{table(["Quantity", "Formula"], [
    td("Lift in a list S", "mean(outcome | S, emailed) minus mean(outcome | S, not emailed)"),
    td("95% interval", "2.5th to 97.5th percentile of the lift over bootstrap samples"),
    td("Paired difference A vs B", "On each bootstrap sample: lift(A) minus lift(B). Interval from those values."),
    td("Share of draws above 0", "Share of bootstrap samples in which A beat B"),
    td("Break-even cost per email", "margin x spend lift"),
    td("Sample-size multiplier", "(2 x SE of the paired difference / observed difference) squared"),
    td("Jaccard overlap of lists A and B", "customers in both / customers in either"),
    td("SMD", "(mean emailed minus mean not emailed) / pooled SD"),
    td("R squared", "1 minus (mean squared prediction error / variance of visit)"),
])}
<h3>Design decisions and the reason for each</h3>
{table(["Decision", "Why"], [
    td("Cap q = 10,000 / 64,000", "The dataset author's own question. An outside number, not tuned to our results."),
    td("Visits primary, spend secondary", "Visits are common enough to measure differences. Spend is almost always zero, so it is too noisy to rank policies."),
    td("Cross-fitting, not one split", "Every customer is used for evaluation. One split leaves about 750 per arm per list and depends heavily on luck (section 10)."),
    td("Top q inside each fold", "Scores from different fold models may sit on different scales. Ranking within a fold avoids mixing them."),
    td("Stratify folds on (treatment, visit)", "Keeps folds comparable. Visit is never a feature and never used to rank, so this is not leakage."),
    td(f"{reps} fold seeds", "Shows how much results move when models are retrained on different data."),
    td("Bootstrap inside each arm, lists fixed", "Mirrors how the experiment was run. Using the same draws for all policies makes comparisons paired and sharper."),
    td("Seeded tie-breaks", "Many customers share the same score (for example under a rule). A seeded random tie-break is fair and reproducible."),
    td("No tuning, settings fixed first", "Avoids fitting the method to the evaluation data."),
    td("Margin 50%, with 30% and 60%", "Margin is not in the data. A round middle value plus a range."),
])}
<h3>What the intervals cover, and what they do not</h3>
<ul>
<li>The bootstrap interval covers <b>outcome noise</b> for fixed lists: which customers happened to be in which arm.</li>
<li>It does <b>not</b> cover <b>model noise</b>: lists change when models are retrained on different folds. The SD across {reps} fold seeds shows that part.</li>
<li>Both are shown side by side in section 7.</li>
</ul>
<h3>Safeguards against fooling ourselves</h3>
<ul>
<li>The protocol, settings and policies were fixed in code before any result was seen.</li>
<li>Every run and every change after seeing results is logged (section 19).</li>
<li>A script checks every number on the slides against the results file (section 18).</li>
<li>A deliberately simple rule is used as a serious baseline, not only a random one.</li>
</ul>"""


def s_results():
    rows = []
    for p in ORDER:
        a = AT[p]
        cls = ' class="hl"' if p in ("rule_womens_history", "x_learner") else ""
        rows.append(f"<tr{cls}>" + td(esc(PNAME[p]), n0(a['treated_n']), n0(a['control_n']),
                                      pct(a['treated_visit_rate']), pct(a['control_visit_rate']),
                                      f"<b>{spp(a['visit_lift'])}</b>", ci_pp(a['visit_ci']),
                                      f"{pp(a['repeat_visit_mean'])} ± {pp(a['repeat_visit_sd'])}") + "</tr>")
    srows = [td(esc(PNAME[p]), usd(AT[p]['treated_spend']), usd(AT[p]['control_spend']), f"<b>{susd(AT[p]['spend_lift'])}</b>",
                ci_usd(AT[p]['spend_ci']), f"{usd(AT[p]['repeat_spend_mean'])} ± {usd(AT[p]['repeat_spend_sd'])}") for p in ORDER]
    reprows = [td(esc(PNAME[p]), *[pp(v) for v in AT[p]["repeat_visit_values"]]) for p in ORDER]
    diff_rows = []
    for ref, rname in [("vs_rfm", "RFM"), ("vs_rule_womens_history", "women's rule by history")]:
        for p, dd in CF["diffs"][ref].items():
            diff_rows.append(td(f"{esc(PNAME[p])} minus {rname}", f"{spp(dd['visit_diff'])} {ci_pp(dd['visit_ci'])}", clear(dd['visit_ci']),
                                pct(dd['visit_share_draws_positive'], 0),
                                f"{susd(dd['spend_diff'])} {ci_usd(dd['spend_ci'])}", clear(dd['spend_ci'])))
    read = f'''<b>How to read these tables.</b>
<ul>
<li>RFM gets {spp(rfm['visit_lift'])}, no better than random ({spp(rnd['visit_lift'])}).</li>
<li>Women's rule {spp(rule['visit_lift'])}, X-learner {spp(x['visit_lift'])}, T-learner {spp(t['visit_lift'])}. Averaged over {reps} seeds: {pp(rule['repeat_visit_mean'])}, {pp(x['repeat_visit_mean'])} and {pp(t['repeat_visit_mean'])} pp. A tie.</li>
<li>The plain women's rule has a high value on this seed but SD {pp(AT['rule_womens']['repeat_visit_sd'])} pp, because its order within women's buyers is random. That is why the history version is the main rule.</li>
<li>The response model ({spp(AT['response']['visit_lift'])}) is below the uplift models. Predicting who visits is not the same as predicting who the email moves.</li>
<li>On spend, RFM is highest ({usd(rfm['spend_lift'])}). The T-learner and response model are near zero.</li>
</ul>'''
    return f"""
<p>{RES} Fold seed {des['canonical_seed']}. Each policy picks {n0(sel_n)} customers.</p>
<h3>Visits (primary)</h3>
{table(["Policy", "Emailed in list", "Not emailed", "Visit rate emailed", "Visit rate not", "Visit lift", "95% CI", f"Mean ± SD, {reps} seeds"], rows)}
<h3>Spend (secondary)</h3>
{table(["Policy", "Spend emailed", "Spend not", "Spend lift", "95% CI", f"Mean ± SD, {reps} seeds"], srows)}
{callout(read)}
{details("Visit lift for every fold seed", table(["Policy"] + [f"Seed {s}" for s in des['fold_seeds']], reprows))}
<h3>Are the differences real? Paired comparisons</h3>
<p>Each row compares two policies on the same {n0(des['bootstrap_reps'])} bootstrap samples.</p>
{table(["Comparison", "Visit difference [95% CI]", "", "Share of draws above 0", "Spend difference [95% CI]", ""], diff_rows)}
<h3>How many customers would settle "model vs rule"?</h3>
{table(["Model", "Visit gap vs rule", "SE of gap", "z", "Customers needed (multiple of now)", "Approx. customers"],
       [td(esc(PNAME[p]), spp(v['visit_diff']), f"{pp(v['visit_se'], 2)} pp", f"{v['z']:.2f}", f"{v['multiplier_for_2se']:.1f} x", n0(v['customers_needed_two_arm']))
        for p, v in ss['by_model'].items()])}
<p>{ASM} This assumes the observed gap is the true gap and asks how much data would make it two standard errors wide. A negative gap means the model is below the rule.
The point: with this data, the models and the rule cannot be told apart.</p>
<h3>Qini curves</h3>
<p>Rank everyone by score. Walk down the ranking and add up extra visits. A better ranking climbs faster at the start. The dotted line marks the cap.</p>
{fig('qini.png', 'Qini curves, cross-fitted, canonical repeat')}
{table(["Policy", "Qini value at the cap (extra visits, scaled)"], [td(esc(PNAME[p]), f"{v:.0f}") for p, v in CF['qini_at_cap'].items()])}
<p>{FACT} {pr['all_customers']['womens_buyer_pct']:.0f}% of customers are past women's buyers. Beyond that share the rule runs out of women's buyers and its curve flattens.</p>"""


def s_lists():
    prow = []
    lab = dict(PNAME, all_customers="All customers")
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
        berows.append(td(esc(PNAME[p]), *cells, ci_usd((b['lo'], b['hi']))))
    return f"""
<p>The brief asks how two approaches differ and why. Here the answer is clear: they pick very different customers.</p>
{fig('tradeoff_visit_vs_spend.png', 'Visit lift vs spend lift per policy, with 95% intervals')}
<h3>Who is on each list {RES}</h3>
{table(["List", "Past spend", "Months since purchase", "Women's buyers", "Men's buyers", "Both", "New customers", "Web", "Phone", "Multi-channel"], prow, "small")}
<h3>Why the lists differ {SPEC}</h3>
<ul>
<li><b>RFM</b> picks the biggest past spenders ({usd(pr['rfm']['history_mean'], 0)} on average vs {usd(pr['all_customers']['history_mean'], 0)} overall). Many buy both categories and use several channels.
When emailed they spend more, which is why RFM leads on spend. But many would visit anyway, so the email adds few visits.</li>
<li><b>The rule and the uplift models</b> pick women's buyers. A women's email changes their visiting the most.</li>
<li><b>The X-learner</b> picks women's buyers with lower past spend ({usd(pr['x_learner']['history_mean'], 0)}). It finds people the email moves, not people who spend most.</li>
<li><b>The T-learner</b> visit lift is high but its spend lift is near zero. Its list is made of people the email moves to visit who rarely buy within two weeks.</li>
</ul>
<h3>Overlap between lists (Jaccard, 1 = identical, 0 = no overlap) {RES}</h3>
{table([""] + [SHORT[p] for p in ORDER], jrows, "small")}
<p>The rule and RFM share few customers ({jac['rule_womens_history']['rfm']:.2f}). The rule and the X-learner share more ({jac['rule_womens_history']['x_learner']:.2f}).</p>
<h3>Money: break-even cost per email {ASM}</h3>
<p>Spend is revenue, not profit. To get profit we need the margin (the share of revenue left after the cost of goods). It is not in the data.
Break-even cost = margin x spend lift. If one email costs more than this, sending it to that list loses money.</p>
{table(["Policy"] + [f"Margin {pct(mg, 0)}" for mg in econ['margins']] + [f"95% CI at {pct(econ['default_margin'], 0)}"], berows)}
<p>{SPEC} Emails usually cost a few cents, so most lists pay for themselves. A $5 catalog would not.</p>"""


def s_two_email():
    if not T2:
        return "<p>Not run. Run without <code>--skip-two-email</code>.</p>"
    P = T2["policies"]
    order = ["uplift_mens", "uplift_best_email", "rule_buyer_category", "uplift_womens", "random_mens", "random_womens"]
    rows = [td(esc(P[k]['label']), spp(P[k]['visit']), ci_pp(P[k]['visit_ci']), usd(P[k]['spend']), ci_usd(P[k]['spend_ci']),
               pct(P[k]['share_sent_mens'], 0)) for k in order]
    names = {"vs_uplift_womens": "targeted women's list", "vs_rule_buyer_category": "buyer-category rule", "vs_random_mens": "random men's email"}
    drows = [td(f"{esc(P[p]['label'])} minus {names[ref]}", f"{spp(dd['visit_diff'])} {ci_pp(dd['visit_ci'])}", clear(dd['visit_ci']),
                f"{susd(dd['spend_diff'])} {ci_usd(dd['spend_ci'])}", clear(dd['spend_ci']))
             for ref, block in T2["diffs"].items() for p, dd in block.items()]
    dv = T2["diffs"]["vs_uplift_womens"]
    meaning = f'''<b>What it means.</b> The men's email to a <i>random</i> list ({spp(P['random_mens']['visit'])}) is close to the <i>targeted</i> women's list
({spp(P['uplift_womens']['visit'])}). The difference is {spp(dv['random_mens']['visit_diff'])} {ci_pp(dv['random_mens']['visit_ci'])}.
So choosing the email matters about as much as choosing the customers. The uplift models prefer the men's email for {pct(T2['share_customers_men_better'], 0)} of customers.
Among the good policies no gap is clear. Caution: one fold seed only.'''
    return f"""
<p><b>Question.</b> If the retailer could send <b>either</b> email to the same {pct(T2['q'])} of customers, which email should it send, and to whom?
This uses all {n0(T2['n'])} customers and all three arms. It extends the main question and does not replace it.</p>
<h3>How it works</h3>
<ol class="steps">
<li>Cross-fit one visit model per arm (no email, women's, men's). Fold seed {T2['fold_seed']}.</li>
<li>Each policy decides, for every customer: men's email, women's email or nothing. It contacts the top {pct(T2['q'])} in each fold.</li>
<li>Score each policy by <b>inverse-probability weighting (IPW)</b>: keep customers whose real random arm matches what the policy would send them, and weight each by 1 / (share of that arm). The weights are normalised (Hajek form).</li>
<li>Subtract the no-email result and divide by the share contacted. Result: extra visits and spend per contacted customer.</li>
<li>Bootstrap {n0(des['bootstrap_reps'])} times, stratified by arm, for intervals and paired differences.</li>
</ol>
<p>The buyer-category rule: past men's buyers get the men's email, everyone else gets the women's email, ranked by past spend.</p>
{table(["Policy", "Extra visits", "95% CI", "Extra spend", "95% CI", "Share sent men's email"], rows)}
{fig('two_email.png', 'Two-email decision on all customers, with 95% intervals')}
<h3>Paired differences</h3>
{table(["Comparison", "Visits [95% CI]", "", "Spend [95% CI]", ""], drows)}
{callout(meaning)}
<p>{FACT} The raw arms agree: the men's email arm visits at {pct(MENS['visit'], 2)} vs {pct(WOM['visit'], 2)} for the women's email and {pct(NONE['visit'], 2)} for no email (section 4).</p>"""


def s_robust():
    qg = cv["q_grid"]
    pols = ["random", "rfm", "rule_womens_history", "response", "t_learner", "x_learner"]
    rows = [td(f"{pct(qq, 0)}", *[pp(cv[p]['visit'][i]) for p in pols]) for i, qq in enumerate(qg)]
    srows = [td(f"{pct(qq, 0)}", *[usd(cv[p]['spend'][i]) for p in pols]) for i, qq in enumerate(qg)]
    orows = [td(esc(PNAME[p]), spp(sc[p]['visit_lift']), ci_pp(sc[p]['visit_ci']), f"{pp(sc[p]['repeat_visit_mean'])} pp",
                usd(sc[p]['spend_lift']), ci_usd(sc[p]['spend_ci'])) for p in ORDER]
    srow = []
    for p in ORDER:
        a, s_ = lg["policies"][p], sp["summary"][p]
        srow.append(td(esc(PNAME[p]), spp(a['visit_lift']), usd(a['spend_lift']), f"{pp(s_['visit_mean'])} pp",
                       f"{pp(s_['visit_min'])} to {pp(s_['visit_max'])}", usd(s_['spend_mean'])))
    bv, bs = sp["best_visit_counts"], sp["best_spend_counts"]
    cal = CF["calibration"]
    return f"""
<h3>1. Other caps</h3>
<p>The same evaluation at caps from {pct(qg[0], 0)} to {pct(qg[-1], 0)}. Bands are 95% intervals for RFM, the rule and the X-learner.</p>
{fig('uplift_at_q.png', 'Visit and spend lift inside the list at each cap')}
{details("Visit lift (pp) at each cap", table(["Cap"] + [SHORT[p] for p in pols], rows, "small"))}
{details("Spend lift at each cap", table(["Cap"] + [SHORT[p] for p in pols], srows, "small"))}
<p>{RES} RFM is at or below random on visits at {len(cv['rfm_at_or_below_random_visit'])} of {len(qg)} caps.
X-learner minus rule stays between {spp(min(cv['x_minus_rule_visit'][1:]))} and {spp(max(cv['x_minus_rule_visit'][1:]))} for caps of 10% and above.</p>
<h3>2. Why one 70/30 split is not enough</h3>
<p>A common shortcut is to train on 70% of customers and test on 30% once. We ran exactly that with seed 42 (top {n0(lg['k'])} of {n0(lg['test_n'])} test customers, about
{n0(lg['k'] / 2)} per arm per list) and then repeated it on {sp['n_other_seeds']} other seeds.</p>
{table(["Policy", "Seed 42 visit lift", "Seed 42 spend lift", f"Mean visit, {sp['n_other_seeds']} other seeds", "Range", "Mean spend"], srow)}
{fig('split_sensitivity.png', 'Visit lift on 21 different 70/30 splits. Circle = seed 42, bar = mean of the others')}
<ul>
<li>{RES} On seed 42 the X-learner scores {spp(lg['policies']['x_learner']['visit_lift'])} and looks like the winner. That split was its rank <b>{sp['seed42_x_learner_rank']} of {sp['n_other_seeds'] + 1}</b>, its luckiest.</li>
<li>On the other splits it beat RFM in {sp['x_beats_rfm_visit_count']} of {sp['n_other_seeds']} and the women's rule in {sp['x_beats_rule_visit_count']} of {sp['n_other_seeds']}.</li>
<li>Even on seed 42 the women's rule by history scored {spp(lg['policies']['rule_womens_history']['visit_lift'])}.</li>
<li>Lesson: with about 750 customers per arm per list, one split mostly measures luck. That is why the main analysis uses all customers, five folds, five seeds and paired intervals.</li>
</ul>
{details("Which policy came first on each split", table(["Policy", "Best on visits (splits)", "Best on spend (splits)"], [td(esc(PNAME[p]), bv[p], bs[p]) for p in bv]))}
<h3>3. The same list size as the single split, cross-fitted</h3>
<p>Cap {pct(des['single_split_q'])} ({n0(des['single_split_k'])} of {n0(des['single_split_test_n'])}), cross-fitted on all customers: {n0(des['selected_n_at_single_split_cap'])} selected.</p>
{table(["Policy", "Visit lift", "95% CI", f"Mean over {reps} seeds", "Spend lift", "95% CI"], orows)}
<h3>4. Calibration</h3>
<p>Calibration adjusts predicted probabilities so they match observed rates. It is a monotone map, so it <b>cannot change the order</b> of one model's scores and cannot change which customers that model picks.</p>
{table(["Setting", "Single model Brier", "Isotonic Brier"], [
    td("One 70/30 split, seed 42", f"{lg['calibration']['brier_uncalibrated']:.5f}", f"{lg['calibration']['brier_isotonic']:.5f}"),
    td("Cross-fitted, out of fold", f"{cal['brier_single_model']:.5f}", f"{cal['brier_isotonic_5model']:.5f}"),
])}
<p>Lower is better. The differences are tiny and change sign. The isotonic version also averages five models, so it mixes calibration with averaging.</p>
{fig('calibration.png', 'Calibration of predicted visit probability, emailed customers, out of fold')}
<h3>5. How much do the features explain?</h3>
<p>{RES} Out of fold, the visit models explain {pct(CF['r2_visit_out_of_fold'])} of the variation in visits
(emailed arm {pct(CF['r2_visit_by_arm']['treated'])}, not-emailed arm {pct(CF['r2_visit_by_arm']['control'])}). Visits are mostly unpredictable from these eight fields.
That caps what any model can do. It is also why regression adjustment of the evaluation (Arbour et al. 2026) would narrow our intervals only a little.</p>"""


def s_limits():
    return f"""
<ul class="limits">
<li>{RES} <b>Model vs rule is unresolved.</b> Separating them needs about {ss['by_model']['x_learner']['multiplier_for_2se']:.0f} times more customers for the X-learner and {ss['by_model']['t_learner']['multiplier_for_2se']:.0f} times for the T-learner.</li>
<li>{FACT} <b>No test over time.</b> One campaign from 2008 with a two-week window. We cannot check whether rankings hold for the next campaign.</li>
<li>{ASM} <b>Spend is not profit.</b> Margin, returns and email cost are not in the data.</li>
<li>{FACT} <b>An email, not a catalog.</b> Costlier channels or offers may behave differently.</li>
<li>{RES} <b>Little signal.</b> Features explain {pct(CF['r2_visit_out_of_fold'])} of visit variation.</li>
<li>{FACT} <b>Two weeks only.</b> No long-term value, repeat purchases or unsubscribes.</li>
<li>{RES} <b>Intervals do not include model noise.</b> That part is shown separately as the SD across fold seeds.</li>
<li>{RES} <b>The two-email results use one fold seed.</b></li>
<li>{RES} <b>Spend wins are not established.</b> Most spend differences are not clear.</li>
</ul>
<h3>What we would do next {SPEC}</h3>
<ul>
<li>Run a larger randomised pilot: women's rule vs the best model, with a no-email holdout, and record margin.</li>
<li>Test the men's email head to head with the women's email for the same customers.</li>
<li>Repeat over several campaigns to see whether rankings hold over time.</li>
</ul>"""


def s_brief():
    rows = [
        td("1. Establish the decision", "Organisation, opportunities, K, what good means, a ranking",
           f"Retailer, customers, cap of {pct(q)}, extra visits (primary) and spend (secondary). Seven rankings.", "3"),
        td("2. Dataset and formulation", "Real public data, what a row is, why this method fits",
           "A public randomised experiment. One row = one customer. Uplift fits because the cap should buy the email's effect, not likely visitors.", "4, 5"),
        td("3. Show whether it works", "Evidence not used for fitting, a meaningful baseline, what it can and cannot show, decision-time data",
           "Cross-fitting so every score is out of sample. RFM and two simple rules as baselines. Paired intervals. Pre-email features only. Limits listed.", "6, 7, 10, 11"),
        td("4. Compare two approaches", "Two ways to choose K, how the lists differ and why",
           "Uplift models vs the women's rule vs RFM. Profiles, overlap and the visits vs spend trade-off.", "7, 8"),
        td("Ground rule: public, documented data", "", "Source URL, file and MD5 given and checked.", "4"),
        td("Ground rule: no invented ground truth", "", "Outcomes are observed in a randomised experiment. Nothing is labelled by hand or by an AI tool.", "4"),
        td("Ground rule: one script reproduces every number", "", "run_all.py rebuilds everything. verify_numbers.py traces every slide number to results.json.", "16, 18"),
    ]
    g = [
        ("Is the outcome what the organisation values?",
         f"Not fully. Visits are a leading indicator. Spend is closer to value but {pct(o['share_zero_spend'])} of customers spend nothing, so it is noisy. Profit needs a margin, which we assume and vary."),
        ("Could a simple rule achieve much of the result?",
         f"Yes. This is our main finding. The women's rule by history gets {spp(rule['visit_lift'])} vs {spp(x['visit_lift'])} for the X-learner. Difference {spp(dx_rule['visit_diff'])} {ci_pp(dx_rule['visit_ci'])}."),
        ("What was known at decision time?",
         "Only the eight pre-email fields. Outcomes are never features. One 2008 campaign, so no test over time is possible."),
        ("Where could the method look fine but not help?",
         "Models clearly beat RFM, which would look like success. But they do not beat a one-line rule. One 70/30 split would also have crowned the X-learner. Spend wins are not established."),
    ]
    return f"""
<p>How each requirement of <code>Project_Brief.md</code> is met, and where the evidence is in this document.</p>
{table(["Requirement", "What it asks", "How we meet it", "Section"], rows)}
<h3>The four guiding questions, answered</h3>
{qa_block([(esc(a), b) for a, b in g])}"""


def s_deck():
    sp_rows = [td(*[esc(c) for c in r]) for r in speaker_rows()]
    body = ["<p><code>slides/prospect_selection.pptx</code>: 8 main slides for a 12-minute talk, then appendix slides for questions. Every number on them is checked against <code>outputs/results.json</code>.</p>",
            "<h3>Speaker split</h3>", table(["Slides", "Speaker", "Time", "Content"], sp_rows),
            "<p>To put names in place of Speaker 1, 2 and 3, edit <code>SPEAKERS</code> at the top of <code>slides/build_slides.py</code> and run <code>uv run python run_all.py</code>.</p>",
            "<h3>Every slide with its full speaker notes</h3><p>Click a slide to open its notes.</p>"]
    for num, label, title, notes, appx in deck_outline():
        tagx = ' <span class="pill no">appendix</span>' if appx else ""
        body.append(details(f"Slide {num}: {esc(title)}{tagx} <span class='muted'>{esc(label)}</span>", notes_html(notes)))
    return "".join(body)


def confusion():
    return [
        (f"The cap is {pct(q)}, so why is each list {n0(sel_n)} and not {n0(q * d['source_rows'])}?",
         f"{pct(q)} of all {n0(d['source_rows'])} customers is {n0(q * d['source_rows'])}. The main analysis uses only the two arms we compare ({n0(d['two_arm_n'])} customers), and {pct(q)} of that is {n0(sel_n)}. The share is what matters."),
        (f"Emailed customers on the RFM list visit at {pct(rfm['treated_visit_rate'])}. Why is its lift small?",
         f"The visit rate alone says nothing about the email. On the RFM list the not-emailed customers also visit a lot ({pct(rfm['control_visit_rate'])}). Lift is the gap: {pct(rfm['treated_visit_rate'])} minus {pct(rfm['control_visit_rate'])} = {spp(rfm['visit_lift'])}."),
        ("Percent or percentage points?",
         "Lift is in percentage points (pp): the difference between two rates. A move from 11% to 18% is +7 pp, not +7%."),
        ("Why does a random list get a positive lift?",
         f"The email works on average. A random list just measures that average: {spp(rnd['visit_lift'])}, close to the overall effect of {spp(o['visit_lift'])}. Good targeting should beat it."),
        ("Two intervals overlap, but the difference is clear. How?",
         f"Separate intervals ignore that both lists are scored on the same customers. The paired difference cancels shared noise. X-learner {ci_pp(x['visit_ci'])} and RFM {ci_pp(rfm['visit_ci'])} overlap, yet X-learner minus RFM is {spp(dx_rfm['visit_diff'])} {ci_pp(dx_rfm['visit_ci'])}. Always use the paired row."),
        ("Does not clear mean the two are equal?",
         "No. It means the data cannot tell them apart. The true gap could be positive, zero or negative within the interval."),
        ("Which number do we quote: the canonical value or the mean over seeds?",
         f"Quote the canonical value with its interval (for example X-learner {spp(x['visit_lift'])} {ci_pp(x['visit_ci'])}). For ranking claims use the mean over {reps} seeds, because one seed can reorder close policies. The T-learner is highest on seed 0 ({spp(t['visit_lift'])}) but its mean is {pp(t['repeat_visit_mean'])} pp."),
        ("The plain women's rule has the highest visit number. Why is it not our main rule?",
         f"Its order within women's buyers is random, so its result swings by seed (SD {pp(AT['rule_womens']['repeat_visit_sd'])} pp). The history version is deterministic (SD {pp(rule['repeat_visit_sd'])} pp). Their means are close ({pp(AT['rule_womens']['repeat_visit_mean'])} vs {pp(rule['repeat_visit_mean'])} pp)."),
        ("Is spend lift per emailed customer?",
         "No. It is per customer on the list, comparing the emailed and not-emailed groups. It is gross revenue over two weeks, not profit."),
        ("Is break-even cost the profit?",
         "No. It is the highest cost per email at which the list still breaks even, under an assumed margin. If the email costs less, the list makes money."),
        ("Stratifying folds on visit uses the outcome. Is that leakage?",
         "No. It only balances folds so each has a similar mix. Visit is never a feature and never used to rank. Every score still comes from models that never saw that customer."),
        ("Is cross-fitting the same as cross-validation for tuning?",
         "It uses folds the same way, but nothing is tuned. Each fold is used only to produce honest scores for evaluation."),
        ("Why choose the top q inside each fold and not overall?",
         "Each fold is scored by a different set of models whose scores may sit on different scales. Ranking within each fold keeps the comparison fair."),
        (f"If the models barely predict visits (R squared {pct(CF['r2_visit_out_of_fold'])}), how do they beat RFM?",
         "Ranking only needs the order to be somewhat right where it matters. Uplift targets the change caused by the email, which is a different question from predicting visits. RFM ignores the email entirely, so even a weak signal about the email's effect beats it."),
        ("Why does the T-learner have high visits but almost no spend?",
         "It picks people the email moves to visit, not people who buy. Visits and spend can point to different customers. That is the trade-off in section 8."),
        ("Does calibration improve the ranking?",
         "No. A monotone map keeps the order of one model's scores. It only matters for expected-value arithmetic."),
        ("Qini at the cap vs lift at the cap: which is which?",
         "Lift is extra visits per customer on the list. The Qini value is the running total of extra visits up to the cap, scaled to the emailed group. They answer per-customer vs total."),
        ("Are the two-email numbers comparable with the main table?",
         "Only roughly. They use all 64,000 customers, a different estimator (IPW) and one fold seed, and they are per contacted customer relative to no email. Compare policies within each table."),
        ("Why does the X-learner win on a 70/30 split but not here?",
         f"On seed 42 it does. That split was its luckiest of {sp['n_other_seeds'] + 1}. With about 750 customers per arm per list, one split mostly measures luck."),
        (f"Is {spp(dx_rfm['visit_diff'])} over RFM a big effect?",
         f"On {n0(sel_n)} customers it is about {n0(dx_rfm['visit_diff'] * sel_n)} more visits per campaign. In relative terms the X-learner list gets {x['visit_lift'] / rfm['visit_lift']:.1f} times RFM's lift."),
        ("What is the archive folder?",
         "archive/first_draft holds the team's first draft. Nothing in the final analysis uses it. Our single-split check with seed 42 reproduces its numbers exactly."),
    ]


def extra_qa():
    i50 = cv["q_grid"].index(0.5)
    out = [
        ("Why gradient boosting and not logistic regression or a neural network?",
         f"Boosted trees handle mixed numeric and category fields and interactions without manual work. With eight fields and R squared of {pct(CF['r2_visit_out_of_fold'])}, a bigger model has little to find. We chose not to compare model types on the evaluation data, to avoid selection."),
        ("Why five folds?",
         "Each model trains on 80% of customers, close to the full data, while every customer still gets an honest score. Five is a standard choice. We did not try others."),
        ("Why not use purchases (conversion) as the outcome?",
         f"Purchases are rare ({pct(o['conversion_rate_all'], 2)} of customers). There are about {o['visits_per_conversion']:.0f} visits per purchase, so models and comparisons on purchases would be far noisier."),
        ("How do you know the randomisation was real?",
         f"The data author ran it as a randomised test. We also checked balance: all {d['balance']['fields']} fields have SMD below 0.10 (largest {d['balance']['max_abs_smd']:.3f})."),
        ("Why bootstrap and not a formula for the interval?",
         "The bootstrap handles the very skewed spend distribution and gives paired differences directly by reusing the same draws for every policy."),
        ("What does share of draws above 0 mean?",
         f"The share of bootstrap samples in which the first policy beat the second. X-learner vs RFM on visits: {pct(dx_rfm['visit_share_draws_positive'], 0)}. X-learner vs the rule: {pct(dx_rule['visit_share_draws_positive'], 0)}."),
        ("How did you avoid trying things until something worked?",
         "Policies, settings, cap, folds and bootstrap were fixed in code before results. Every run and every later change is logged. The only fix after results (in the two-email rule) was an implementation error, and both versions are reported."),
        ("What would change your conclusion?",
         "A larger test in which a model beats the rule with a clear paired interval. Or a cost and margin that make spend, not visits, the right objective."),
        ("What if the margin is 30%, not 50%?",
         f"Break-even falls in proportion. RFM goes from {usd(be['rfm'][m]['est'])} to {usd(be['rfm']['0.3']['est'])} per email. Still well above a typical email cost."),
        ("The data is from 2008. Does it still matter?",
         "The method does not depend on the year. The specific effects may differ today, which is why we recommend a fresh pilot before acting."),
        ("Why only the women's email in the main analysis?",
         "The brief asks for one decision. One email vs no email is the cleanest version. The two-email extension (section 9) relaxes this."),
        ("Should the cap be larger?",
         f"The cap is a policy limit, not something the data sets. Lift per listed customer falls as the list grows (X-learner {spp(cv['x_learner']['visit'][0])} at 5%, {spp(cv['x_learner']['visit'][i50])} at 50%), but total extra visits still rise. Whether to email more depends on fatigue costs, which are not in the data."),
        ("Is targeting women's buyers unfair to men?",
         "This is a women's-merchandise email, so targeting past women's buyers is about relevance. The two-email extension shows men's buyers are better served by the men's email."),
        ("Why does the uplift model pick lower spenders than RFM?",
         "High spenders often visit without the email, so the email adds less for them. The uplift model looks for people whose behaviour changes."),
        ("What is the X-learner's advantage over the T-learner?",
         f"It models the effect directly, which can help when arms differ in size or the effect is simpler than the outcome. Here they are tied: {pp(x['repeat_visit_mean'])} vs {pp(t['repeat_visit_mean'])} pp on average."),
        ("Why does the men's email to random customers do so well?",
         f"In the raw data the men's email lifts visits more than the women's email ({100 * (MENS['visit'] - NONE['visit']):.1f} pp vs {100 * (WOM['visit'] - NONE['visit']):.1f} pp over no email). A stronger email can make up for weaker targeting."),
        ("Can anyone rerun this and get the same numbers?",
         "Yes. uv sync, then uv run python run_all.py. All randomness is seeded. The checker confirms every slide number."),
    ]
    return out


def s_confusion():
    return "<p>Things that are easy to misread, with the correct reading.</p>" + qa_block([(esc(a), b) for a, b in confusion()])


def s_qa():
    bank = qa_bank()
    ex = extra_qa()
    a = "".join(details(esc(qq), f"<p>{esc(aa)}</p>") for qq, aa in bank)
    b = "".join(details(esc(qq), f"<p>{esc(aa)}</p>") for qq, aa in ex)
    return f"""<p>Click a question to see the answer. Anyone on the team may be asked about any part.</p>
<h3>Core questions ({len(bank)}, also in <code>PRESENTER_NOTES.md</code>)</h3>{a}
<h3>Harder follow-ups ({len(ex)})</h3>{b}"""


def s_run():
    nouv = '''<p>macOS or Linux:</p><pre>python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run_all.py</pre>
<p>Windows (PowerShell):</p><pre>py -3.12 -m venv .venv
.venv\\Scripts\\python.exe -m pip install -r requirements.txt
.venv\\Scripts\\python.exe run_all.py</pre>'''
    return f"""
<p>You need <b>uv</b>, a Python project tool. It creates a private environment in the project folder (<code>.venv</code>) from a lock file, so everyone gets the same package versions.
Nothing is installed globally. Install it from <a href="https://docs.astral.sh/uv/">docs.astral.sh/uv</a>.</p>
<pre>git clone https://github.com/NatalTiger26/ML-BA-prospect-selection.git
cd ML-BA-prospect-selection
uv sync                      # once: create .venv with the locked versions
uv run python run_all.py     # everything, 2 to 4 minutes</pre>
<p>It ends with <code>All numbers trace to results.json</code> and <code>Saved .../PROJECT_GUIDE.html</code>. The numbers are identical on every run.</p>
<h3>What run_all.py does</h3>
<pre>data/hillstrom.csv
   |
prospect_selection.py   --&gt; outputs/results.json, CSV tables, PNG figures, canonical_scores.csv
   |
slides/build_slides.py  --&gt; slides/prospect_selection.pptx, PRESENTER_NOTES.md, outputs/slide_number_registry.json
   |
verify_numbers.py       --&gt; pass or fail
   |
make_guide.py           --&gt; PROJECT_GUIDE.html (this document)</pre>
{table(["I want to", "Command"], [
    td("Quick test (numbers differ, never present them)", "<code>uv run python run_all.py --quick</code>"),
    td("Redraw all figures in seconds, no model fitting", "<code>uv run python prospect_selection.py --figures-only</code>"),
    td("Rebuild slides and notes only", "<code>uv run python slides/build_slides.py</code>"),
    td("Rebuild this document only", "<code>uv run python make_guide.py</code>"),
    td("Check every slide number", "<code>uv run python verify_numbers.py</code>"),
    td("See all options", "<code>uv run python prospect_selection.py --help</code>"),
])}
<h3>Options of prospect_selection.py</h3>
{table(["Option", "Default", "Meaning"], [
    td("<code>--q</code>", f"{q}", "Contact cap as a share of customers"),
    td("<code>--folds</code>", str(des['folds']), "Cross-fitting folds"),
    td("<code>--repeats</code>", str(reps), "Number of fold seeds"),
    td("<code>--canonical-seed</code>", str(des['canonical_seed']), "Fold seed used for intervals and figures"),
    td("<code>--bootstrap-reps</code>", n0(des['bootstrap_reps']), "Bootstrap draws"),
    td("<code>--split-seeds</code>", str(sp['n_other_seeds']), "Other 70/30 splits for the single-split check"),
    td("<code>--margin</code>", str(econ['default_margin']), "Assumed margin for break-even"),
    td("<code>--skip-two-email</code>", "off", "Skip the two-email extension"),
    td("<code>--figures-only</code>", "off", "Redraw figures from saved outputs"),
    td("<code>--quick</code>", "off", "Fewer repeats and draws, for testing"),
    td("<code>--output-dir</code>", "outputs", "Where to write. Use a scratch folder for experiments"),
])}
{details("No uv? Use plain Python 3.12", nouv)}
<h3>Experiments without touching the real outputs</h3>
<pre>uv run python prospect_selection.py --q 0.3 --skip-two-email --output-dir scratch_q30
uv run python prospect_selection.py --margin 0.4 --output-dir scratch_m40</pre>
<p>Delete scratch folders afterwards. The slides always read from <code>outputs/</code>.</p>"""


def s_check():
    return """
<p>Independent checks using only the saved files. Paste into a terminal in the project folder.</p>
<h3>Recompute the main table from one row per customer</h3>
<pre>uv run python - &lt;&lt;'EOF'
import pandas as pd
d = pd.read_csv("outputs/canonical_scores.csv")
for p in ["random", "rfm", "rule_womens_history", "t_learner", "x_learner"]:
    s = d[d[f"selected_{p}"] == 1]
    em, no = s[s.treatment == 1], s[s.treatment == 0]
    print(p, round(100*(em.visit.mean()-no.visit.mean()), 2), "pp", round(em.spend.mean()-no.spend.mean(), 2), "$")
EOF</pre>
<h3>See that each list is the top q inside each fold</h3>
<pre>uv run python -c "import pandas as pd; d=pd.read_csv('outputs/canonical_scores.csv'); print(d.groupby('fold').selected_x_learner.agg(['size','sum']))"</pre>
<h3>Effect of each email in the raw data</h3>
<pre>uv run python -c "import pandas as pd; print(pd.read_csv('data/hillstrom.csv').groupby('segment')[['visit','conversion','spend']].mean())"</pre>
<h3>Print any stored number</h3>
<pre>uv run python -c "import json; r=json.load(open('outputs/results.json')); print(r['crossfit']['at_cap']['x_learner'])"</pre>
<p>Section 18 lists where the headline numbers live in results.json.</p>"""


def s_code():
    a = [
        ("parse_args", "Command-line options (table in section 16)."),
        ("md5sum, load_data, two_arm", "Read the CSV, check its MD5, add the treatment flag, keep the women's-email and no-email arms."),
        ("make_classifier, make_regressor", "The fixed HGB settings."),
        ("transform_features", "One-hot encode the three category fields, fitted on the training fold only."),
        ("fit_and_score", "Fit every model on the training rows and score the test rows. Returns all policy scores."),
        ("crossfit_scores, ranks_for", "Five-fold cross-fitting for one fold seed. Ranks each policy within each fold with a seeded tie-break."),
        ("within_group_rank, select_mask", "Rank inside each fold and mark the top q."),
        ("lift, cell_summary", "Emailed minus not-emailed visit and spend inside a list, with counts and rates."),
        ("bootstrap_lifts, ci", "Stratified bootstrap for all policies on the same draws, and percentile intervals."),
        ("qini_curve, covariate_balance, profile", "Qini curve, SMD balance table, list profiles."),
        ("single_split", "The one 70/30 split check (seed 42 and others)."),
        ("save_* functions", "One per figure: curves, Qini, trade-off, split sensitivity, balance, calibration, two-email."),
        ("run_main", "The main analysis: repeats, bootstrap, differences, curves, profiles, money, sample size, calibration, R squared, single-split check, CSV tables."),
        ("run_two_email, ipw_value", "Three-arm cross-fitting and the IPW evaluation of two-email policies."),
        ("redraw_figures", "Rebuild every figure from saved results (the --figures-only mode)."),
        ("main", "Runs everything and writes results.json."),
    ]
    b = [
        ("pp, spp, usd, susd, ci_pp, ci_usd, n0, pct, num", "Number formatters. Each records the printed number in a registry for the checker."),
        ("box, text, header, tag, footer, metric_card, picture, table", "Drawing helpers."),
        ("Deck.s1_decision to s8_limits", "The eight main slides, each with speaker notes."),
        ("Deck.s7_two_email, s7_robustness", "Slide 7 is the two-email extension when it was run. Robustness across caps then moves to the appendix."),
        ("Deck.a_single_split, a_calibrated, a_qini, a_profiles", "Appendix slides."),
        ("presenter_md", "Writes PRESENTER_NOTES.md: timing, talking points and the Q&A bank."),
    ]
    paths = [
        ("X-learner visit lift at the cap", spp(x['visit_lift'], 2), "crossfit.at_cap.x_learner.visit_lift"),
        ("Its 95% interval", ci_pp(x['visit_ci'], 2), "crossfit.at_cap.x_learner.visit_ci"),
        ("X-learner minus RFM", spp(dx_rfm['visit_diff'], 2), "crossfit.diffs.vs_rfm.x_learner.visit_diff"),
        ("X-learner minus the rule", spp(dx_rule['visit_diff'], 2), "crossfit.diffs.vs_rule_womens_history.x_learner.visit_diff"),
        ("RFM spend lift", usd(rfm['spend_lift']), "crossfit.at_cap.rfm.spend_lift"),
        ("RFM break-even at 50% margin", usd(be['rfm'][m]['est']), "crossfit.economics.break_even.rfm.0.5.est"),
        ("Sample-size multiplier, X-learner", f"{ss['by_model']['x_learner']['multiplier_for_2se']:.1f}", "crossfit.sample_size.by_model.x_learner.multiplier_for_2se"),
        ("Seed 42 rank of the X-learner", str(sp['seed42_x_learner_rank']), "split_sensitivity.seed42_x_learner_rank"),
        ("R squared of visit models", pct(CF['r2_visit_out_of_fold']), "crossfit.r2_visit_out_of_fold"),
    ]
    if T2:
        paths.append(("Two-email, random men's email", spp(T2['policies']['random_mens']['visit']), "two_email.policies.random_mens.visit"))
    return f"""
<p>Where each piece of logic lives, so anyone can find and check it.</p>
<h3>prospect_selection.py (the analysis)</h3>
{table(["Function", "What it does"], [td(f"<code>{esc(n)}</code>", esc(w)) for n, w in a])}
<h3>slides/build_slides.py (deck and notes)</h3>
{table(["Function", "What it does"], [td(f"<code>{esc(n)}</code>", esc(w)) for n, w in b])}
<h3>verify_numbers.py (the checker)</h3>
<p>Reads every text box and speaker note in the deck plus PRESENTER_NOTES.md. Each number must (1) have been printed by one of the formatters, which catches hand-typed numbers,
and (2) match a value in results.json after rounding. A short list of design constants (5 folds, 95% intervals, the year 2008) is allowed. It also rejects semicolons and em dashes in the prose. Exit code 1 on any failure.</p>
<h3>Where the headline numbers live in results.json</h3>
{table(["Number", "Value", "Path"], [td(a_, b_, f"<code>{c_}</code>") for a_, b_, c_ in paths])}"""


def s_log():
    return f"""
<h3>Fixed before any result was seen</h3>
<ul>
<li>Population, cap, folds, fold seeds, canonical seed, bootstrap scheme and number of draws.</li>
<li>The seven policies plus Calibrated EV, and all model settings. No tuning.</li>
<li>Margin of 50% with 30% and 60% as sensitivity.</li>
<li>The single-split check (seed 42 and {sp['n_other_seeds']} others).</li>
<li>For the two-email extension: three-arm cross-fitting, IPW with empirical arm shares, the same cap and bootstrap.</li>
</ul>
<h3>Changed after seeing results</h3>
{table(["Change", "Why", "Effect"], [
    td("Figure labels, legends, a mean bar", "Readability", "Display only"),
    td("Sample size reported for every model", "Showing only the best-looking model would pick the most favourable comparison", "More rows, no number changed"),
    td("Stored values for slide text (for example visits per purchase)", "So no slide number is typed by hand", "None"),
    td("Two-email buyer-category rule fixed", "Implementation error: only men's-only buyers got the men's email. The rule says all men's buyers do.", "Rule went from +7.44 to +8.69 pp. Both reported"),
    td("Paired differences vs random men's email", "It scored close to the targeted lists", "Display only"),
    td("Files renamed to final names, first draft archived", "One clean final version", "Full rerun, no number changed"),
])}
<h3>Considered and not done</h3>
<ul>
<li>Choosing logistic regression vs HGB by inner-fold Qini. Features explain little, and a selection step adds risk.</li>
<li>Regression adjustment of the evaluation. Listed as a limit. It would narrow intervals only a little.</li>
<li>Training models on spend. Spend is too sparse.</li>
</ul>
<p>The full log is <code>outputs/variants_tried.md</code>.</p>
<h3>Checklist before presenting</h3>
<ul>
<li>Open the .pptx in PowerPoint and check fonts and plus signs. (LibreOffice swaps the Aptos font and may show plus signs as stars.)</li>
<li>Put names in place of Speaker 1, 2 and 3 and rebuild.</li>
<li>Read sections 13 to 15 together. Everyone may be asked about any part.</li>
</ul>"""


def s_files():
    rows = [
        ("PROJECT_GUIDE.html", "This document."),
        ("README.md", "Short front page for GitHub: how to run, data, layout."),
        ("Project_Brief.md", "The course brief."),
        ("data/hillstrom.csv", f"The raw public data. MD5 {d['md5']}."),
        ("prospect_selection.py", "The whole analysis. Writes outputs/."),
        ("slides/build_slides.py", "Builds the deck and PRESENTER_NOTES.md from results."),
        ("slides/prospect_selection.pptx", "The presentation."),
        ("PRESENTER_NOTES.md", "Talking points, timing and Q&A, generated with the deck."),
        ("verify_numbers.py", "Checks every slide number traces to results.json."),
        ("run_all.py", "Runs everything in order."),
        ("make_guide.py", "Builds this document."),
        ("pyproject.toml, uv.lock, .python-version, requirements.txt", "Environment definition. Python 3.12, numpy, pandas, scikit-learn, matplotlib, python-pptx."),
        ("outputs/results.json", "Every number."),
        ("outputs/canonical_scores.csv", "One row per customer (canonical repeat): fold, arm, outcomes, every policy's score, rank and selected flag. About 14 MB."),
        ("outputs/shortlist_metrics_at_cap.csv", "The main results table."),
        ("outputs/shortlist_metrics_single_split_cap.csv", "Results at the single-split list size."),
        ("outputs/paired_differences.csv", "All paired comparisons."),
        ("outputs/uplift_at_q.csv", "Lift at each cap."),
        ("outputs/shortlist_profiles.csv, outputs/jaccard.csv", "Who is on each list, and overlap."),
        ("outputs/single_split_seed42.csv, outputs/split_sensitivity.csv", "The single-split check."),
        ("outputs/two_email_policies.csv", "Two-email results."),
        ("outputs/covariate_balance.csv", "Balance table."),
        ("outputs/*.png", "All figures in this document."),
        ("outputs/slide_number_registry.json", "Every number the slide builder printed. Used by the checker."),
        ("outputs/variants_tried.md", "Research log (section 19)."),
        ("archive/first_draft/", "The team's first draft, kept for the record. Not used by anything above."),
    ]
    return table(["File", "What it is"], [td(f"<code>{esc(n)}</code>", esc(w)) for n, w in rows])


GLOSSARY = [
    ("Arm", "One random group: no email, men's email or women's email."),
    ("RCT (randomised controlled trial)", "People are assigned to groups at random, so groups differ only by chance and by the treatment."),
    ("Treated / emailed", "Got the women's email (main analysis)."),
    ("Control / not emailed", "Got no email."),
    ("Visit", "Visited the website within two weeks. Primary outcome."),
    ("Conversion", "Bought within two weeks."),
    ("Spend", "Dollars spent in two weeks. Gross revenue, not profit."),
    ("Cap q", "Maximum share of customers the retailer may email. 15.6% here."),
    ("K", "The brief's name for the limit. K = q x number of customers."),
    ("Policy", "A rule or model that ranks customers. The top q get the email."),
    ("List / shortlist", "The customers a policy picks."),
    ("Lift", "Inside a list: mean outcome of emailed minus mean outcome of not emailed. The email's effect on that list."),
    ("pp (percentage points)", "A difference between two percentages. 15% minus 10% = 5 pp."),
    ("Response model", "Predicts the chance of visiting if emailed. Favours people who would visit anyway."),
    ("Uplift model", "Predicts the change in visit chance caused by the email."),
    ("CATE", "Conditional average treatment effect: the uplift for customers with given features."),
    ("T-learner", "Uplift from two models, one per arm. Score = difference."),
    ("X-learner", "Uplift model that imputes each customer's missing outcome, then models the difference."),
    ("RFM", "Recency, frequency, monetary. A classic marketing ranking. Here: past 12-month spend."),
    ("HGB", "HistGradientBoosting, a tree-boosting model in scikit-learn."),
    ("One-hot encoding", "Turning a category (for example Web, Phone) into separate 1/0 columns."),
    ("Isotonic calibration", "A monotone adjustment of predicted probabilities so they match observed rates."),
    ("Brier score", "Mean squared error of predicted probabilities. Lower is better."),
    ("Cross-fitting", "Score each fold with models trained on the other folds, so no customer is scored by a model that saw them."),
    ("Fold", "One of the equal parts the data is split into."),
    ("Stratified split", "A split that keeps the mix of key groups the same in every part."),
    ("Fold seed / repeat", "The random number that decides the fold split. Different seeds give different splits."),
    ("Canonical repeat", "The fold seed used for intervals and figures (seed 0)."),
    ("Bootstrap", "Resample the data with replacement many times and recompute. The spread shows uncertainty."),
    ("95% interval (CI)", "A range of plausible values. If it includes 0, we cannot say the effect or difference is real."),
    ("Paired difference", "Two policies compared on the same bootstrap samples. Sharper than comparing separate intervals."),
    ("SD (standard deviation)", "How spread out values are. Here: how much a result moves across fold seeds."),
    ("SE (standard error)", "The SD of an estimate across bootstrap samples: its uncertainty."),
    ("z", "Difference divided by its SE. About 2 or more usually counts as clear."),
    ("Jaccard overlap", "Customers in both lists divided by customers in either. 1 = identical."),
    ("Profile", "Average features of the customers on a list."),
    ("Qini curve", "Running total of extra visits as you email more customers in ranked order."),
    ("SMD", "Standardised mean difference between arms. Below 0.10 means they look alike."),
    ("Margin", "Share of revenue left after the cost of goods. Not in the data. Assumed 50%."),
    ("Break-even cost", "Margin x spend lift. The most one email can cost without losing money."),
    ("IPW (inverse-probability weighting)", "Scores a policy using customers whose random arm matched the policy's choice, weighted by 1 / arm share."),
    ("Hajek estimator", "IPW with weights normalised to sum to one. More stable."),
    ("R squared", "Share of outcome variation the features explain."),
    ("Regression adjustment", "Using features to reduce noise when comparing groups. Helps only if features predict the outcome well."),
    ("Out of fold", "Predictions made by models that did not train on that row."),
    ("Leakage", "Using information at training or ranking time that would not be known at decision time."),
    ("Seed", "A fixed starting number for randomness. Same seed, same result."),
    ("uv", "A Python tool that builds a project-local environment from a lock file."),
]


def s_glossary():
    return "<dl>" + "\n".join(f"<dt>{esc(a)}</dt><dd>{esc(b)}</dd>" for a, b in GLOSSARY) + "</dl>"


# ============================================================================ page
CSS = """
:root{--bg:#f6f7f9;--card:#ffffff;--ink:#17202b;--muted:#5b6675;--line:#e2e6eb;--accent:#0b6e99;--accent2:#c2570c;
--good:#0a7a4f;--goodbg:#e2f4ea;--warn:#8f5400;--warnbg:#fcefdb;--hl:#fff6dc;--code:#eef1f5;--navbg:#ffffff;--qa:#f0f5f9}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#10151c;--card:#171f29;--ink:#e6ebf1;--muted:#9aa7b6;
--line:#29333f;--accent:#62b6e3;--accent2:#ff9a52;--good:#63d6a3;--goodbg:#143126;--warn:#f2b762;--warnbg:#382912;--hl:#2a2614;--code:#212a35;--navbg:#141b24;--qa:#1b2531}}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.layout{display:grid;grid-template-columns:260px minmax(0,1fr);gap:24px;max-width:1320px;margin:0 auto;padding:20px 16px 80px}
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
.lead{font-size:17px}
.muted{color:var(--muted);font-weight:400}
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
.nw{white-space:nowrap}
.src{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px;opacity:.8}
.callout{background:var(--goodbg);border-radius:10px;padding:12px 16px;margin:12px 0}
.callout ul{margin:6px 0}
.qa{background:var(--qa);border-radius:10px;padding:10px 14px;margin:10px 0}
.qa .q{font-weight:700;margin:0 0 4px}
.qa p{margin:4px 0}
.pill{display:inline-block;font-size:12px;font-weight:600;padding:1px 8px;border-radius:999px;white-space:nowrap}
.pill.yes{background:var(--goodbg);color:var(--good)}
.pill.no{background:var(--warnbg);color:var(--warn)}
.tag{display:inline-block;font-size:10.5px;font-weight:700;padding:1px 7px;border-radius:4px;margin-right:4px;color:#fff;vertical-align:middle}
.t-fact{background:#3b7bd8}.t-result{background:#0a8f76}.t-assume{background:#b27300}.t-spec{background:#c8503f}
code,pre{font-family:ui-monospace,Menlo,Consolas,monospace;background:var(--code);border-radius:6px}
code{padding:1px 5px;font-size:13px;overflow-wrap:anywhere}
pre{padding:12px 14px;overflow-x:auto;font-size:13px;line-height:1.5}
dl{display:grid;grid-template-columns:minmax(150px,230px) 1fr;gap:6px 16px;margin:8px 0}
dt{font-weight:600}dd{margin:0}
details{border:1px solid var(--line);border-radius:8px;padding:8px 12px;margin:8px 0}
details summary{cursor:pointer;font-weight:600;color:var(--accent)}
.det{padding-top:6px}
.steps{counter-reset:s;list-style:none;padding:0}
.steps li{counter-increment:s;position:relative;padding:5px 0 5px 38px}
.steps li::before{content:counter(s);position:absolute;left:0;top:5px;width:26px;height:26px;border-radius:50%;background:var(--accent);color:#fff;font-weight:700;font-size:14px;display:flex;align-items:center;justify-content:center}
ol.findings li{margin:6px 0}
ul.limits li{margin:6px 0}
.top{text-align:right;font-size:13px;margin:12px 0 0}.top a{color:var(--muted)}
footer{color:var(--muted);font-size:13px;margin-top:24px}
@media (max-width:900px){.layout{grid-template-columns:1fr}aside{position:static;max-height:none}}
@media (max-width:640px){dl{grid-template-columns:1fr}dd{margin-bottom:8px}h1{font-size:25px}section{padding:16px 14px}}
@media print{aside{display:none}.layout{display:block}}
"""

PARTS = [
    ("The answer", [("summary", "1. Summary and recommendation", s_summary), ("howto", "2. How to read this document", s_howto)]),
    ("The question and the data", [("decision", "3. The decision", s_decision), ("data", "4. The data", s_data),
                                   ("policies", "5. The policies", s_policies)]),
    ("Method and results", [("method", "6. How we test them", s_method), ("results", "7. Main results", s_results),
                            ("lists", "8. Who gets picked, and money", s_lists), ("twoemail", "9. Two-email extension", s_two_email),
                            ("robust", "10. Robustness checks", s_robust), ("limits", "11. What we cannot claim", s_limits)]),
    ("Presenting", [("brief", "12. How we meet the brief", s_brief), ("deck", "13. The slides and speaker notes", s_deck),
                    ("confusion", "14. Points of confusion", s_confusion), ("qa", "15. Questions we may be asked", s_qa)]),
    ("Reproducing", [("run", "16. How to run everything", s_run), ("check", "17. Check any number yourself", s_check),
                     ("code", "18. The code, function by function", s_code), ("log", "19. Research log and checklist", s_log),
                     ("files", "20. Every file", s_files), ("glossary", "21. Glossary", s_glossary)]),
]


def build():
    nav, body = [], []
    for part, secs in PARTS:
        nav.append(f"<b>{esc(part)}</b>")
        body.append(f'<div class="part">{esc(part)}</div>')
        for id_, title, fn in secs:
            nav.append(f'<a href="#{id_}">{esc(title)}</a>')
            body.append(f'<section id="{id_}"><h2>{esc(title)}</h2>{fn()}<p class="top"><a href="#top">Back to top</a></p></section>')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Prospect Selection Guide</title><style>{CSS}</style></head><body id="top">
<div class="layout">
<aside><b>Contents</b>{''.join(nav)}</aside>
<main>
<header>
<h1>Who should get the women's email?</h1>
<p class="sub">Prospect selection under a contact cap. ML for Business Analytics team project. The complete project document: the question, method, every result, limits,
slides with speaker notes, points of confusion and likely questions. Every number is read from <code>outputs/results.json</code>.</p>
</header>
{''.join(body)}
<footer>Generated by <code>make_guide.py</code>. Analysis run time {R['meta']['run_seconds']} s.
Data: Kevin Hillstrom, MineThatData E-Mail Analytics and Data Mining Challenge (2008), {esc(d['source'])}.</footer>
</main></div></body></html>
"""


if __name__ == "__main__":
    (ROOT / "PROJECT_GUIDE.html").write_text(build(), encoding="utf-8")
    print(f"Saved {ROOT / 'PROJECT_GUIDE.html'}")
