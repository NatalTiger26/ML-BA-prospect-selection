# Changes from v1 to v2

v1 files are unchanged: `prospect_selection.py`, `outputs/`, `slides/build_slides.py`, `slides/prospect_selection.pptx`, `explainer.md`. The git history starts with a commit called "Original team version".

## Repository and environment

- Added git with a `.gitignore` for environments, caches, `.DS_Store` and Office lock files.
- Deleted the accidental lock file `slides/~$prospect_selection.pptx` (with the team's approval).
- Added `pyproject.toml`, `.python-version` (3.12) and `uv.lock`. `requirements.txt` is now exported from the lock file.
- Added `run_all.py` (one command) and `verify_numbers.py` (checks every slide number against `results.json`).

## Decision framing

- Removed the $5 contact cost as the frame. It made the optimal list size zero and did not match the tested intervention (an email).
- New frame: a contact cap q. Default q = 10,000 / 64,000 from Hillstrom's challenge question. Configurable with `--q`.
- Primary objective: incremental visits. Secondary: incremental spend (gross revenue), with intervals.
- Economics shown as break-even cost per email = assumed margin x spend lift, with intervals and margin sensitivity.

## Evaluation

- Replaced one 70/30 split with 5-fold cross-fitting over all 42,693 customers, repeated for 5 fold seeds.
- Paired bootstrap intervals for differences against RFM and against the women's-buyer rule.
- Uplift at caps from 5% to 50%, and Qini curves.
- Split sensitivity: the v1 protocol rerun on 20 other splits.
- Sample size needed to separate models from the rule.
- The v1 result is reproduced exactly by `prospect_selection_v2.py` (legacy single-split mode, seed 42, K = 1,500).

## Policies

- Added: Rule: women's buyers (random tie-break), Rule: women's buyers by history, Response model, T-learner.
- Kept: Random, RFM, X-learner (built exactly as in v1).
- Calibrated EV moved to the appendix.

## Tier 2 extension

- Two-email decision on all 64,000 customers. Cross-fitted visit model per arm. Policies: targeted women's email, targeted men's email, best email per customer, buyer-category rule, random with each email. Hajek IPW with the known arm shares, bootstrap intervals and paired differences.
- Slide 7 now shows this extension. The robustness-across-the-cap exhibit moved to appendix A1.

## Storyline

- v1: "The X-learner wins on visits. The business case fails at $5."
- v2: "Uplift models beat RFM on visits. A one-line rule (past women's buyers first) does as well as the models. RFM leads on spend, but intervals are wide."

## Known gaps

- No out-of-time validation is possible with one 2008 campaign.
- Margin and contact cost are not in the data.
- Intervals cover outcome noise given the lists. Model retraining noise is shown as the SD across fold seeds, not inside the intervals.
