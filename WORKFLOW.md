# Workflow guide: how v2 works and how to reproduce or check anything

This guide explains the v2 pipeline end to end. It shows where every figure and number comes from, and how to reproduce or recompute each one yourself. It does not quote results. Every command below prints them from the outputs, so this guide cannot go out of date.

All commands run from the project folder. If you do not use uv, replace `uv run python` with your venv's Python (see README).

---

## 1. The idea in six steps

1. **Decision.** A retailer may send a women's email to at most a share q of customers (default 10,000 of 64,000). Which customers?
2. **Data.** Hillstrom's 2008 email experiment. Customers were randomly assigned to no email, men's email or women's email.
3. **Why randomisation matters.** For any list built only from pre-campaign fields, about half the list was emailed and half was not, at random. So "visit rate of emailed minus visit rate of not emailed, inside the list" is the causal effect of the email on that list. This is how we score a list without inventing ground truth.
4. **Policies.** Seven ways to build the list: Random, RFM, two women's-buyer rules, a response model, a T-learner and an X-learner.
5. **Fair evaluation.** 5-fold cross-fitting. Every customer is scored by models that never saw that customer. The top q of each fold is selected, the five lists are pooled, and the lift is measured. Repeated for 5 fold seeds. Bootstrap for intervals.
6. **Slides.** Built automatically from `outputs_v2/results.json`. A checker confirms that every number on the slides comes from that file.

```
data/hillstrom.csv
      |
      v
prospect_selection_v2.py ---> outputs_v2/results.json  (every number)
      |                       outputs_v2/*.csv         (tables, per-customer audit file)
      |                       outputs_v2/*.png         (figures)
      v
slides/build_slides_v2.py --> slides/prospect_selection_v2.pptx
      |                       PRESENTER_NOTES.md
      |                       outputs_v2/slide_number_registry.json
      v
verify_numbers.py ----------> pass or fail: every slide number traced to results.json
```

`run_all.py` runs the three scripts in that order.

---

## 2. Reproduce everything

| Goal | Command | Time |
|---|---|---|
| Set up the environment once | `uv sync` | under a minute |
| Full run: analysis, slides, notes, check | `uv run python run_all.py` | about 2 to 4 minutes |
| Smoke test (fewer repeats and draws) | `uv run python run_all.py --quick` | under 1 minute |
| Analysis only | `uv run python prospect_selection_v2.py` | about 2 to 3 minutes |
| Redraw all figures from saved outputs, no model fitting | `uv run python prospect_selection_v2.py --figures-only` | seconds |
| Slides and notes only (after the analysis) | `uv run python slides/build_slides_v2.py` | seconds |
| Check slide numbers only | `uv run python verify_numbers.py` | seconds |
| Original v1 (writes to `outputs/`) | `uv run python prospect_selection.py` | under 30 seconds |

Every random step uses a fixed seed, so two full runs give identical numbers. `--quick` gives different numbers (fewer repeats and draws) and must not be used for the final deck.

Useful options for `prospect_selection_v2.py`:

| Option | Default | Meaning |
|---|---|---|
| `--q` | 0.15625 | Contact cap as a share of customers |
| `--folds` | 5 | Cross-fitting folds |
| `--repeats` | 5 | Fold seeds 0 to repeats minus 1 |
| `--canonical-seed` | 0 | Fold seed used for intervals and figures |
| `--bootstrap-reps` | 2000 | Bootstrap draws |
| `--split-seeds` | 20 | Extra 70/30 splits for the v1 sensitivity check |
| `--margin` | 0.5 | Assumed gross margin for break-even cost |
| `--skip-tier2` | off | Skip the two-email extension |
| `--output-dir` | `outputs_v2` | Where to write. Use a scratch folder for experiments so the committed outputs stay intact |

---

## 3. Walk through the code in order

Read `prospect_selection_v2.py` with this list beside you. Function names are given so you can search for them.

### Stage A. Load and check the data
- `md5sum`, `load_data`: reads `data/hillstrom.csv`, checks the MD5 against the expected value and checks for missing columns.
- `two_arm`: keeps Womens E-Mail and No E-Mail and adds `treatment` (1 = women's email).

### Stage B. Balance check
- `covariate_balance`: standardised mean difference between arms for every feature and category. Saved to `covariate_balance.csv` and `balance.png`.

### Stage C. Cross-fitted scores
- `crossfit_scores`: `StratifiedKFold` on (treatment, visit). For each fold it calls `fit_and_score(train = other 4 folds, test = this fold)`.
- `fit_and_score` builds every model score:
  - `rfm` = past spend.
  - `rule_womens` = 1 for past women's buyers.
  - `rule_womens_history` = women's buyers first, then past spend.
  - `response` = P(visit | features), fitted on emailed customers only.
  - `t_learner` = P(visit | emailed model) minus P(visit | not-emailed model).
  - `x_learner` = built exactly as in v1. It uses isotonic-calibrated arm models to impute each customer's missing outcome, fits two effect regressors and blends them.
  - `calibrated_ev` = calibrated P(visit | emailed) x log(1 + past spend). Appendix only.
- The random policy gets a seeded uniform score.

### Stage D. Build the lists
- `within_group_rank`: ranks customers inside each fold. Rank 0 is the best. Ties are broken by a seeded random number.
- `select_mask`: a customer is selected if their rank is below round(q x fold size). This gives the top q of every fold.

### Stage E. Score a list
- `lift`: mean outcome of emailed customers in the list minus mean outcome of not-emailed customers in the list. Used for visit and for spend.
- `cell_summary`: the same plus counts and rates.

### Stage F. Repeats
- `run_tier1` loops over fold seeds. It stores each seed's lift per policy, then reports mean and SD (`repeat_visit_mean`, `repeat_visit_sd`).

### Stage G. Intervals and paired differences (canonical seed only)
- `bootstrap_lifts`: each draw resamples customers with replacement inside each arm and keeps the lists fixed. The same draws are used for every policy.
- `ci`: 2.5th and 97.5th percentiles.
- `paired` (inside `run_tier1`): for each draw, policy lift minus reference lift. Done against RFM and against the women's rule by history.

### Stage H. Exhibits and derived numbers
- Uplift at caps from 5% to 50%: `curves`, drawn by `save_curves`.
- Qini curves: `qini_curve`, drawn by `save_qini`.
- Trade-off scatter: `save_tradeoff`.
- Profiles and overlap: `profile`, Jaccard matrix.
- Per-customer audit file: `canonical_scores.csv`.
- Economics: break-even cost = margin x spend lift. The interval is margin x the spend interval.
- Sample size: multiplier = (2 x SE of the paired difference / observed difference) squared. It assumes the observed gap is the true gap and that the SE shrinks with the square root of n.
- Calibration (Brier) and out-of-fold R squared of the arm visit models.

### Stage I. Continuity with v1
- `single_split`: reruns the v1 protocol (one 70/30 split, top 1,500 by stable sort). With seed 42 it must reproduce v1 exactly. The result is stored as `legacy.reproduces_v1.match`.
- The same function runs on 20 other split seeds for the sensitivity figure.

### Stage J. Tier 2, two emails on all 64,000
- `run_tier2`: one visit model per arm, cross-fitted. It builds six policies that each assign an email or nothing to each customer.
- `ipw_value`: inverse-probability weighting. It keeps customers whose actual random arm matches what the policy would send, weights them by 1 / arm share and normalises (Hajek). It subtracts the no-email value and divides by the share contacted.
- Bootstrap stratified by arm. Paired differences against three references.

### Stage K. Slides and notes (`slides/build_slides_v2.py`)
- `Deck` has one method per slide (`s1_decision` ... `s8_limits`, then the appendix methods).
- Every number passes through a formatter (`pp`, `spp`, `usd`, `ci_pp`, `num`, and others). Each formatter records what it printed in `outputs_v2/slide_number_registry.json`.
- Slide 7 shows Tier 2 when it exists. Otherwise it shows robustness across the cap.
- `presenter_md` writes `PRESENTER_NOTES.md` from the same values.

### Stage L. The check (`verify_numbers.py`)
- Extracts every number from the slide text, the speaker notes and `PRESENTER_NOTES.md`.
- A decimal, $ or % number passes only if the builder printed it (so it is in the registry) and it matches a value in `results.json` at the decimals shown.
- Also fails on semicolons or em dashes in the prose files.

---

## 4. Figure map

Each figure is written to `outputs_v2/` by the main run. `--figures-only` redraws all of them from saved outputs.

| Figure | Slide | Drawing function | Data it uses |
|---|---|---|---|
| `balance.png` | 2 | `save_balance` | `covariate_balance.csv` |
| `split_sensitivity.png` | 4 | `save_split_sensitivity` | `results.json` split_sensitivity, `split_sensitivity.csv` |
| `tradeoff_visit_vs_spend.png` | 6 | `save_tradeoff` | `results.json` crossfit.at_cap |
| `two_email.png` | 7 | `save_two_email` | `results.json` tier2.policies, `two_email_policies.csv` |
| `uplift_at_q.png` | A1 | `save_curves` | `results.json` crossfit.curves, `uplift_at_q.csv` |
| `calibration_v2.png` | A3 | `save_calibration` | `canonical_scores.csv` (mu1_raw, p1_isotonic) |
| `qini_v2.png` | A4 | `save_qini` | `results.json` crossfit.qini_curves |

v1 figures stay in `outputs/` and are produced by `prospect_selection.py`.

---

## 5. Where each slide's numbers live in `results.json`

| Slide | Content | JSON path |
|---|---|---|
| 1 | Cap q | `design.q`, `data.source_rows` |
| 2 | Counts, overall lifts, balance | `data.two_arm_n`, `data.overall.*`, `data.balance.*` |
| 3 | Share of women's buyers in model lists (notes) | `crossfit.composition.*` |
| 4 | Fold design, seed 42 vs other splits | `design.*`, `legacy.policies.x_learner`, `split_sensitivity.summary`, `split_sensitivity.seed42_x_learner_rank` |
| 5 | Results table | `crossfit.at_cap.<policy>.visit_lift`, `.visit_ci`, `.repeat_visit_mean`, `.repeat_visit_sd`, `.spend_lift`, `.spend_ci` |
| 5 | Paired differences | `crossfit.diffs.vs_rfm.<policy>`, `crossfit.diffs.vs_rule_womens_history.<policy>` |
| 6 | Profiles, overlap, break-even | `crossfit.profiles`, `crossfit.jaccard`, `crossfit.economics.break_even.<policy>.<margin>` |
| 7 | Two-email extension | `tier2.policies`, `tier2.diffs` |
| 8 | Sample size, R squared | `crossfit.sample_size.by_model`, `crossfit.r2_visit_out_of_fold` |
| A1 | Lift across caps, old v1 cap | `crossfit.curves`, `crossfit.old_cap` |
| A2 | v1 continuity | `legacy.policies`, `split_sensitivity.*` |
| A3 | Calibrated EV, Brier | `crossfit.at_cap.calibrated_ev`, `crossfit.calibration`, `legacy.calibration` |
| A4 | Qini at the cap | `crossfit.qini_at_cap` |
| A5 | Profiles | `crossfit.profiles` |

Appendix order when Tier 2 is present: A1 robustness across the cap, A2 v1 continuity, A3 Calibrated EV and calibration, A4 Qini, A5 profiles. Without Tier 2, robustness is main slide 7 and the appendix starts at v1 continuity.

Print any value, for example:

```
uv run python -c "import json; r=json.load(open('outputs_v2/results.json')); print(r['crossfit']['at_cap']['x_learner']['visit_lift'])"
```

---

## 6. Recompute the key numbers by hand

These snippets use only pandas and the saved files. They are independent checks of the pipeline.

### 6.1 Visit and spend lift for any policy at the cap

```
uv run python - <<'EOF'
import pandas as pd
d = pd.read_csv("outputs_v2/canonical_scores.csv")
for p in ["random", "rfm", "rule_womens_history", "response", "t_learner", "x_learner"]:
    s = d[d[f"selected_{p}"] == 1]
    em, no = s[s.treatment == 1], s[s.treatment == 0]
    print(f"{p:22s} n={len(s)}  visit lift {100*(em.visit.mean()-no.visit.mean()):.2f} pp  spend lift ${em.spend.mean()-no.spend.mean():.2f}")
EOF
```

The output must equal the slide 5 table.

### 6.2 See that a list really is "top q inside each fold"

```
uv run python - <<'EOF'
import pandas as pd
d = pd.read_csv("outputs_v2/canonical_scores.csv")
print(d.groupby("fold").agg(n=("row", "size"), selected=("selected_x_learner", "sum")))
print(d.loc[d.selected_x_learner == 1].groupby("fold").rank_in_fold_x_learner.max())
EOF
```

### 6.3 Who is on each list

```
uv run python - <<'EOF'
import pandas as pd
d = pd.read_csv("outputs_v2/canonical_scores.csv")
for p in ["rfm", "rule_womens_history", "x_learner"]:
    s = d[d[f"selected_{p}"] == 1]
    print(p, f"past spend {s.history.mean():.0f}", f"women's {100*s.womens.mean():.1f}%", f"men's {100*s.mens.mean():.0f}%")
EOF
```

### 6.4 Overall effect of the email, straight from the raw data

```
uv run python - <<'EOF'
import pandas as pd
d = pd.read_csv("data/hillstrom.csv")
print(d.groupby("segment")[["visit", "conversion", "spend"]].mean())
EOF
```

Women's minus No E-Mail gives the slide 2 numbers. Men's minus No E-Mail explains why the men's email scores well in the slide 7 extension.

### 6.5 Break-even cost and sample size from the stored values

```
uv run python - <<'EOF'
import json
r = json.load(open("outputs_v2/results.json"))["crossfit"]
a = r["at_cap"]["rfm"]
print("RFM break-even at 50% margin:", 0.5 * a["spend_lift"], [0.5 * x for x in a["spend_ci"]])
d = r["diffs"]["vs_rule_womens_history"]["x_learner"]
print("Sample size multiplier:", (2 * d["visit_se"] / abs(d["visit_diff"])) ** 2)
EOF
```

### 6.6 Check v1 reproduction yourself

```
uv run python prospect_selection.py --output-dir /tmp/v1check
uv run python -c "import json; print(json.load(open('outputs_v2/results.json'))['legacy']['reproduces_v1'])"
```

On Windows, use any scratch folder instead of `/tmp/v1check`. Never point `--output-dir` at `outputs/` unless you want to overwrite the committed v1 outputs.

---

## 7. Experiments that build understanding

Write experiments to a scratch folder so the committed outputs stay untouched.

| Question | Command | What to look at |
|---|---|---|
| Does the story change with a bigger cap? | `uv run python prospect_selection_v2.py --q 0.3 --skip-tier2 --output-dir scratch_q30` | `shortlist_metrics_at_cap.csv` |
| How sensitive is break-even to margin? | `--margin 0.4 --output-dir scratch_m40` | `results.json` crossfit.economics |
| How much do results move between fold seeds? | `--canonical-seed 3 --output-dir scratch_seed3` | Compare `paired_differences.csv` |
| What does `--quick` lose? | `--quick --output-dir scratch_quick` | Wider, noisier intervals |

Delete scratch folders when done. They are not part of the submission.

---

## 8. What is fact, result, assumption or speculation

| Kind | Examples |
|---|---|
| Fact (design of the data) | Random assignment, 64,000 customers, two-week window, one 2008 campaign, email not catalog |
| Result (from our code) | Every lift, interval, difference, profile, curve and break-even estimate |
| Assumption (chosen by us) | The cap q, the 50% margin, treating visits as the primary goal |
| Speculation (our interpretation) | Why RFM customers spend more but visit little more, recommended next steps |

The slides mark these with coloured tags.

---

## 9. Before presenting or submitting

1. Run `uv run python run_all.py` and confirm it ends with "All numbers trace to results.json".
2. Open `slides/prospect_selection_v2.pptx` in PowerPoint and check that the "+" signs and fonts render.
3. Replace "Speaker 1/2/3" in `PRESENTER_NOTES.md` and the slide notes with names. If you edit names in the builder (`SPEAKERS` near the top of `slides/build_slides_v2.py`), rebuild rather than editing the pptx by hand.
4. Read `outputs_v2/variants_tried.md`. It lists every change made after results were seen.
5. Check the Arbour et al. (2026) citation on slide 8 against the arXiv entry.
