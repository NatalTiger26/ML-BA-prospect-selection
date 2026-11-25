# Variants tried

This file logs every analysis run and every change made after results were first seen. It is written by hand and is not overwritten by the scripts.

## Protocol fixed before any v2 result was seen

- Population: Womens E-Mail and No E-Mail arms, 42,693 customers.
- Cap q = 10,000 / 64,000. Old v1 cap (1,500 of 12,808) reported for continuity.
- 5-fold cross-fitting stratified on (treatment, visit). Top q selected inside each fold, then pooled.
- Fold seeds 0 to 4. Seed 0 is the canonical repeat for intervals and exhibits.
- 2,000 bootstrap draws, customers resampled within each arm, shortlists fixed, same draws for all policies.
- Policies: Random, RFM, Rule: women's buyers (random tie-break), Rule: women's buyers by history, Response model, T-learner, X-learner. Calibrated EV kept as an appendix policy.
- Models: HistGradientBoosting with the v1 settings (classifier: 120 iterations, 15 leaves, learning rate 0.07, L2 1.0. Regressor: 100 iterations, 10 leaves, learning rate 0.05, L2 2.0). Model seed 42. No tuning.
- Margin 0.5 for break-even, with sensitivity at 0.3 and 0.6.

## Runs

| # | What | Why | Effect on reported numbers |
|---|---|---|---|
| 1 | Reran v1 `prospect_selection.py` unchanged into a scratch folder | Check that v1 reproduces in the new uv environment | None. v1 numbers reproduced exactly. |
| 2 | v2 `--quick --skip-tier2` into a scratch folder | Smoke test | None. Not used anywhere. |
| 3 | v2 full Tier 1 run | First full results | Baseline for everything below. |

## Changes made after seeing Tier 1 results

None of these changed a policy, a model, a fold, the cap or the bootstrap. They change how results are summarised or displayed.

1. Trade-off scatter: labels replaced by a legend because labels overlapped. Cosmetic.
2. Split-sensitivity figure: shorter axis labels and a mean bar that excludes seed 42, to match the JSON summary. Cosmetic.
3. Sample-size calculation is now reported for every model, not only the "best" model. Reason: in the canonical repeat the T-learner has the highest visit lift, but across the 5 fold seeds the T-learner, the X-learner and the history rule are tied. Reporting only the canonical best would have picked the most favourable comparison. Both the X-learner (the v1 team model) and the T-learner are shown on the slides.
4. Added the count of splits in which RFM has the best spend lift among v1's four policies only. Reason: the independent review used that comparison set. With all seven policies the count is lower.
5. Added stored values used by slide text: share of caps where RFM is at or below random on visits, visits per conversion, v1 split Brier scores. These replaced statements that would otherwise have been typed by hand.

## Tier 2

Not run yet at the time of the Tier 1 commit.
