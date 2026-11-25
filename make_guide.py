"""Write PROJECT_GUIDE.html: a plain-language guide to the whole project.

Every number on the page is read from outputs_v2/results.json. Figures are embedded,
so the single HTML file can be opened anywhere or shared.

    uv run python make_guide.py
"""

from __future__ import annotations

import base64
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs_v2"
R = json.loads((OUT / "results.json").read_text(encoding="utf-8"))
CF = R["crossfit"]
AT = CF["at_cap"]
POL = R["design"]["policies"]
T2 = R.get("tier2")


# ----------------------------------------------------------------------------- formatting
def pp(x, d=1):
    return f"{100 * x:.{d}f}"


def spp(x, d=1):
    return f"{100 * x:+.{d}f} pp"


def usd(x, d=2):
    return f"-${abs(x):,.{d}f}" if x < 0 else f"${x:,.{d}f}"


def ci_pp(c, d=1):
    return f"[{pp(c[0], d)}, {pp(c[1], d)}]"


def ci_usd(c):
    return f"[{usd(c[0])}, {usd(c[1])}]"


def pct(x, d=1):
    return f"{100 * x:.{d}f}%"


def n0(x):
    return f"{x:,.0f}"


def esc(s):
    return html.escape(str(s))


def img(name, alt):
    data = base64.b64encode((OUT / name).read_bytes()).decode()
    return f'<figure><img src="data:image/png;base64,{data}" alt="{esc(alt)}"><figcaption>{esc(alt)} <span class="src">outputs_v2/{name}</span></figcaption></figure>'


def includes_zero(c):
    return c[0] <= 0 <= c[1]


def verdict(c):
    return '<span class="pill no">not clear</span>' if includes_zero(c) else '<span class="pill yes">clear</span>'


# ----------------------------------------------------------------------------- derived values
d = R["data"]
o = d["overall"]
q = R["design"]["q"]
sel_n = R["design"]["selected_n_at_cap"]
rule, x, t, rfm, rnd = (AT[k] for k in ("rule_womens_history", "x_learner", "t_learner", "rfm", "random"))
dx_rule = CF["diffs"]["vs_rule_womens_history"]["x_learner"]
dt_rule = CF["diffs"]["vs_rule_womens_history"]["t_learner"]
dx_rfm = CF["diffs"]["vs_rfm"]["x_learner"]
drule_rfm = CF["diffs"]["vs_rfm"]["rule_womens_history"]
ss = CF["sample_size"]["by_model"]
econ = CF["economics"]
m = str(econ["default_margin"])
be = econ["break_even"]
sp = R["split_sensitivity"]
lg = R["legacy"]
pr = CF["profiles"]
jac = CF["jaccard"]
comp = CF["composition"]
reps = R["design"]["repeats"]

ORDER = ["random", "rfm", "rule_womens", "rule_womens_history", "response", "t_learner", "x_learner", "calibrated_ev"]


def results_rows():
    rows = []
    for p in ORDER:
        a = AT[p]
        cls = ' class="hl"' if p in ("rule_womens_history", "x_learner") else ""
        rows.append(
            f"<tr{cls}><td>{esc(POL[p])}</td><td>{spp(a['visit_lift'])}</td><td>{ci_pp(a['visit_ci'])}</td>"
            f"<td>{pp(a['repeat_visit_mean'])} ± {pp(a['repeat_visit_sd'])}</td>"
            f"<td>{usd(a['spend_lift'])}</td><td>{ci_usd(a['spend_ci'])}</td></tr>"
        )
    return "\n".join(rows)


def diff_rows():
    out = []
    pairs = [
        ("X-learner vs RFM", CF["diffs"]["vs_rfm"]["x_learner"]),
        ("Women's rule vs RFM", drule_rfm),
        ("T-learner vs RFM", CF["diffs"]["vs_rfm"]["t_learner"]),
        ("X-learner vs women's rule", dx_rule),
        ("T-learner vs women's rule", dt_rule),
        ("Response model vs women's rule", CF["diffs"]["vs_rule_womens_history"]["response"]),
    ]
    for name, dd in pairs:
        out.append(
            f"<tr><td>{name}</td><td>{spp(dd['visit_diff'])} {ci_pp(dd['visit_ci'])}</td><td>{verdict(dd['visit_ci'])}</td>"
            f"<td>{usd(dd['spend_diff'])} {ci_usd(dd['spend_ci'])}</td><td>{verdict(dd['spend_ci'])}</td></tr>"
        )
    return "\n".join(out)


def profile_rows():
    out = []
    lab = dict(POL, all_customers="All customers")
    for p in ["all_customers", "random", "rfm", "rule_womens_history", "response", "t_learner", "x_learner"]:
        v = pr[p]
        out.append(
            f"<tr><td>{esc(lab[p])}</td><td>{usd(v['history_mean'], 0)}</td><td>{v['recency_mean']:.1f}</td>"
            f"<td>{v['womens_buyer_pct']:.1f}%</td><td>{v['mens_buyer_pct']:.0f}%</td><td>{v['newbie_pct']:.0f}%</td>"
            f"<td>{v['multichannel_pct']:.0f}%</td></tr>"
        )
    return "\n".join(out)


def be_rows():
    out = []
    for p in ["rfm", "rule_womens_history", "x_learner", "t_learner"]:
        cells = "".join(f"<td>{usd(be[p][str(mg)]['est'])}</td>" for mg in econ["margins"])
        b = be[p][m]
        out.append(f"<tr><td>{esc(POL[p])}</td>{cells}<td>{ci_usd((b['lo'], b['hi']))}</td></tr>")
    return "\n".join(out)


def legacy_rows():
    out = []
    for p in ["rfm", "rule_womens_history", "response", "t_learner", "x_learner"]:
        a, s = lg["policies"][p], sp["summary"][p]
        out.append(f"<tr><td>{esc(POL[p])}</td><td>{spp(a['visit_lift'])}</td><td>{pp(s['visit_mean'])} pp</td>"
                   f"<td>{pp(s['visit_min'])} to {pp(s['visit_max'])}</td></tr>")
    return "\n".join(out)


def t2_section():
    if not T2:
        return "<p>The two-email extension was not run. Run without <code>--skip-tier2</code>.</p>"
    P = T2["policies"]
    dv = T2["diffs"]["vs_uplift_womens"]
    dr = T2["diffs"]["vs_rule_buyer_category"]
    rows = []
    for k in ["uplift_mens", "uplift_best_email", "rule_buyer_category", "uplift_womens", "random_mens", "random_womens"]:
        s = P[k]
        rows.append(f"<tr><td>{esc(s['label'])}</td><td>{spp(s['visit'])} {ci_pp(s['visit_ci'])}</td>"
                    f"<td>{usd(s['spend'])} {ci_usd(s['spend_ci'])}</td><td>{pct(s['share_sent_mens'], 0)}</td></tr>")
    return f"""
<p>Question: if the retailer could send <b>either</b> email to the same {pct(T2['q'])} of customers, which email, and to whom?
This uses all {n0(T2['n'])} customers and all three arms. Each policy decides, per customer, men's email, women's email or nothing.</p>
<p>How it is scored: <b>inverse-probability weighting (IPW)</b>. Each arm had about a third of customers, at random.
For a policy, we keep the customers whose real random arm matches what the policy would have sent them, and reweight them by 1 / (share of that arm).
That estimates what would happen if the policy were used on everyone. We subtract the no-email result and divide by the share contacted.</p>
<table><thead><tr><th>Policy</th><th>Extra visits per contacted customer [95% CI]</th><th>Extra spend [95% CI]</th><th>Share sent men's email</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
{img('two_email.png', 'Two-email decision on all customers')}
<div class="callout"><b>What it means.</b> The men's email sent to a <i>random</i> list scores {spp(P['random_mens']['visit'])},
close to the <i>targeted</i> women's-email list at {spp(P['uplift_womens']['visit'])}
(difference {spp(dv['random_mens']['visit_diff'])} {ci_pp(dv['random_mens']['visit_ci'])}, {verdict(dv['random_mens']['visit_ci'])}).
So <b>which email you send matters about as much as who gets it</b>. Among the good policies no gap is clear.
Example: targeted men's list minus the simple buyer-category rule = {spp(dr['uplift_mens']['visit_diff'])} {ci_pp(dr['uplift_mens']['visit_ci'])}.
Caution: one fold seed only.</div>"""


GLOSSARY = [
    ("RCT (randomised controlled trial)", "Customers were assigned to groups at random. So groups differ only by chance and by the email. Any outcome gap is caused by the email."),
    ("Arm", "One of the random groups: no email, men's email, women's email."),
    ("Treated / emailed / control", "Treated = got the women's email. Control = got no email."),
    ("Visit", "Customer visited the website within two weeks. Our main outcome."),
    ("Spend", "Dollars spent in the two weeks. Gross revenue, not profit."),
    ("Cap q", "Maximum share of customers the retailer may email. Default 15.6% = 10,000 of 64,000."),
    ("Policy", "A rule or model that ranks customers. The top q get the email."),
    ("Shortlist / list", "The customers a policy selects."),
    ("Lift", "Inside a list: average outcome of emailed customers minus average outcome of not-emailed customers. This is the causal effect of the email on that list."),
    ("pp (percentage points)", "Difference between two percentages. 15% minus 10% = 5 pp."),
    ("Response model", "Predicts P(visit if emailed). Favours people likely to visit anyway."),
    ("Uplift model", "Predicts P(visit if emailed) minus P(visit if not emailed). The extra visits caused by the email."),
    ("T-learner", "Uplift model with two separate models, one per arm. Score = difference of their predictions."),
    ("X-learner", "Uplift model from v1. Fills in each customer's missing outcome with the other arm's model, then learns the difference."),
    ("RFM", "Classic marketing rule. Here: rank by past 12-month spend."),
    ("Women's rule (by history)", "Past women's-merchandise buyers first, then by past spend. One line of logic."),
    ("HGB", "HistGradientBoosting, the tree model used for all models. Same settings as v1. Not tuned."),
    ("Cross-fitting", "Split customers into 5 folds. Score each fold with models trained on the other 4. Every customer is scored by a model that never saw them."),
    ("Fold seed / repeat", "The random split into folds. We repeat with 5 different splits and report mean and SD."),
    ("Bootstrap", "Resample customers with replacement many times and recompute. The spread gives the uncertainty."),
    ("95% CI (confidence interval)", "Range of plausible values. If it includes 0, we cannot say the effect or difference is real."),
    ("Paired difference", "Two policies compared on the same bootstrap samples. Sharper than comparing two separate intervals."),
    ("SD", "Standard deviation. Here: how much a result moves across fold seeds."),
    ("Jaccard overlap", "Shared customers divided by customers in either list. 1 = identical lists, 0 = no overlap."),
    ("Break-even cost", "Margin x spend lift. The most you could pay per email and not lose money."),
    ("Margin", "Share of revenue that is profit after product cost. Not in the data. We assume 50%."),
    ("Qini curve", "Cumulative extra visits as you email more and more customers in ranked order."),
    ("SMD", "Standardised mean difference between arms. Below 0.10 means the arms look alike."),
    ("Brier score", "Accuracy of predicted probabilities. Lower is better."),
    ("Calibration", "Adjusting predicted probabilities so they match observed rates. Does not change the ranking of one model."),
    ("IPW", "Inverse-probability weighting. Scores a policy using customers whose random arm matched the policy's choice."),
    ("R squared", "Share of variation in visits the features explain. Here very small."),
]


def glossary():
    return "\n".join(f"<dt>{esc(a)}</dt><dd>{esc(b)}</dd>" for a, b in GLOSSARY)


# ----------------------------------------------------------------------------- page
CSS = """
:root{--bg:#f7f8fa;--card:#ffffff;--ink:#17202b;--muted:#5b6675;--line:#e3e7ec;--accent:#0b6e99;--accent2:#d55e00;
--good:#0a7a4f;--goodbg:#e3f5ec;--warn:#9a5b00;--warnbg:#fdf1de;--hl:#fff7e0;--code:#eef1f5}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#11161d;--card:#18202a;--ink:#e6ebf1;--muted:#9aa7b6;
--line:#2a3440;--accent:#5fb3e0;--accent2:#ff8c42;--good:#5fd3a0;--goodbg:#153328;--warn:#f0b35a;--warnbg:#3a2a12;--hl:#2a2614;--code:#222b36}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.wrap{max-width:1040px;margin:0 auto;padding:24px 16px 80px}
header{padding:28px 0 8px}
h1{font-size:30px;line-height:1.2;margin:0 0 8px}
h2{font-size:22px;margin:0 0 12px;padding-top:4px}
h3{font-size:17px;margin:20px 0 6px}
p{margin:8px 0}
.sub{color:var(--muted);margin:0}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px 22px;margin:18px 0}
nav{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 18px;margin:18px 0}
nav ol{columns:2;margin:6px 0;padding-left:22px}
nav a{color:var(--accent);text-decoration:none}
nav a:hover{text-decoration:underline}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin:14px 0}
.card{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:10px;padding:12px 14px}
.card .k{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}
.card .v{font-size:24px;font-weight:700;margin:2px 0}
.card .n{font-size:13px;color:var(--muted)}
.card.orange{border-left-color:var(--accent2)}
table{border-collapse:collapse;width:100%;margin:10px 0;font-size:14.5px}
.tw{overflow-x:auto}
th,td{text-align:left;padding:7px 9px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12.5px;text-transform:uppercase;letter-spacing:.03em;color:var(--muted)}
tr.hl td{background:var(--hl)}
figure{margin:14px 0}
figure img{width:100%;height:auto;border:1px solid var(--line);border-radius:8px;background:#fff}
figcaption{font-size:13px;color:var(--muted);margin-top:4px}
.src{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px;opacity:.8}
.callout{background:var(--goodbg);border-radius:10px;padding:12px 14px;margin:12px 0}
.callout.warn{background:var(--warnbg)}
.pill{display:inline-block;font-size:12px;font-weight:600;padding:1px 8px;border-radius:999px}
.pill.yes{background:var(--goodbg);color:var(--good)}
.pill.no{background:var(--warnbg);color:var(--warn)}
.tag{display:inline-block;font-size:11px;font-weight:700;padding:1px 7px;border-radius:4px;margin-right:6px;color:#fff}
.t-fact{background:#3b7bd8}.t-result{background:#0a8f76}.t-assume{background:#c98200}.t-spec{background:#c8503f}
code,pre{font-family:ui-monospace,Menlo,Consolas,monospace;background:var(--code);border-radius:6px}
code{padding:1px 5px;font-size:13.5px}
pre{padding:12px 14px;overflow-x:auto;font-size:13.5px;line-height:1.5}
dl{display:grid;grid-template-columns:minmax(160px,240px) 1fr;gap:6px 16px;margin:8px 0}
dt{font-weight:600}dd{margin:0;color:var(--ink)}
@media (max-width:640px){dl{grid-template-columns:1fr}dd{margin-bottom:8px}nav ol{columns:1}h1{font-size:25px}}
details summary{cursor:pointer;font-weight:600;color:var(--accent)}
.steps{counter-reset:s;list-style:none;padding:0}
.steps li{counter-increment:s;position:relative;padding:6px 0 6px 38px}
.steps li::before{content:counter(s);position:absolute;left:0;top:6px;width:26px;height:26px;border-radius:50%;
background:var(--accent);color:#fff;font-weight:700;font-size:14px;display:flex;align-items:center;justify-content:center}
.muted{color:var(--muted)}
footer{color:var(--muted);font-size:13px;margin-top:24px}
"""

page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Prospect Selection Guide</title><style>{CSS}</style></head><body><div class="wrap">

<header>
<h1>Who should get the women's email?</h1>
<p class="sub">Plain-language guide to the team project, version 2. Every number on this page is read from <code>outputs_v2/results.json</code>.</p>
</header>

<section id="tldr">
<h2>The short version</h2>
<p>A retailer can email only {pct(q)} of its customers. We tested seven ways to pick them, using a real experiment where emails were sent at random.</p>
<div class="cards">
<div class="card"><div class="k">Uplift models vs RFM, visits</div><div class="v">{spp(dx_rfm['visit_diff'])}</div><div class="n">X-learner minus RFM {ci_pp(dx_rfm['visit_ci'])}. Clear win.</div></div>
<div class="card orange"><div class="k">Uplift model vs one-line rule</div><div class="v">{spp(dx_rule['visit_diff'])}</div><div class="n">X-learner minus women's rule {ci_pp(dx_rule['visit_ci'])}. No clear difference.</div></div>
<div class="card"><div class="k">Best on spend</div><div class="v">RFM {usd(rfm['spend_lift'])}</div><div class="n">per listed customer {ci_usd(rfm['spend_ci'])}. Wide interval.</div></div>
<div class="card orange"><div class="k">Break-even cost per email</div><div class="v">{usd(be['rfm'][m]['est'])}</div><div class="n">RFM, at an assumed {pct(econ['default_margin'], 0)} margin. Far below the old $5 assumption.</div></div>
</div>
<p><b>Main message:</b> the uplift models beat RFM and random on visits. But a one-line rule, <i>"past women's buyers first, then by past spend"</i>, does just as well.
RFM brings more spend but no more visits than random. If both emails are allowed, which email you send matters as much as who gets it.</p>
</section>

<nav><b>Contents</b><ol>
<li><a href="#problem">The problem</a></li><li><a href="#data">The data</a></li><li><a href="#policies">The seven policies</a></li>
<li><a href="#test">How we tested them</a></li><li><a href="#results">Results</a></li><li><a href="#spend">Visits vs spend, and money</a></li>
<li><a href="#twoemail">Two-email extension</a></li><li><a href="#v1">Why v1's answer was wrong</a></li><li><a href="#robust">Robustness checks</a></li>
<li><a href="#limits">What we cannot claim</a></li><li><a href="#changes">What we changed from v1</a></li><li><a href="#files">Files: what is where</a></li>
<li><a href="#run">How to run and reproduce</a></li><li><a href="#check">How to check any number yourself</a></li><li><a href="#next">What you can do next</a></li>
<li><a href="#glossary">Glossary</a></li></ol></nav>

<section id="problem">
<h2>1. The problem</h2>
<p>The course asks: an organisation has more opportunities than it can pursue. Which ones should it choose?</p>
<p>Our version: an apparel retailer wants to send a <b>women's-merchandise email</b>. Its policy allows emailing at most <b>q = {pct(q)}</b> of customers
({n0(q * d['source_rows'])} of {n0(d['source_rows'])}, the number from the dataset author's own challenge question). Which customers should get it?</p>
<ul>
<li><b>Opportunities</b> = customers. <b>K</b> = the cap.</li>
<li><b>Primary goal</b> = extra website visits caused by the email.</li>
<li><b>Secondary goal</b> = extra spend caused by the email.</li>
</ul>
<h3>The key idea: response vs uplift</h3>
<p>A <b>response model</b> asks "who will visit if emailed?" Many of those people would visit anyway, so their email is wasted.
An <b>uplift model</b> asks "who visits <i>because</i> we emailed them?" Only that extra effect is worth paying for.</p>
<p><span class="tag t-assume">ASSUMPTION</span>The cap q is our choice. It can be changed with <code>--q</code>.</p>
</section>

<section id="data">
<h2>2. The data</h2>
<p><span class="tag t-fact">FACT</span>Kevin Hillstrom's MineThatData email experiment (2008). Public. {n0(d['source_rows'])} customers.
Each was randomly put in one of three groups: no email, men's email, women's email. Outcomes were recorded for two weeks.</p>
<p>One row = one customer. Eight fields known <b>before</b> the email are used for ranking: months since last purchase, past 12-month spend, spend tier,
bought men's (yes/no), bought women's (yes/no), new customer (yes/no), area type, purchase channel.</p>
<p>Main analysis uses the women's email group and the no-email group: <b>{n0(d['two_arm_n'])}</b> customers.</p>
<div class="cards">
<div class="card"><div class="k">Visit rate</div><div class="v">{pct(o['treated_visit_rate'])} vs {pct(o['control_visit_rate'])}</div><div class="n">emailed vs not. Lift {spp(o['visit_lift'], 2)}</div></div>
<div class="card"><div class="k">Spend per customer</div><div class="v">{usd(o['treated_spend'])} vs {usd(o['control_spend'])}</div><div class="n">Lift {usd(o['spend_lift'])}</div></div>
<div class="card orange"><div class="k">Customers who spent nothing</div><div class="v">{pct(o['share_zero_spend'])}</div><div class="n">So spend is very noisy</div></div>
<div class="card"><div class="k">Balance check</div><div class="v">max SMD {d['balance']['max_abs_smd']:.3f}</div><div class="n">{d['balance']['fields_under_010']} of {d['balance']['fields']} fields below 0.10. Groups look alike.</div></div>
</div>
<h3>Why a random experiment lets us score any list</h3>
<p>We never see the same person both emailed and not emailed. But because the email was random, inside any list chosen from pre-email fields,
about half were emailed and half were not, by chance. So <b>emailed minus not-emailed, inside the list, is the true effect of the email on that list</b>.
No guessing, no invented labels.</p>
{img('balance.png', 'Pre-campaign balance between the emailed and not-emailed groups')}
</section>

<section id="policies">
<h2>3. The seven policies</h2>
<div class="tw"><table><thead><tr><th>Policy</th><th>Type</th><th>How it ranks customers</th></tr></thead><tbody>
<tr><td>Random</td><td>Floor</td><td>At random. Anything useful must beat this.</td></tr>
<tr><td>RFM (history)</td><td>Simple rule</td><td>Highest past spend first.</td></tr>
<tr><td>Rule: women's buyers</td><td>Simple rule</td><td>Past women's buyers first, random order within.</td></tr>
<tr class="hl"><td>Rule: women's buyers by history</td><td>Simple rule</td><td>Past women's buyers first, then by past spend. Our main simple rule.</td></tr>
<tr><td>Response model</td><td>Model</td><td>Predicted chance of visiting if emailed.</td></tr>
<tr><td>T-learner</td><td>Uplift model</td><td>Predicted visit chance if emailed minus if not emailed, from two models.</td></tr>
<tr class="hl"><td>X-learner</td><td>Uplift model</td><td>The team's v1 model. Same idea, more refined estimation.</td></tr>
<tr><td>Calibrated EV</td><td>v1 model, appendix only</td><td>Calibrated visit chance x log(1 + past spend).</td></tr>
</tbody></table></div>
<p>All models use the same tree model (HGB) with the same settings as v1. <b>Nothing was tuned</b>, so there is no hidden fitting to the test data.</p>
</section>

<section id="test">
<h2>4. How we tested them</h2>
<ol class="steps">
<li>Split the {n0(d['two_arm_n'])} customers into 5 equal parts (folds).</li>
<li>Train every model on 4 folds. Score the 5th fold. Do this for each fold. Now every customer has a score from a model that never saw them.</li>
<li>In each fold, take the top {pct(q)}. Combine the five lists: {n0(sel_n)} customers.</li>
<li>Inside that list, compare visits and spend of emailed vs not-emailed customers. That is the policy's lift.</li>
<li>Repeat steps 1 to 4 with {reps} different random splits. Report the average and the spread (SD).</li>
<li>For one split, resample customers {n0(R['design']['bootstrap_reps'])} times (bootstrap) to get 95% intervals. Use the same resamples for all policies so we can compare them directly (paired differences).</li>
</ol>
<p><span class="tag t-result">NOTE</span>The intervals show noise in outcomes for fixed lists. The SD across splits shows noise from retraining the models. Both are reported.</p>
<p>The design was fixed in code before we looked at results. Every change made afterwards is logged in <code>outputs_v2/variants_tried.md</code>.</p>
</section>

<section id="results">
<h2>5. Results</h2>
<p>Each policy picks {n0(sel_n)} customers. Visit lift in percentage points (pp), spend lift in dollars per listed customer.</p>
<div class="tw"><table><thead><tr><th>Policy</th><th>Visit lift</th><th>95% CI</th><th>Mean ± SD over {reps} splits</th><th>Spend lift</th><th>95% CI</th></tr></thead>
<tbody>{results_rows()}</tbody></table></div>
<h3>Are the differences real?</h3>
<p>A difference is "clear" if its 95% interval does not include zero.</p>
<div class="tw"><table><thead><tr><th>Comparison</th><th>Visit difference [95% CI]</th><th></th><th>Spend difference [95% CI]</th><th></th></tr></thead>
<tbody>{diff_rows()}</tbody></table></div>
<div class="callout"><b>Takeaways.</b>
<ul>
<li>RFM gets {spp(rfm['visit_lift'])} visits, about the same as random ({spp(rnd['visit_lift'])}).</li>
<li>The women's rule ({spp(rule['visit_lift'])}), X-learner ({spp(x['visit_lift'])}) and T-learner ({spp(t['visit_lift'])}) all beat RFM on visits.</li>
<li>Across {reps} splits they average {pp(rule['repeat_visit_mean'])}, {pp(x['repeat_visit_mean'])} and {pp(t['repeat_visit_mean'])} pp. A tie.</li>
<li>Why: the models rediscover the rule. {pct(comp['x_learner']['share_womens_buyers'])} of the X-learner list are past women's buyers.</li>
</ul></div>
{img('qini_v2.png', 'Qini curves: cumulative extra visits as more customers are emailed in ranked order. Dotted line = the cap')}
</section>

<section id="spend">
<h2>6. Visits vs spend, and money</h2>
<p>RFM picks big past spenders. They spend more when emailed but would often visit anyway. The rule and models pick women's buyers, whom a women's email moves to visit.</p>
{img('tradeoff_visit_vs_spend.png', 'Visit lift vs spend lift for each policy, with 95% intervals')}
<h3>Who is on each list</h3>
<div class="tw"><table><thead><tr><th>List</th><th>Past spend</th><th>Months since purchase</th><th>Women's buyers</th><th>Men's buyers</th><th>New customers</th><th>Multichannel</th></tr></thead>
<tbody>{profile_rows()}</tbody></table></div>
<p>Overlap (Jaccard): X-learner vs RFM {jac['x_learner']['rfm']:.2f}, X-learner vs women's rule {jac['x_learner']['rule_womens_history']:.2f}, X-learner vs T-learner {jac['x_learner']['t_learner']:.2f}.</p>
<h3>Break-even cost per email</h3>
<p><span class="tag t-assume">ASSUMPTION</span>Spend is revenue, not profit. Profit needs a margin, which the data does not have.
Break-even cost = margin x spend lift. If an email costs more than this, the campaign loses money.</p>
<div class="tw"><table><thead><tr><th>Policy</th>{''.join(f'<th>Margin {pct(mg, 0)}</th>' for mg in econ['margins'])}<th>95% CI at {pct(econ['default_margin'], 0)}</th></tr></thead>
<tbody>{be_rows()}</tbody></table></div>
<p>This is why v1's $5 cost per contact made every list lose money: no list earns anywhere near $5 per email.</p>
</section>

<section id="twoemail">
<h2>7. Two-email extension</h2>
{t2_section()}
</section>

<section id="v1">
<h2>8. Why v1's answer was wrong</h2>
<p>v1 used <b>one</b> random 70/30 split (seed 42) and found the X-learner best on visits ({spp(lg['policies']['x_learner']['visit_lift'])}).
We reran exactly the v1 pipeline on {sp['n_other_seeds']} other splits.</p>
<div class="tw"><table><thead><tr><th>Policy</th><th>v1 split (seed 42)</th><th>Average of {sp['n_other_seeds']} other splits</th><th>Range</th></tr></thead>
<tbody>{legacy_rows()}</tbody></table></div>
<p>Seed 42 was the <b>most favourable of {sp['n_other_seeds'] + 1}</b> splits for the X-learner (rank {sp['seed42_x_learner_rank']}).
The X-learner beat RFM on visits in only {sp['x_beats_rfm_visit_count']} of {sp['n_other_seeds']} other splits. One split is too small and too lucky to decide anything.</p>
{img('split_sensitivity.png', 'Visit lift of the v1 pipeline on many different splits. Circle = v1 split')}
<p><span class="tag t-result">CHECK</span>v2 reproduces v1's numbers exactly when run the v1 way: X-learner visit lift {lg['reproduces_v1']['x_learner_visit_lift']:.4f}, RFM spend lift {lg['reproduces_v1']['rfm_spend_lift']:.4f}. Match: {'yes' if lg['reproduces_v1']['match'] else 'no'}.</p>
</section>

<section id="robust">
<h2>9. Robustness checks</h2>
<h3>Other caps</h3>
<p>Same evaluation at caps from 5% to 50%. The rule and the uplift models stay close on visits. RFM stays low on visits.</p>
{img('uplift_at_q.png', 'Visit and spend lift at different caps, with 95% bands')}
<p>At v1's old cap ({pct(R['design']['legacy_q'])}, cross-fitted): women's rule {spp(CF['old_cap']['rule_womens_history']['visit_lift'])}, X-learner {spp(CF['old_cap']['x_learner']['visit_lift'])}, RFM {spp(CF['old_cap']['rfm']['visit_lift'])}.</p>
<h3>Calibration</h3>
<p>Brier score of the visit model on emailed customers: single model {CF['calibration']['brier_single_model']:.5f}, isotonic-calibrated {CF['calibration']['brier_isotonic_5model']:.5f}.
On v1's split the sign was the other way ({lg['calibration']['brier_uncalibrated']:.5f} to {lg['calibration']['brier_isotonic']:.5f}). Tiny either way.
Calibration cannot change one model's ranking, so it does not affect which customers are picked.</p>
{img('calibration_v2.png', 'Calibration of predicted visit probabilities')}
</section>

<section id="limits">
<h2>10. What we cannot claim</h2>
<ul>
<li><span class="tag t-result">RESULT</span><b>Model vs rule is unresolved.</b> To separate the X-learner from the rule we would need about {ss['x_learner']['multiplier_for_2se']:.0f} times more customers (about {ss['t_learner']['multiplier_for_2se']:.0f} times for the T-learner). Assumes the observed gap is real.</li>
<li><span class="tag t-fact">FACT</span><b>No test over time.</b> One campaign from 2008, two-week window. We cannot check if rankings hold next time.</li>
<li><span class="tag t-assume">ASSUMPTION</span><b>Spend is not profit.</b> Margin and email cost are not in the data.</li>
<li><span class="tag t-fact">FACT</span><b>Email, not catalog.</b> Results may not carry over to other channels or offers.</li>
<li><span class="tag t-result">RESULT</span><b>Little signal.</b> Features explain only {pct(CF['r2_visit_out_of_fold'])} of visit variation. So fancier models or regression adjustment would add little.</li>
<li><span class="tag t-spec">SPECULATION</span><b>Next step.</b> Test the women's rule against the best model in a bigger random pilot, recording margin.</li>
</ul>
</section>

<section id="changes">
<h2>11. What we changed from v1</h2>
<div class="tw"><table><thead><tr><th>Topic</th><th>v1</th><th>v2</th></tr></thead><tbody>
<tr><td>Decision</td><td>Contact 1,500 people at an assumed $5 each</td><td>Email at most {pct(q)} of customers. No invented cost.</td></tr>
<tr><td>Goal</td><td>Trained on visits, concluded on spend</td><td>Visits primary, spend secondary, both with intervals</td></tr>
<tr><td>Evaluation</td><td>One 70/30 split</td><td>5-fold cross-fitting x {reps} repeats, paired bootstrap</td></tr>
<tr><td>Baselines</td><td>Random, RFM</td><td>Plus two women's-buyer rules, response model, T-learner</td></tr>
<tr><td>Headline</td><td>"X-learner wins on visits"</td><td>"A one-line rule does as well as the models"</td></tr>
<tr><td>Extension</td><td>None</td><td>Two-email decision on all customers</td></tr>
<tr><td>Reproducibility</td><td>Windows-only steps</td><td>uv lock file, one command, automatic check of every slide number</td></tr>
</tbody></table></div>
<p>v1 files are untouched. Git history: "Original team version", then Tier 1, Tier 2 and the guide commits.</p>
</section>

<section id="files">
<h2>12. Files: what is where</h2>
<div class="tw"><table><thead><tr><th>File</th><th>What it is</th></tr></thead><tbody>
<tr><td><code>data/hillstrom.csv</code></td><td>The raw public data. MD5 {d['md5']}</td></tr>
<tr><td><code>prospect_selection_v2.py</code></td><td>The whole analysis. Writes <code>outputs_v2/</code></td></tr>
<tr><td><code>slides/build_slides_v2.py</code></td><td>Builds the deck and presenter notes from results</td></tr>
<tr><td><code>slides/prospect_selection_v2.pptx</code></td><td>The presentation: 8 main slides plus appendix, speaker notes inside</td></tr>
<tr><td><code>PRESENTER_NOTES.md</code></td><td>Talking points, 3-speaker split, timing, Q&amp;A bank</td></tr>
<tr><td><code>verify_numbers.py</code></td><td>Checks every number on the slides comes from the results</td></tr>
<tr><td><code>run_all.py</code></td><td>Runs everything in order</td></tr>
<tr><td><code>make_guide.py</code></td><td>Builds this page</td></tr>
<tr><td><code>outputs_v2/results.json</code></td><td>Every number</td></tr>
<tr><td><code>outputs_v2/canonical_scores.csv</code></td><td>One row per customer: score, rank and selected flag for every policy</td></tr>
<tr><td><code>outputs_v2/*.csv</code>, <code>*.png</code></td><td>Tables and figures</td></tr>
<tr><td><code>outputs_v2/variants_tried.md</code></td><td>Log of every run and change after seeing results</td></tr>
<tr><td><code>README.md</code>, <code>WORKFLOW.md</code>, <code>CHANGES.md</code></td><td>Run instructions, detailed code walkthrough, change list</td></tr>
<tr><td><code>prospect_selection.py</code>, <code>outputs/</code>, <code>slides/prospect_selection.pptx</code>, <code>explainer.md</code></td><td>Original v1, unchanged</td></tr>
</tbody></table></div>
</section>

<section id="run">
<h2>13. How to run and reproduce</h2>
<p>You need <b>uv</b> (a Python project tool). It keeps everything inside the project folder. Open a terminal in the project folder, then:</p>
<pre>uv sync                      # once: creates .venv with the right packages
uv run python run_all.py     # everything: analysis, slides, notes, number check (2 to 4 min)</pre>
<p>It should end with <code>All numbers trace to results.json</code>. Runs are seeded, so you get the same numbers every time.</p>
<div class="tw"><table><thead><tr><th>I want to</th><th>Command</th></tr></thead><tbody>
<tr><td>Quick test run</td><td><code>uv run python run_all.py --quick</code> (numbers differ, do not present them)</td></tr>
<tr><td>Redraw all figures in seconds</td><td><code>uv run python prospect_selection_v2.py --figures-only</code></td></tr>
<tr><td>Rebuild slides and notes only</td><td><code>uv run python slides/build_slides_v2.py</code></td></tr>
<tr><td>Rebuild this page</td><td><code>uv run python make_guide.py</code></td></tr>
<tr><td>Check slide numbers</td><td><code>uv run python verify_numbers.py</code></td></tr>
<tr><td>See all options</td><td><code>uv run python prospect_selection_v2.py --help</code></td></tr>
</tbody></table></div>
<details><summary>No uv? Use plain Python 3.12</summary>
<p>macOS or Linux:</p><pre>python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run_all.py</pre>
<p>Windows (PowerShell):</p><pre>py -3.12 -m venv .venv
.venv\\Scripts\\python.exe -m pip install -r requirements.txt
.venv\\Scripts\\python.exe run_all.py</pre></details>
</section>

<section id="check">
<h2>14. How to check any number yourself</h2>
<h3>Recompute the results table from raw rows</h3>
<pre>uv run python - &lt;&lt;'EOF'
import pandas as pd
d = pd.read_csv("outputs_v2/canonical_scores.csv")
for p in ["random", "rfm", "rule_womens_history", "t_learner", "x_learner"]:
    s = d[d[f"selected_{{p}}"] == 1]
    em, no = s[s.treatment == 1], s[s.treatment == 0]
    print(p, round(100*(em.visit.mean()-no.visit.mean()), 2), "pp", round(em.spend.mean()-no.spend.mean(), 2), "$")
EOF</pre>
<h3>See the overall effect of each email from the raw data</h3>
<pre>uv run python -c "import pandas as pd; print(pd.read_csv('data/hillstrom.csv').groupby('segment')[['visit','spend']].mean())"</pre>
<h3>Print any stored number</h3>
<pre>uv run python -c "import json; r=json.load(open('outputs_v2/results.json')); print(r['crossfit']['at_cap']['x_learner'])"</pre>
<p>Where each slide's numbers live in <code>results.json</code>, and a function-by-function code walkthrough, are in <code>WORKFLOW.md</code>.</p>
</section>

<section id="next">
<h2>15. What you can do next</h2>
<h3>Try experiments (write to a scratch folder so the real outputs stay intact)</h3>
<pre>uv run python prospect_selection_v2.py --q 0.3 --skip-tier2 --output-dir scratch_q30   # bigger cap
uv run python prospect_selection_v2.py --margin 0.4 --output-dir scratch_m40           # other margin
uv run python prospect_selection_v2.py --canonical-seed 3 --output-dir scratch_seed3   # other split for intervals</pre>
<h3>Before presenting</h3>
<ul>
<li>Open the .pptx in PowerPoint and check fonts and "+" signs look right.</li>
<li>Put teammate names in place of "Speaker 1/2/3": edit <code>SPEAKERS</code> in <code>slides/build_slides_v2.py</code>, then rebuild.</li>
<li>Read the Q&amp;A bank in <code>PRESENTER_NOTES.md</code> together.</li>
<li>Verify the Arbour et al. (2026) citation on slide 8.</li>
</ul>
<h3>Not done (by choice)</h3>
<ul>
<li>Choosing between logistic regression and boosting by inner-fold Qini (optional). Skipped: features explain very little, and adding selection adds risk.</li>
<li>Regression adjustment for the evaluation. Mentioned on the limits slide, not implemented.</li>
</ul>
</section>

<section id="glossary">
<h2>16. Glossary</h2>
<dl>{glossary()}</dl>
</section>

<footer>Generated by <code>make_guide.py</code> from <code>outputs_v2/results.json</code>. Analysis run time {R['meta']['run_seconds']} s.
Data: Kevin Hillstrom, MineThatData E-Mail Analytics and Data Mining Challenge (2008).</footer>
</div></body></html>
"""

(ROOT / "PROJECT_GUIDE.html").write_text(page, encoding="utf-8")
print(f"Saved {ROOT / 'PROJECT_GUIDE.html'}")
