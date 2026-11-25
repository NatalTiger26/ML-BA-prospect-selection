# Prospect selection under a contact cap (Hillstrom email RCT)

A retailer may send a women's-merchandise email to at most a share q of its customers. Which customers should get it? We compare seven ways to fill the list and evaluate each one on a public randomised experiment. The primary objective is incremental website visits. The secondary objective is incremental spend (gross revenue).

The current version is **v2**. The original team version (v1) is kept unchanged. See "What changed from v1" below and `CHANGES.md`.

## Run it

### Recommended: uv

[uv](https://docs.astral.sh/uv/) creates a project-local environment in `.venv/` from `pyproject.toml` and `uv.lock`. Nothing is installed globally.

macOS, Linux and Windows (PowerShell) use the same commands:

```
uv sync
uv run python run_all.py
```

`run_all.py` runs the analysis, builds the slides and presenter notes, then checks that every number in them comes from `outputs_v2/results.json`. A full run takes about 2 to 4 minutes on a laptop. For a smoke test use `uv run python run_all.py --quick`.

Individual steps:

```
uv run python prospect_selection_v2.py          # analysis -> outputs_v2/
uv run python slides/build_slides_v2.py         # slides and PRESENTER_NOTES.md
uv run python verify_numbers.py                 # number and style check
uv run python prospect_selection_v2.py --help   # options, for example --q 0.2
uv run python prospect_selection_v2.py --figures-only   # redraw all figures from saved outputs, seconds
```

### Alternative: plain venv and pip (for teammates without uv)

Needs Python 3.12. `requirements.txt` is exported from `uv.lock`, so versions match.

macOS and Linux:

```
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run_all.py
```

Windows (PowerShell):

```
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe run_all.py
```

The v1 instructions created a folder called `.env`. That still works for v1, but v2 uses `.venv`.

### v1 (original, unchanged)

```
uv run python prospect_selection.py        # writes outputs/
uv run python slides/build_slides.py       # writes slides/prospect_selection.pptx
```

A step-by-step guide to how everything fits together, and how to reproduce or check any figure or number, is in `WORKFLOW.md`.

## Data

- Source: Kevin Hillstrom, *MineThatData E-Mail Analytics and Data Mining Challenge* (2008). Public. Original URL: <http://www.minethatdata.com/Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv>
- File: `data/hillstrom.csv`, 64,000 rows, MD5 `ffe6755924525e9758ea1ada1cf8866f`. The script checks the MD5 and warns if it differs.
- One row is one customer. Customers were randomly assigned to No E-Mail, Mens E-Mail or Womens E-Mail. Outcomes (visit, conversion, spend) cover the two weeks after the email.
- Features used for ranking (all known before the email): recency, history, history_segment, mens, womens, newbie, zip_code, channel.

## Method in one paragraph

Tier 1 uses the Womens E-Mail and No E-Mail arms (42,693 customers). Five-fold cross-fitting is stratified on treatment and visit. Each fold is scored by models trained on the other four folds. Inside each fold the top share q is selected (default q = 10,000 / 64,000, from Hillstrom's challenge question). The five lists are pooled. Because the email was randomised, emailed minus not-emailed visits inside a list is the causal effect of the email on that list. This is repeated for five fold seeds. One canonical repeat gets 2,000 bootstrap draws that resample customers within each arm. The same draws are used for every policy, so paired differences have intervals. Tier 2 extends the decision to both emails on all 64,000 customers, using inverse-probability weighting.

## Output files (`outputs_v2/`)

| File | Contents |
|---|---|
| `results.json` | Every number used by the slides and notes |
| `shortlist_metrics_at_cap.csv` | Visit and spend lift per policy at the cap, intervals, repeat mean and SD, break-even cost |
| `shortlist_metrics_old_cap.csv` | Same at the v1 cap (1,500 of 12,808) |
| `paired_differences.csv` | Paired bootstrap differences vs RFM and vs the women's rule |
| `uplift_at_q.csv`, `uplift_at_q.png` | Lift at caps from 5% to 50% with bootstrap bands |
| `qini_v2.png` | Qini curves with the cap marked |
| `tradeoff_visit_vs_spend.png` | Visit lift vs spend lift with intervals |
| `shortlist_profiles.csv`, `jaccard.csv` | Who is on each list, and overlap between lists |
| `legacy_single_split_seed42.csv` | v1 protocol rerun (seed 42, K = 1,500), all policies |
| `split_sensitivity.csv`, `split_sensitivity.png` | v1 protocol on 21 different splits |
| `covariate_balance.csv`, `balance.png` | Pre-campaign balance between arms |
| `calibration_v2.png` | Calibration of the visit model, out of fold |
| `two_email_policies.csv`, `two_email.png` | Tier 2 two-email extension (when run) |
| `canonical_scores.csv` | One row per customer: out-of-fold score, rank in fold and selected flag for every policy (canonical repeat). Use it to recompute any lift by hand |
| `../PROJECT_GUIDE.html` | Plain-language guide to the whole project, built by `make_guide.py`. Open it in any browser |
| `slide_number_registry.json` | Every number the slide builder printed. Used by `verify_numbers.py` |
| `variants_tried.md` | Log of every run and every change made after seeing results |

Other generated files: `slides/prospect_selection_v2.pptx` (8 main slides plus appendix, with speaker notes) and `PRESENTER_NOTES.md`.

## What changed from v1, and why

- **Decision.** v1 assumed a $5 contact cost. No list earned $5 per contact, so the best list size at that cost was zero. The data also tested an email, not a $5 catalog. v2 frames the decision as a contact cap and reports break-even cost per email under an explicit margin assumption.
- **One objective.** v1 trained on visits but concluded on spend. v2 makes visits primary and spend secondary, both with intervals.
- **Evaluation.** v1 used one 70/30 split. On that split the X-learner looked best. Rerunning the v1 protocol on 20 other splits shows that split was the most favourable of 21. v2 uses repeated cross-fitting over all customers and paired bootstrap intervals.
- **Baselines.** v2 adds two simple rules (past women's buyers first) and two more models (response model, T-learner). Beating random is not enough.
- **Main finding changed.** v2 finds that the uplift models beat RFM on visits, but a one-line rule does as well as the models.
- **Reproducibility.** uv lock file, seeds everywhere, one command, and a script that checks every number in the deck against `results.json`.

## Assumptions and limits

- Margin (default 50%) is an assumption. Spend is gross revenue, not profit.
- The contact cap q is an assumption about the retailer's policy.
- One campaign from 2008 with a two-week window. No out-of-time validation is possible.
- The intervention is an email. Results may not transfer to other channels or offers.
