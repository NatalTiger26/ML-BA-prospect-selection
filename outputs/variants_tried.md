# Research log: protocol and every variant run

This file is written by hand. The scripts never overwrite it. It records what was fixed before any result was seen, and every change made after.

## Protocol fixed before any result was seen

- Population: Womens E-Mail and No E-Mail arms, 42,693 customers.
- Cap q = 10,000 / 64,000. A second cap of 1,500 of 12,808 (the list size used by the single 70/30 split check) is also reported.
- 5-fold cross-fitting stratified on (treatment, visit). Top q selected inside each fold, then pooled.
- Fold seeds 0 to 4. Seed 0 is the canonical repeat for intervals and figures.
- 2,000 bootstrap draws, customers resampled within each arm, shortlists fixed, same draws for all policies.
- Policies: Random, RFM, Rule: women's buyers (random tie-break), Rule: women's buyers by history, Response model, T-learner, X-learner. Calibrated EV is an appendix policy.
- Models: HistGradientBoosting. Classifier: 120 iterations, 15 leaves, learning rate 0.07, L2 1.0. Regressor: 100 iterations, 10 leaves, learning rate 0.05, L2 2.0. Model seed 42. No tuning.
- Margin 0.5 for break-even, with sensitivity at 0.3 and 0.6.
- Single-split check: one stratified 70/30 split with seed 42, top 1,500 of the 12,808 test customers, then the same on 20 other seeds.

## Runs

| # | What | Why | Effect on reported numbers |
|---|---|---|---|
| 1 | Reran the first-draft script (now in `archive/first_draft/`) unchanged | Check that the starting point reproduces in the new environment | None. Its numbers reproduced exactly. |
| 2 | Quick smoke test (`--quick`) into a scratch folder | Check the code runs | None. Not used anywhere. |
| 3 | Full main analysis | First full results | Baseline for everything below. |

The single-split check with seed 42 gives the same numbers as the first draft (X-learner visit lift 0.0947, RFM spend lift 1.9962). So the models are unchanged and every difference comes from the evaluation.

## Changes made after seeing the main results

None of these changed a policy, a model, a fold, the cap or the bootstrap. They change how results are summarised or displayed.

1. Trade-off scatter: labels replaced by a legend because labels overlapped. Cosmetic.
2. Split-sensitivity figure: shorter axis labels and a mean bar that excludes seed 42, to match the stored summary. Cosmetic.
3. Sample-size calculation is reported for every model, not only the "best" model. Reason: in the canonical repeat the T-learner has the highest visit lift, but across the 5 fold seeds the T-learner, the X-learner and the history rule are tied. Reporting only the canonical best would have picked the most favourable comparison.
4. Added stored values used by slide text: share of caps where RFM is at or below random on visits, visits per conversion, single-split Brier scores. These replaced statements that would otherwise have been typed by hand.

## Two-email extension

Protocol fixed before running: all 64,000 customers, 5-fold cross-fitting on fold seed 0 stratified on (arm, visit), one HGB visit model per arm (same settings), top q inside each fold, Hajek IPW with empirical arm shares, 2,000 bootstrap draws stratified by arm.

| # | What | Why | Effect |
|---|---|---|---|
| 4 | First two-email run | First results | Rule gave +7.44 pp. |
| 5 | Fixed the buyer-category rule | Implementation error. The code sent the men's email only to men's-only buyers. The specification says men's buyers (including those who also bought women's) get the men's email. | Rule now +8.69 pp. Other policies unchanged. Both runs are reported here. |
| 6 | Added paired differences vs "random, men's email" | After seeing that random men's email scored close to the targeted lists. Display only. | None on point estimates. |

An optional extra (logistic regression vs HGB, chosen by inner-fold Qini) was not run. Out of fold, features explain about 2.7% of visit variance, so a model switch is unlikely to matter, and adding a selection step adds risk. No other variants were tried.

## Reproducibility additions (no effect on results)

| # | What | Effect |
|---|---|---|
| 7 | Saved `canonical_scores.csv` (per-customer scores, ranks and selections) and full Qini curves in `results.json`. Added `--figures-only` to redraw figures from saved outputs. | No result changed. Numbers recomputed by hand from the audit file match the slides. |
| 8 | Renamed files to their final names, moved the first draft to `archive/first_draft/`, renamed result keys (for example `single_split`, `two_email`). Full rerun. | No result changed. |
