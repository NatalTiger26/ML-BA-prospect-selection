"""Prospect selection v2: cross-fitted evaluation of shortlist policies on the Hillstrom RCT.

Decision: a retailer may send a women's-merchandise email to at most a share q of
customers. Which customers should get it? Primary objective is incremental visits.
Secondary objective is incremental spend (gross revenue).

Protocol (fixed before results were inspected):
  * Population: Womens E-Mail and No E-Mail arms, 42,693 customers.
  * 5-fold cross-fitting, stratified on (treatment, visit). Each fold is scored by
    models fit on the other four folds. Within each fold the top share q is selected.
    Selections are pooled across folds and evaluated by treated-minus-control
    differences inside the pooled shortlist.
  * Repeated for several fold seeds. Mean and SD across repeats are reported.
  * Canonical repeat: bootstrap intervals (customers resampled with replacement,
    stratified by treatment, shortlists held fixed). The same draws are used for
    every policy, so paired differences are available.
Every number used by the slides is written to outputs_v2/results.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV, calibration_curve
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.metrics import brier_score_loss
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.preprocessing import OneHotEncoder

ROOT = Path(__file__).resolve().parent
DEFAULT_DATA = ROOT / "data" / "hillstrom.csv"
DEFAULT_OUTPUT = ROOT / "outputs_v2"
DATA_URL = (
    "http://www.minethatdata.com/"
    "Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv"
)
EXPECTED_MD5 = "ffe6755924525e9758ea1ada1cf8866f"
NUMERIC_FEATURES = ["recency", "history", "mens", "womens", "newbie"]
CATEGORICAL_FEATURES = ["history_segment", "zip_code", "channel"]
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES
MODEL_SEED = 42  # same model seed as v1 everywhere

# Hillstrom's challenge question: the best 10,000 of 64,000 customers.
DEFAULT_Q = 10000 / 64000
LEGACY_K = 1500
LEGACY_TEST_N = 12808
LEGACY_Q = LEGACY_K / LEGACY_TEST_N

POLICIES = {
    "random": "Random",
    "rfm": "RFM (history)",
    "rule_womens": "Rule: women's buyers",
    "rule_womens_history": "Rule: women's buyers by history",
    "response": "Response model",
    "t_learner": "T-learner",
    "x_learner": "X-learner",
    "calibrated_ev": "Calibrated EV (appendix)",
}
MAIN_POLICIES = [k for k in POLICIES if k != "calibrated_ev"]
MODEL_POLICIES = ["response", "t_learner", "x_learner"]
CURVE_POLICIES = ["random", "rfm", "rule_womens_history", "response", "t_learner", "x_learner"]
Q_GRID = [round(0.05 * i, 2) for i in range(1, 11)]  # 5% .. 50%

# Okabe-Ito colourblind-safe palette, plus a distinct marker per policy.
STYLE = {
    "random": ("#999999", "o"),
    "rfm": ("#0072B2", "s"),
    "rule_womens": ("#56B4E9", "v"),
    "rule_womens_history": ("#E69F00", "D"),
    "response": ("#CC79A7", "^"),
    "t_learner": ("#009E73", "P"),
    "x_learner": ("#D55E00", "X"),
    "calibrated_ev": ("#000000", "*"),
}
TEXT = "#1F2937"
plt.rcParams.update(
    {
        "font.size": 13,
        "axes.titlesize": 15,
        "axes.labelsize": 13,
        "legend.fontsize": 11,
        "xtick.labelsize": 12,
        "ytick.labelsize": 12,
        "axes.spines.top": False,
        "axes.spines.right": False,
    }
)


# --------------------------------------------------------------------------- args


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", type=Path, default=DEFAULT_DATA)
    p.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    p.add_argument("--q", type=float, default=DEFAULT_Q, help="Contact cap as a share of customers")
    p.add_argument("--folds", type=int, default=5)
    p.add_argument("--repeats", type=int, default=5, help="Number of fold seeds (0..repeats-1)")
    p.add_argument("--canonical-seed", type=int, default=0, help="Fold seed used for intervals and exhibits")
    p.add_argument("--bootstrap-reps", type=int, default=2000)
    p.add_argument("--split-seeds", type=int, default=20, help="Single 70/30 splits for the legacy sensitivity check")
    p.add_argument("--margin", type=float, default=0.5, help="Assumed gross margin on spend")
    p.add_argument("--margin-sensitivity", type=float, nargs="*", default=[0.3, 0.6])
    p.add_argument("--quick", action="store_true", help="Fewer repeats, splits and bootstrap draws")
    p.add_argument("--skip-tier2", action="store_true", help="Skip the two-email extension")
    p.add_argument("--figures-only", action="store_true",
                   help="Redraw every figure from saved outputs in --output-dir. No models are refit.")
    args = p.parse_args()
    if args.quick:
        args.repeats = min(args.repeats, 2)
        args.bootstrap_reps = min(args.bootstrap_reps, 200)
        args.split_seeds = min(args.split_seeds, 4)
    if not 0 < args.q < 1:
        raise ValueError("--q must be between 0 and 1")
    if args.canonical_seed >= args.repeats:
        raise ValueError("--canonical-seed must be smaller than --repeats")
    return args


# --------------------------------------------------------------------------- data


def md5sum(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_data(path: Path) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"Dataset not found: {path}")
    df = pd.read_csv(path)
    needed = set(FEATURES) | {"segment", "visit", "conversion", "spend"}
    missing = needed - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    if df[list(needed)].isna().any().any():
        raise ValueError("Missing values in features or outcomes")
    return df


def two_arm(df: pd.DataFrame) -> pd.DataFrame:
    out = df.loc[df["segment"].isin(["Womens E-Mail", "No E-Mail"])].copy()
    out["treatment"] = (out["segment"] == "Womens E-Mail").astype("int8")
    return out.reset_index(drop=True)


# --------------------------------------------------------------------------- models (v1 settings)


def make_classifier(seed: int = MODEL_SEED) -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(
        max_iter=120, max_leaf_nodes=15, learning_rate=0.07, l2_regularization=1.0, random_state=seed
    )


def make_regressor(seed: int) -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(
        max_iter=100, max_leaf_nodes=10, learning_rate=0.05, l2_regularization=2.0, random_state=seed
    )


def transform_features(train: pd.DataFrame, test: pd.DataFrame):
    enc = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    cat_train = enc.fit_transform(train[CATEGORICAL_FEATURES].astype(str))
    cat_test = enc.transform(test[CATEGORICAL_FEATURES].astype(str))
    x_train = np.column_stack([train[NUMERIC_FEATURES].to_numpy(dtype=float), cat_train])
    x_test = np.column_stack([test[NUMERIC_FEATURES].to_numpy(dtype=float), cat_test])
    return x_train, x_test


def fit_and_score(train: pd.DataFrame, test: pd.DataFrame, seed: int = MODEL_SEED) -> dict[str, np.ndarray]:
    """Fit every model on `train` only and return scores for `test` rows.

    The X-learner and Calibrated EV are built exactly as in v1 prospect_selection.py.
    """
    x_train, x_test = transform_features(train, test)
    t = train["treatment"].to_numpy()
    y = train["visit"].to_numpy(dtype=int)
    xt, yt = x_train[t == 1], y[t == 1]
    xc, yc = x_train[t == 0], y[t == 0]

    # Response model and T-learner: plain HGB per arm.
    mu1_raw = make_classifier(seed).fit(xt, yt)
    mu0_raw = make_classifier(seed).fit(xc, yc)
    m1 = mu1_raw.predict_proba(x_test)[:, 1]
    m0 = mu0_raw.predict_proba(x_test)[:, 1]

    # X-learner as in v1: isotonic-calibrated arm models for the pseudo-outcomes.
    cal1 = CalibratedClassifierCV(estimator=make_classifier(seed), method="isotonic", cv=5).fit(xt, yt)
    cal0 = CalibratedClassifierCV(estimator=make_classifier(seed), method="isotonic", cv=5).fit(xc, yc)
    p1 = cal1.predict_proba(x_test)[:, 1]
    d1 = yt - cal0.predict_proba(xt)[:, 1]
    d0 = cal1.predict_proba(xc)[:, 1] - yc
    tau1 = make_regressor(seed).fit(xt, d1)
    tau0 = make_regressor(seed + 1).fit(xc, d0)
    e = float(t.mean())
    tau_x = e * tau0.predict(x_test) + (1 - e) * tau1.predict(x_test)

    hist = test["history"].to_numpy(dtype=float)
    womens = test["womens"].to_numpy(dtype=float)
    return {
        "rfm": hist,
        "rule_womens": womens,
        "rule_womens_history": womens * 1e5 + hist,  # women's buyers first, then by history
        "response": m1,
        "t_learner": m1 - m0,
        "x_learner": tau_x,
        "calibrated_ev": p1 * np.log1p(hist),
        "_mu1_raw": m1,
        "_mu0_raw": m0,
        "_p1_cal": p1,
    }


# --------------------------------------------------------------------------- selection and lift


def within_group_rank(score: np.ndarray, tiebreak: np.ndarray, groups: np.ndarray) -> np.ndarray:
    """Rank 0 = best, computed separately inside each group. Ties broken by `tiebreak`."""
    rank = np.empty(len(score), dtype=np.int64)
    for g in np.unique(groups):
        idx = np.flatnonzero(groups == g)
        order = np.lexsort((tiebreak[idx], -score[idx]))
        r = np.empty(len(idx), dtype=np.int64)
        r[order] = np.arange(len(idx))
        rank[idx] = r
    return rank


def select_mask(rank: np.ndarray, groups: np.ndarray, q: float) -> np.ndarray:
    sizes = pd.Series(groups).map(pd.Series(groups).value_counts()).to_numpy()
    k = np.floor(q * sizes + 0.5).astype(np.int64)
    return rank < k


def lift(mask: np.ndarray, t: np.ndarray, y: np.ndarray) -> float:
    a = y[mask & (t == 1)]
    b = y[mask & (t == 0)]
    return float(a.mean() - b.mean())


def cell_summary(mask: np.ndarray, t: np.ndarray, visit: np.ndarray, spend: np.ndarray) -> dict:
    tr = mask & (t == 1)
    co = mask & (t == 0)
    return {
        "n_selected": int(mask.sum()),
        "treated_n": int(tr.sum()),
        "control_n": int(co.sum()),
        "treated_visit_rate": float(visit[tr].mean()),
        "control_visit_rate": float(visit[co].mean()),
        "visit_lift": float(visit[tr].mean() - visit[co].mean()),
        "treated_spend": float(spend[tr].mean()),
        "control_spend": float(spend[co].mean()),
        "spend_lift": float(spend[tr].mean() - spend[co].mean()),
    }


def bootstrap_lifts(
    masks: dict[str, np.ndarray], t: np.ndarray, visit: np.ndarray, spend: np.ndarray, reps: int, seed: int
) -> dict[str, np.ndarray]:
    """Return {name: array (reps, 2)} of (visit lift, spend lift) under a treatment-stratified bootstrap.

    Customers are resampled with replacement within each arm. Shortlists stay fixed.
    The same draws are used for every mask, so differences between masks are paired.
    """
    rng = np.random.default_rng(seed)
    n = len(t)
    tr_idx = np.flatnonzero(t == 1)
    co_idx = np.flatnonzero(t == 0)
    names = list(masks)
    out = {name: np.empty((reps, 2)) for name in names}
    chunk_masks = 40
    batch = 100
    for start in range(0, reps, batch):
        size = min(batch, reps - start)
        w = np.zeros((size, n), dtype=np.float32)
        for b in range(size):
            draw = np.concatenate(
                [rng.choice(tr_idx, size=len(tr_idx)), rng.choice(co_idx, size=len(co_idx))]
            )
            w[b] = np.bincount(draw, minlength=n)
        for c0 in range(0, len(names), chunk_masks):
            chunk = names[c0 : c0 + chunk_masks]
            cols = []
            for name in chunk:
                m = masks[name]
                st = (m & (t == 1)).astype(np.float32)
                sc = (m & (t == 0)).astype(np.float32)
                cols += [st, st * visit, st * spend, sc, sc * visit, sc * spend]
            sums = w @ np.column_stack(cols).astype(np.float32)
            sums = sums.astype(np.float64)
            for j, name in enumerate(chunk):
                nt, vt, st_, nc, vc, sc_ = (sums[:, 6 * j + i] for i in range(6))
                out[name][start : start + size, 0] = vt / nt - vc / nc
                out[name][start : start + size, 1] = st_ / nt - sc_ / nc
    return out


def ci(draws: np.ndarray) -> tuple[float, float]:
    lo, hi = np.quantile(draws, [0.025, 0.975])
    return float(lo), float(hi)


def qini_curve(order: np.ndarray, t: np.ndarray, y: np.ndarray) -> np.ndarray:
    tt = t[order]
    yy = y[order]
    ct = np.cumsum(tt == 1)
    cc = np.cumsum(tt == 0)
    yt = np.cumsum((tt == 1) * yy)
    yc = np.cumsum((tt == 0) * yy)
    scaled = np.divide(yc * ct, cc, out=np.zeros(len(order)), where=cc > 0)
    return np.concatenate([[0.0], yt - scaled])


# --------------------------------------------------------------------------- balance


def covariate_balance(df: pd.DataFrame, arm_col: str = "treatment") -> pd.DataFrame:
    treated = df.loc[df[arm_col] == 1]
    control = df.loc[df[arm_col] == 0]
    columns = {c: df[c].astype(float) for c in NUMERIC_FEATURES}
    for c in CATEGORICAL_FEATURES:
        for v in sorted(df[c].astype(str).unique()):
            columns[f"{c}={v}"] = (df[c].astype(str) == v).astype(float)
    rows = []
    for name, values in columns.items():
        a = values.loc[treated.index]
        b = values.loc[control.index]
        sd = np.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
        smd = float((a.mean() - b.mean()) / sd) if sd > 0 else 0.0
        rows.append({"feature": name, "treated_mean": float(a.mean()), "control_mean": float(b.mean()),
                     "smd": smd, "abs_smd": abs(smd)})
    out = pd.DataFrame(rows)
    out["feature_field"] = out["feature"].str.split("=", n=1).str[0]
    return out.sort_values("abs_smd", ascending=False).reset_index(drop=True)


# --------------------------------------------------------------------------- cross-fitting


def crossfit_scores(df: pd.DataFrame, fold_seed: int, folds: int) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """Out-of-fold scores for every policy and the fold id of each row."""
    strat = df["treatment"].astype(str) + "_" + df["visit"].astype(str)
    skf = StratifiedKFold(n_splits=folds, shuffle=True, random_state=fold_seed)
    n = len(df)
    fold_id = np.empty(n, dtype=np.int64)
    scores: dict[str, np.ndarray] = {}
    for f, (tr, te) in enumerate(skf.split(np.zeros(n), strat)):
        fold_id[te] = f
        s = fit_and_score(df.iloc[tr], df.iloc[te])
        for key, val in s.items():
            scores.setdefault(key, np.empty(n))[te] = val
    rng = np.random.default_rng(10_000 + fold_seed)
    scores["random"] = rng.random(n)
    return scores, fold_id


def ranks_for(scores: dict[str, np.ndarray], fold_id: np.ndarray, fold_seed: int) -> dict[str, np.ndarray]:
    tiebreak = np.random.default_rng(20_000 + fold_seed).random(len(fold_id))
    return {p: within_group_rank(scores[p], tiebreak, fold_id) for p in POLICIES}


# --------------------------------------------------------------------------- legacy single split


def single_split(df: pd.DataFrame, seed: int, k: int) -> dict:
    """v1 protocol: one stratified 70/30 split, top-k of the test set by stable argsort."""
    strat = df["treatment"].astype(str) + "_" + df["visit"].astype(str)
    train, test = train_test_split(df, test_size=0.30, random_state=seed, stratify=strat)
    s = fit_and_score(train, test, seed=seed)
    s["random"] = np.random.default_rng(seed).random(len(test))
    t = test["treatment"].to_numpy()
    visit = test["visit"].to_numpy(dtype=float)
    spend = test["spend"].to_numpy(dtype=float)
    out = {}
    for p in POLICIES:
        chosen = np.argsort(-s[p], kind="stable")[:k]
        mask = np.zeros(len(test), dtype=bool)
        mask[chosen] = True
        out[p] = cell_summary(mask, t, visit, spend)
    yt = visit[t == 1]
    cal = {"brier_uncalibrated": float(brier_score_loss(yt, s["_mu1_raw"][t == 1])),
           "brier_isotonic": float(brier_score_loss(yt, s["_p1_cal"][t == 1]))}
    return {"test_n": int(len(test)), "k": k, "policies": out, "calibration": cal}


# --------------------------------------------------------------------------- profiles


def profile(df: pd.DataFrame, mask: np.ndarray) -> dict:
    sel = df.loc[mask]
    return {
        "history_mean": float(sel["history"].mean()),
        "recency_mean": float(sel["recency"].mean()),
        "womens_buyer_pct": float(100 * sel["womens"].mean()),
        "mens_buyer_pct": float(100 * sel["mens"].mean()),
        "both_buyer_pct": float(100 * ((sel["mens"] == 1) & (sel["womens"] == 1)).mean()),
        "newbie_pct": float(100 * sel["newbie"].mean()),
        "web_pct": float(100 * (sel["channel"] == "Web").mean()),
        "phone_pct": float(100 * (sel["channel"] == "Phone").mean()),
        "multichannel_pct": float(100 * (sel["channel"] == "Multichannel").mean()),
    }


# --------------------------------------------------------------------------- figures


def save_curves(curves: dict, path: Path, cap: float) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.2), dpi=170)
    for ax, metric, ylab in [
        (axes[0], "visit", "Visit lift in shortlist (percentage points)"),
        (axes[1], "spend", "Spend lift per selected customer ($)"),
    ]:
        for p in CURVE_POLICIES:
            c, mk = STYLE[p]
            qs = np.array(curves["q_grid"]) * 100
            est = np.array(curves[p][metric])
            lo = np.array(curves[p][f"{metric}_lo"])
            hi = np.array(curves[p][f"{metric}_hi"])
            scale = 100 if metric == "visit" else 1
            ls = "--" if p == "random" else "-"
            ax.plot(qs, est * scale, ls, color=c, marker=mk, markersize=6, linewidth=2, label=POLICIES[p])
            if p in ("rule_womens_history", "x_learner", "rfm"):
                ax.fill_between(qs, lo * scale, hi * scale, color=c, alpha=0.13, linewidth=0)
        ax.axvline(cap * 100, color=TEXT, linestyle=":", linewidth=1.6)
        ax.text(cap * 100 + 0.6, ax.get_ylim()[1] * 0.97, f"cap {cap:.1%}", va="top", fontsize=11, color=TEXT)
        ax.axhline(0, color="#9CA3AF", linewidth=0.8)
        ax.set_xlabel("Share of customers contacted, q (%)")
        ax.set_ylabel(ylab)
        ax.grid(alpha=0.2)
    axes[0].set_title("Incremental visits (primary)", loc="left", weight="bold")
    axes[1].set_title("Incremental spend (secondary)", loc="left", weight="bold")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=6, frameon=False, bbox_to_anchor=(0.5, -0.02))
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def save_qini(qini: dict, path: Path, cap: float) -> None:
    fig, ax = plt.subplots(figsize=(11, 5.0), dpi=170)
    x = np.array(qini["x"])
    for p in CURVE_POLICIES:
        c, _ = STYLE[p]
        ls = "--" if p == "random" else "-"
        ax.plot(x * 100, qini[p], ls, color=c, linewidth=2.2, label=POLICIES[p])
    ax.axvline(cap * 100, color=TEXT, linestyle=":", linewidth=1.6, label=f"Cap q = {cap:.1%}")
    ax.axhline(0, color="#9CA3AF", linewidth=0.8)
    ax.set_xlabel("Share of customers targeted (%), ranked by out-of-fold score")
    ax.set_ylabel("Cumulative incremental visits")
    ax.set_title("Qini curves, cross-fitted, canonical repeat", loc="left", weight="bold")
    ax.grid(alpha=0.2)
    ax.legend(frameon=False, ncol=2, loc="lower right")
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def save_tradeoff(at_cap: dict, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(11.5, 6.0), dpi=170)
    for p in MAIN_POLICIES:
        r = at_cap[p]
        c, mk = STYLE[p]
        ax.errorbar(
            100 * r["visit_lift"], r["spend_lift"],
            xerr=[[100 * (r["visit_lift"] - r["visit_ci"][0])], [100 * (r["visit_ci"][1] - r["visit_lift"])]],
            yerr=[[r["spend_lift"] - r["spend_ci"][0]], [r["spend_ci"][1] - r["spend_lift"]]],
            fmt=mk, color=c, markersize=11, elinewidth=1.4, capsize=3, alpha=0.9, label=POLICIES[p],
        )
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(1.01, 1.0), markerscale=0.9)
    ax.axhline(0, color="#9CA3AF", linewidth=0.8)
    ax.set_xlabel("Visit lift in shortlist (percentage points)")
    ax.set_ylabel("Spend lift per selected customer ($)")
    ax.set_title("Visits vs spend at the cap, 95% bootstrap intervals", loc="left", weight="bold")
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def save_split_sensitivity(split: dict, legacy_seed: int, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(10, 5.4), dpi=170)
    pols = ["rfm", "rule_womens_history", "response", "t_learner", "x_learner"]
    for i, p in enumerate(pols):
        vals = 100 * np.array(split["visit_lift"][p])
        c, mk = STYLE[p]
        jitter = np.linspace(-0.18, 0.18, len(vals))
        ax.scatter(np.full(len(vals), i) + jitter, vals, color=c, marker=mk, s=45, alpha=0.8)
        j = split["seeds"].index(legacy_seed) if legacy_seed in split["seeds"] else None
        rest = np.delete(vals, j) if j is not None else vals
        ax.hlines(rest.mean(), i - 0.3, i + 0.3, color=TEXT, linewidth=2)
        if j is not None:
            ax.scatter([i + jitter[j]], [vals[j]], s=180, facecolors="none", edgecolors=TEXT, linewidths=1.8)
    short = {"rfm": "RFM", "rule_womens_history": "Rule: women's\nbuyers by history", "response": "Response\nmodel",
             "t_learner": "T-learner", "x_learner": "X-learner"}
    ax.set_xticks(range(len(pols)), [short[p] for p in pols])
    ax.set_ylabel("Visit lift in top 1,500 (pp)")
    ax.set_title(f"v1 pipeline on {len(split['seeds'])} different 70/30 splits (circle = seed {legacy_seed}, bar = mean of others)",
                 loc="left", weight="bold")
    ax.grid(axis="y", alpha=0.2)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def save_balance(balance: pd.DataFrame, path: Path) -> None:
    rows = []
    for field, g in balance.groupby("feature_field", sort=True):
        r = g.loc[g["abs_smd"].idxmax()]
        rows.append({"feature": field, "smd": r["smd"], "abs_smd": r["abs_smd"]})
    sel = pd.DataFrame(rows).sort_values("smd")
    fig, ax = plt.subplots(figsize=(7.5, 4.2), dpi=170)
    ax.barh(sel["feature"], sel["smd"], color=["#0072B2" if v < 0.1 else "#D55E00" for v in sel["abs_smd"]], height=0.65)
    for v in (-0.1, 0.1):
        ax.axvline(v, color="#6B7280", linestyle="--", linewidth=1)
    ax.axvline(0, color="#374151", linewidth=0.8)
    ax.set_xlim(-0.12, 0.12)
    ax.set_xlabel("Largest standardised mean difference per field")
    ax.set_title("Pre-campaign balance: women's email vs no email", loc="left", weight="bold")
    ax.grid(axis="x", alpha=0.2)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def save_calibration(y: np.ndarray, raw: np.ndarray, cal: np.ndarray, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 5.0), dpi=170)
    ax.plot([0, 0.4], [0, 0.4], "--", color="#9CA3AF", label="Perfect calibration")
    for vals, label, c, mk in [(raw, "Single HGB model", "#0072B2", "o"), (cal, "Isotonic, 5-model average", "#D55E00", "s")]:
        obs, pred = calibration_curve(y, vals, n_bins=10, strategy="quantile")
        ax.plot(pred, obs, marker=mk, color=c, linewidth=2, label=f"{label} (Brier {brier_score_loss(y, vals):.5f})")
    ax.set(xlim=(0, 0.4), ylim=(0, 0.4), xlabel="Mean predicted visit probability", ylabel="Observed visit rate")
    ax.set_title("Calibration, treated customers, out-of-fold", loc="left", weight="bold")
    ax.grid(alpha=0.2)
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# --------------------------------------------------------------------------- main analysis


def run_tier1(args, df_all: pd.DataFrame, out: Path, results: dict) -> None:
    df = two_arm(df_all)
    n = len(df)
    t = df["treatment"].to_numpy()
    visit = df["visit"].to_numpy(dtype=float)
    spend = df["spend"].to_numpy(dtype=float)
    q = args.q

    balance = covariate_balance(df)
    balance.to_csv(out / "covariate_balance.csv", index=False)
    by_field = balance.groupby("feature_field")["abs_smd"].max()
    save_balance(balance, out / "balance.png")

    results["data"].update({
        "two_arm_n": int(n),
        "treated_n": int(t.sum()),
        "control_n": int(n - t.sum()),
        "overall": {
            "treated_visit_rate": float(visit[t == 1].mean()),
            "control_visit_rate": float(visit[t == 0].mean()),
            "visit_lift": float(visit[t == 1].mean() - visit[t == 0].mean()),
            "treated_spend": float(spend[t == 1].mean()),
            "control_spend": float(spend[t == 0].mean()),
            "spend_lift": float(spend[t == 1].mean() - spend[t == 0].mean()),
            "share_zero_spend": float((spend == 0).mean()),
            "visit_rate_all": float(visit.mean()),
            "conversion_rate_all": float(df["conversion"].mean()),
            "visits_per_conversion": float(visit.mean() / df["conversion"].mean()),
            "max_spend": float(spend.max()),
        },
        "balance": {
            "max_abs_smd": float(by_field.max()),
            "fields": int(len(by_field)),
            "fields_under_010": int((by_field < 0.10).sum()),
        },
    })

    # ---- repeated cross-fitting
    repeat_lifts = {p: {"visit": [], "spend": [], "visit_old": [], "spend_old": []} for p in POLICIES}
    canonical = None
    for rep in range(args.repeats):
        t0 = time.time()
        scores, fold_id = crossfit_scores(df, rep, args.folds)
        ranks = ranks_for(scores, fold_id, rep)
        for p in POLICIES:
            m = select_mask(ranks[p], fold_id, q)
            m_old = select_mask(ranks[p], fold_id, LEGACY_Q)
            repeat_lifts[p]["visit"].append(lift(m, t, visit))
            repeat_lifts[p]["spend"].append(lift(m, t, spend))
            repeat_lifts[p]["visit_old"].append(lift(m_old, t, visit))
            repeat_lifts[p]["spend_old"].append(lift(m_old, t, spend))
        if rep == args.canonical_seed:
            canonical = (scores, fold_id, ranks)
        print(f"  cross-fit repeat {rep} done in {time.time() - t0:.0f}s", flush=True)

    scores, fold_id, ranks = canonical
    masks = {p: select_mask(ranks[p], fold_id, q) for p in POLICIES}
    masks_old = {f"old::{p}": select_mask(ranks[p], fold_id, LEGACY_Q) for p in POLICIES}
    masks_curve = {f"q{qq}::{p}": select_mask(ranks[p], fold_id, qq) for qq in Q_GRID for p in CURVE_POLICIES}
    all_masks = {**masks, **masks_old, **masks_curve}
    t0 = time.time()
    boot = bootstrap_lifts(all_masks, t, visit, spend, args.bootstrap_reps, seed=777)
    print(f"  bootstrap ({args.bootstrap_reps} draws) done in {time.time() - t0:.0f}s", flush=True)

    at_cap = {}
    for p in POLICIES:
        r = cell_summary(masks[p], t, visit, spend)
        b = boot[p]
        r.update({
            "visit_ci": ci(b[:, 0]), "spend_ci": ci(b[:, 1]),
            "visit_se": float(b[:, 0].std(ddof=1)), "spend_se": float(b[:, 1].std(ddof=1)),
            "repeat_visit_mean": float(np.mean(repeat_lifts[p]["visit"])),
            "repeat_visit_sd": float(np.std(repeat_lifts[p]["visit"], ddof=1)) if args.repeats > 1 else 0.0,
            "repeat_spend_mean": float(np.mean(repeat_lifts[p]["spend"])),
            "repeat_spend_sd": float(np.std(repeat_lifts[p]["spend"], ddof=1)) if args.repeats > 1 else 0.0,
            "repeat_visit_values": repeat_lifts[p]["visit"],
            "repeat_spend_values": repeat_lifts[p]["spend"],
        })
        at_cap[p] = r

    old_cap = {}
    for p in POLICIES:
        r = cell_summary(masks_old[f"old::{p}"], t, visit, spend)
        b = boot[f"old::{p}"]
        r.update({
            "visit_ci": ci(b[:, 0]), "spend_ci": ci(b[:, 1]),
            "repeat_visit_mean": float(np.mean(repeat_lifts[p]["visit_old"])),
            "repeat_visit_sd": float(np.std(repeat_lifts[p]["visit_old"], ddof=1)) if args.repeats > 1 else 0.0,
            "repeat_spend_mean": float(np.mean(repeat_lifts[p]["spend_old"])),
            "repeat_spend_sd": float(np.std(repeat_lifts[p]["spend_old"], ddof=1)) if args.repeats > 1 else 0.0,
        })
        old_cap[p] = r

    def paired(ref: str) -> dict:
        res = {}
        for p in POLICIES:
            if p == ref:
                continue
            d = boot[p] - boot[ref]
            res[p] = {
                "visit_diff": at_cap[p]["visit_lift"] - at_cap[ref]["visit_lift"],
                "visit_ci": ci(d[:, 0]), "visit_se": float(d[:, 0].std(ddof=1)),
                "visit_share_draws_positive": float((d[:, 0] > 0).mean()),
                "spend_diff": at_cap[p]["spend_lift"] - at_cap[ref]["spend_lift"],
                "spend_ci": ci(d[:, 1]), "spend_se": float(d[:, 1].std(ddof=1)),
                "spend_share_draws_positive": float((d[:, 1] > 0).mean()),
            }
        return res

    diffs = {"vs_rfm": paired("rfm"), "vs_rule_womens_history": paired("rule_womens_history")}

    # ---- curves
    curves = {"q_grid": Q_GRID}
    for p in CURVE_POLICIES:
        c = {k: [] for k in ("visit", "visit_lo", "visit_hi", "spend", "spend_lo", "spend_hi")}
        for qq in Q_GRID:
            m = masks_curve[f"q{qq}::{p}"]
            b = boot[f"q{qq}::{p}"]
            c["visit"].append(lift(m, t, visit))
            c["spend"].append(lift(m, t, spend))
            lo, hi = ci(b[:, 0]); c["visit_lo"].append(lo); c["visit_hi"].append(hi)
            lo, hi = ci(b[:, 1]); c["spend_lo"].append(lo); c["spend_hi"].append(hi)
        curves[p] = c
    # policies that beat the women's rule on visits at each q (point estimate)
    curves["x_minus_rule_visit"] = [
        curves["x_learner"]["visit"][i] - curves["rule_womens_history"]["visit"][i] for i in range(len(Q_GRID))
    ]
    curves["rfm_at_or_below_random_visit"] = [
        qq for i, qq in enumerate(Q_GRID) if curves["rfm"]["visit"][i] <= curves["random"]["visit"][i]
    ]
    save_curves(curves, out / "uplift_at_q.png", q)

    # ---- qini (pooled out-of-fold ranking by within-fold percentile)
    sizes = pd.Series(fold_id).map(pd.Series(fold_id).value_counts()).to_numpy()
    pct_rank = {p: (ranks[p] + 0.5) / sizes for p in POLICIES}
    grid_idx = np.linspace(0, n, 201).astype(int)
    qini = {"x": (grid_idx / n).tolist()}
    for p in CURVE_POLICIES:
        order = np.argsort(pct_rank[p], kind="stable")
        qini[p] = qini_curve(order, t, visit)[grid_idx].tolist()
    cap_idx = int(round(q * n))
    qini["at_cap"] = {
        p: float(qini_curve(np.argsort(pct_rank[p], kind="stable"), t, visit)[cap_idx]) for p in CURVE_POLICIES
    }
    save_qini(qini, out / "qini_v2.png", q)

    # ---- tradeoff, overlap, profiles
    save_tradeoff(at_cap, out / "tradeoff_visit_vs_spend.png")
    jac = {}
    for a in POLICIES:
        jac[a] = {}
        for b_ in POLICIES:
            inter = int((masks[a] & masks[b_]).sum())
            union = int((masks[a] | masks[b_]).sum())
            jac[a][b_] = inter / union
    profiles = {"all_customers": profile(df, np.ones(n, dtype=bool))}
    for p in POLICIES:
        profiles[p] = profile(df, masks[p])
    pd.DataFrame(profiles).T.to_csv(out / "shortlist_profiles.csv")
    pd.DataFrame(jac).to_csv(out / "jaccard.csv")
    # Per-customer audit file: lets anyone recompute any lift at the cap by hand.
    audit = df[["segment", "treatment", "visit", "spend"] + FEATURES].copy()
    audit.insert(0, "row", np.arange(n))
    audit["fold"] = fold_id
    for p in POLICIES:
        audit[f"score_{p}"] = scores[p]
        audit[f"rank_in_fold_{p}"] = ranks[p]
        audit[f"selected_{p}"] = masks[p].astype(int)
    audit["mu1_raw"] = scores["_mu1_raw"]
    audit["mu0_raw"] = scores["_mu0_raw"]
    audit["p1_isotonic"] = scores["_p1_cal"]
    audit.to_csv(out / "canonical_scores.csv", index=False, float_format="%.17g")
    # women's-buyer composition inside model shortlists explains the rule result
    composition = {p: {
        "share_womens_buyers": float(df.loc[masks[p], "womens"].mean()),
        "share_womens_only": float(((df["womens"] == 1) & (df["mens"] == 0))[masks[p]].mean()),
    } for p in POLICIES}

    # ---- economics
    margins = sorted(set([args.margin] + list(args.margin_sensitivity)))
    economics = {"margins": margins, "default_margin": args.margin, "break_even": {}}
    for p in POLICIES:
        economics["break_even"][p] = {
            str(mg): {
                "est": mg * at_cap[p]["spend_lift"],
                "lo": mg * at_cap[p]["spend_ci"][0],
                "hi": mg * at_cap[p]["spend_ci"][1],
            }
            for mg in margins
        }

    # ---- sample size to separate best model from the women's rule
    # Reported for every model. "best_model" = highest canonical visit lift.
    best_model = max(MODEL_POLICIES, key=lambda p: at_cap[p]["visit_lift"])
    sample_size = {"best_model": best_model,
                   "note": "Assumes the observed difference is the true difference and SE shrinks with 1/sqrt(n).",
                   "by_model": {}}
    for p in MODEL_POLICIES:
        d = diffs["vs_rule_womens_history"][p]
        se, diff = d["visit_se"], d["visit_diff"]
        multiplier = (2 * se / abs(diff)) ** 2 if diff != 0 else float("inf")
        sample_size["by_model"][p] = {
            "visit_diff": diff, "visit_se": se, "z": diff / se,
            "multiplier_for_2se": multiplier, "customers_needed_two_arm": multiplier * n,
        }

    # ---- calibration and R squared (pooled out-of-fold, canonical repeat)
    yt = visit[t == 1]
    brier_raw = float(brier_score_loss(yt, scores["_mu1_raw"][t == 1]))
    brier_cal = float(brier_score_loss(yt, scores["_p1_cal"][t == 1]))
    save_calibration(yt, scores["_mu1_raw"][t == 1], scores["_p1_cal"][t == 1], out / "calibration_v2.png")
    pred_arm = np.where(t == 1, scores["_mu1_raw"], scores["_mu0_raw"])
    r2_visit = float(1 - np.mean((visit - pred_arm) ** 2) / np.var(visit))
    r2_by_arm = {
        "treated": float(1 - np.mean((yt - scores["_mu1_raw"][t == 1]) ** 2) / np.var(yt)),
        "control": float(1 - np.mean((visit[t == 0] - scores["_mu0_raw"][t == 0]) ** 2) / np.var(visit[t == 0])),
    }

    # ---- legacy single split (continuity with v1) and split sensitivity
    t0 = time.time()
    legacy = single_split(df, 42, LEGACY_K)
    legacy["reproduces_v1"] = {
        "x_learner_visit_lift": legacy["policies"]["x_learner"]["visit_lift"],
        "rfm_spend_lift": legacy["policies"]["rfm"]["spend_lift"],
        "v1_x_learner_visit_lift": 0.09474069741186343,
        "v1_rfm_spend_lift": 1.9962275663077276,
    }
    legacy["reproduces_v1"]["match"] = bool(
        abs(legacy["reproduces_v1"]["x_learner_visit_lift"] - 0.09474069741186343) < 1e-9
        and abs(legacy["reproduces_v1"]["rfm_spend_lift"] - 1.9962275663077276) < 1e-9
    )
    seeds = list(range(args.split_seeds))
    if 42 not in seeds:
        seeds.append(42)
    split = {"seeds": seeds, "visit_lift": {p: [] for p in POLICIES}, "spend_lift": {p: [] for p in POLICIES}}
    for s in seeds:
        res = legacy if s == 42 else single_split(df, s, LEGACY_K)
        for p in POLICIES:
            split["visit_lift"][p].append(res["policies"][p]["visit_lift"])
            split["spend_lift"][p].append(res["policies"][p]["spend_lift"])
    others = [i for i, s in enumerate(seeds) if s != 42]
    xv = np.array(split["visit_lift"]["x_learner"])
    split["summary"] = {}
    for p in POLICIES:
        v = np.array(split["visit_lift"][p])[others]
        sp = np.array(split["spend_lift"][p])[others]
        split["summary"][p] = {"visit_mean": float(v.mean()), "visit_min": float(v.min()), "visit_max": float(v.max()),
                               "spend_mean": float(sp.mean()), "spend_min": float(sp.min()), "spend_max": float(sp.max())}
    split["seed42_x_learner_rank"] = int(1 + (xv[others] > xv[seeds.index(42)]).sum())
    split["n_other_seeds"] = len(others)
    best_spend = [max(MAIN_POLICIES, key=lambda p: split["spend_lift"][p][i]) for i in others]
    best_visit = [max(MAIN_POLICIES, key=lambda p: split["visit_lift"][p][i]) for i in others]
    split["best_spend_counts"] = {p: best_spend.count(p) for p in MAIN_POLICIES}
    split["best_visit_counts"] = {p: best_visit.count(p) for p in MAIN_POLICIES}
    v1_pols = ["random", "rfm", "calibrated_ev", "x_learner"]
    best_spend_v1 = [max(v1_pols, key=lambda p: split["spend_lift"][p][i]) for i in others]
    split["best_spend_counts_v1_policies"] = {p: best_spend_v1.count(p) for p in v1_pols}
    x_vs_rfm = [split["visit_lift"]["x_learner"][i] > split["visit_lift"]["rfm"][i] for i in others]
    x_vs_rule = [split["visit_lift"]["x_learner"][i] > split["visit_lift"]["rule_womens_history"][i] for i in others]
    split["x_beats_rfm_visit_count"] = int(sum(x_vs_rfm))
    split["x_beats_rule_visit_count"] = int(sum(x_vs_rule))
    save_split_sensitivity(split, 42, out / "split_sensitivity.png")
    print(f"  legacy split and {len(others)} other splits done in {time.time() - t0:.0f}s", flush=True)

    # ---- tables
    rows = []
    for p in POLICIES:
        r = at_cap[p]
        rows.append({
            "policy": POLICIES[p], "key": p, "n_selected": r["n_selected"], "treated_n": r["treated_n"],
            "control_n": r["control_n"], "visit_lift": r["visit_lift"], "visit_ci_low": r["visit_ci"][0],
            "visit_ci_high": r["visit_ci"][1], "spend_lift": r["spend_lift"], "spend_ci_low": r["spend_ci"][0],
            "spend_ci_high": r["spend_ci"][1], "repeat_visit_mean": r["repeat_visit_mean"],
            "repeat_visit_sd": r["repeat_visit_sd"], "repeat_spend_mean": r["repeat_spend_mean"],
            "repeat_spend_sd": r["repeat_spend_sd"],
            f"break_even_margin_{args.margin}": economics["break_even"][p][str(args.margin)]["est"],
        })
    pd.DataFrame(rows).to_csv(out / "shortlist_metrics_at_cap.csv", index=False)
    drows = []
    for ref, block in diffs.items():
        for p, d in block.items():
            drows.append({"reference": ref, "policy": p, **{k: (v if not isinstance(v, tuple) else None) for k, v in d.items()},
                          "visit_ci_low": d["visit_ci"][0], "visit_ci_high": d["visit_ci"][1],
                          "spend_ci_low": d["spend_ci"][0], "spend_ci_high": d["spend_ci"][1]})
    pd.DataFrame(drows).drop(columns=["visit_ci", "spend_ci"]).to_csv(out / "paired_differences.csv", index=False)
    pd.DataFrame([{"policy": p, **{k: v for k, v in r.items() if not isinstance(v, (list, tuple))},
                   "visit_ci_low": r["visit_ci"][0], "visit_ci_high": r["visit_ci"][1],
                   "spend_ci_low": r["spend_ci"][0], "spend_ci_high": r["spend_ci"][1]}
                  for p, r in old_cap.items()]).to_csv(out / "shortlist_metrics_old_cap.csv", index=False)
    pd.DataFrame([{"policy": p, **r} for p, r in legacy["policies"].items()]).to_csv(
        out / "legacy_single_split_seed42.csv", index=False)
    pd.DataFrame({"seed": seeds, **{f"{p}_visit": split["visit_lift"][p] for p in POLICIES},
                  **{f"{p}_spend": split["spend_lift"][p] for p in POLICIES}}).to_csv(
        out / "split_sensitivity.csv", index=False)
    curve_rows = []
    for p in CURVE_POLICIES:
        for i, qq in enumerate(Q_GRID):
            curve_rows.append({"policy": p, "q": qq, **{k: curves[p][k][i] for k in curves[p]}})
    pd.DataFrame(curve_rows).to_csv(out / "uplift_at_q.csv", index=False)

    results["design"].update({
        "q": q,
        "q_source": "Hillstrom challenge question: best 10,000 of 64,000 customers",
        "folds": args.folds,
        "repeats": args.repeats,
        "fold_seeds": list(range(args.repeats)),
        "canonical_seed": args.canonical_seed,
        "selected_n_at_cap": int(masks["random"].sum()),
        "legacy_q": LEGACY_Q,
        "legacy_k": LEGACY_K,
        "legacy_test_n": LEGACY_TEST_N,
        "selected_n_at_old_cap": int(masks_old["old::random"].sum()),
        "bootstrap_reps": args.bootstrap_reps,
        "bootstrap_scheme": "Customers resampled with replacement within each arm. Shortlists held fixed. Same draws for all policies.",
        "features": FEATURES,
        "model_seed": MODEL_SEED,
        "policies": POLICIES,
    })
    results["crossfit"] = {
        "at_cap": at_cap,
        "old_cap": old_cap,
        "diffs": diffs,
        "curves": curves,
        "qini_at_cap": qini["at_cap"],
        "qini_curves": {k: v for k, v in qini.items() if k != "at_cap"},
        "jaccard": jac,
        "profiles": profiles,
        "composition": composition,
        "economics": economics,
        "sample_size": sample_size,
        "calibration": {"brier_single_model": brier_raw, "brier_isotonic_5model": brier_cal,
                        "note": "Isotonic result averages 5 calibrated fold models. It mixes calibration with averaging."},
        "r2_visit_out_of_fold": r2_visit,
        "r2_visit_by_arm": r2_by_arm,
    }
    results["legacy"] = legacy
    results["split_sensitivity"] = split


# --------------------------------------------------------------------------- tier 2

ARMS = {"none": "No E-Mail", "womens": "Womens E-Mail", "mens": "Mens E-Mail"}


def run_tier2(args, df_all: pd.DataFrame, out: Path, results: dict) -> None:
    """Two-email decision on all 64,000 customers, evaluated by inverse-probability weighting."""
    df = df_all.copy().reset_index(drop=True)
    inv = {v: k for k, v in ARMS.items()}
    arm = df["segment"].map(inv).to_numpy()
    n = len(df)
    visit = df["visit"].to_numpy(dtype=float)
    spend = df["spend"].to_numpy(dtype=float)
    shares = {a: float((arm == a).mean()) for a in ARMS}
    q = args.q

    # cross-fitted per-arm visit models (T-learner style), canonical fold seed
    strat = df["segment"] + "_" + df["visit"].astype(str)
    skf = StratifiedKFold(n_splits=args.folds, shuffle=True, random_state=args.canonical_seed)
    fold_id = np.empty(n, dtype=np.int64)
    mu = {a: np.empty(n) for a in ARMS}
    for f, (tr, te) in enumerate(skf.split(np.zeros(n), strat)):
        fold_id[te] = f
        x_tr, x_te = transform_features(df.iloc[tr], df.iloc[te])
        arm_tr = arm[tr]
        for a in ARMS:
            m = make_classifier().fit(x_tr[arm_tr == a], visit[tr][arm_tr == a].astype(int))
            mu[a][te] = m.predict_proba(x_te)[:, 1]
    up_w = mu["womens"] - mu["none"]
    up_m = mu["mens"] - mu["none"]
    tiebreak = np.random.default_rng(30_000).random(n)
    hist = df["history"].to_numpy(dtype=float)
    mens_buyer = df["mens"].to_numpy() == 1

    # Each policy: (score for ranking, email assigned to a selected customer)
    best_email = np.where(up_m > up_w, "mens", "womens")
    rule_email = np.where(mens_buyer, "mens", "womens")  # past men's buyers (including both-category buyers)
    policies = {
        "uplift_womens": (up_w, np.full(n, "womens")),
        "uplift_mens": (up_m, np.full(n, "mens")),
        "uplift_best_email": (np.maximum(up_w, up_m), best_email),
        "rule_buyer_category": (hist, rule_email),
        "random_womens": (np.random.default_rng(31_000).random(n), np.full(n, "womens")),
        "random_mens": (np.random.default_rng(32_000).random(n), np.full(n, "mens")),
    }
    labels = {
        "uplift_womens": "Uplift model, women's email only",
        "uplift_mens": "Uplift model, men's email only",
        "uplift_best_email": "Uplift model, best email per customer",
        "rule_buyer_category": "Rule: men's buyers get men's email, others women's, by history",
        "random_womens": "Random, women's email",
        "random_mens": "Random, men's email",
    }
    assign = {}
    for p, (score, email) in policies.items():
        rank = within_group_rank(score, tiebreak, fold_id)
        sel = select_mask(rank, fold_id, q)
        a = np.where(sel, email, "none")
        assign[p] = a
    sel_share = {p: float((assign[p] != "none").mean()) for p in policies}
    prop = np.array([shares[a] for a in arm])

    def ipw_value(a_pol: np.ndarray, w: np.ndarray, y: np.ndarray) -> np.ndarray:
        """Hajek IPW estimate of mean outcome under policy, normalised per contacted customer vs no email.

        w has shape (B, n) of bootstrap counts (or a single row of ones).
        """
        match = (a_pol == arm).astype(float) / prop
        none = (arm == "none").astype(float) / shares["none"]
        v_pol = (w @ (match * y)) / (w @ match)
        v_none = (w @ (none * y)) / (w @ none)
        contacted = (a_pol != "none").mean()
        return (v_pol - v_none) / contacted

    ones = np.ones((1, n))
    point = {p: {"visit": float(ipw_value(assign[p], ones, visit)[0]),
                 "spend": float(ipw_value(assign[p], ones, spend)[0])} for p in policies}

    reps = args.bootstrap_reps
    rng = np.random.default_rng(888)
    idx_by_arm = {a: np.flatnonzero(arm == a) for a in ARMS}
    draws = {p: np.empty((reps, 2)) for p in policies}
    batch = 100
    for s0 in range(0, reps, batch):
        size = min(batch, reps - s0)
        w = np.zeros((size, n))
        for b in range(size):
            d = np.concatenate([rng.choice(ix, size=len(ix)) for ix in idx_by_arm.values()])
            w[b] = np.bincount(d, minlength=n)
        for p in policies:
            draws[p][s0 : s0 + size, 0] = ipw_value(assign[p], w, visit)
            draws[p][s0 : s0 + size, 1] = ipw_value(assign[p], w, spend)
    summary = {}
    for p in policies:
        summary[p] = {
            "label": labels[p],
            "visit": point[p]["visit"], "visit_ci": ci(draws[p][:, 0]),
            "spend": point[p]["spend"], "spend_ci": ci(draws[p][:, 1]),
            "selected_share": sel_share[p],
            "share_sent_mens": float((assign[p] == "mens").mean() / max(sel_share[p], 1e-12)),
        }
    refs = ["uplift_womens", "rule_buyer_category", "random_mens"]
    diffs = {}
    for ref in refs:
        diffs[f"vs_{ref}"] = {}
        for p in policies:
            if p == ref:
                continue
            d = draws[p] - draws[ref]
            diffs[f"vs_{ref}"][p] = {
                "visit_diff": point[p]["visit"] - point[ref]["visit"], "visit_ci": ci(d[:, 0]),
                "spend_diff": point[p]["spend"] - point[ref]["spend"], "spend_ci": ci(d[:, 1]),
            }
    # women's-email shortlist from tier 1 framing, but evaluated on 64,000 with IPW, as a consistency check
    pd.DataFrame([{"policy": p, **{k: v for k, v in s.items() if not isinstance(v, tuple)},
                   "visit_ci_low": s["visit_ci"][0], "visit_ci_high": s["visit_ci"][1],
                   "spend_ci_low": s["spend_ci"][0], "spend_ci_high": s["spend_ci"][1]}
                  for p, s in summary.items()]).to_csv(out / "two_email_policies.csv", index=False)
    save_two_email(summary, out / "two_email.png")
    results["tier2"] = {
        "n": int(n),
        "arm_shares": shares,
        "q": q,
        "fold_seed": args.canonical_seed,
        "estimator": "Hajek IPW with empirical arm shares. Incremental outcome per contacted customer relative to sending no email.",
        "policies": summary,
        "diffs": diffs,
        "share_customers_men_better": float((up_m > up_w).mean()),
    }


def save_two_email(summary: dict, path: Path) -> None:
    order = ["random_womens", "random_mens", "uplift_womens", "rule_buyer_category", "uplift_best_email", "uplift_mens"]
    short = {
        "random_womens": "Random, women's email",
        "random_mens": "Random, men's email",
        "uplift_womens": "Uplift, women's only",
        "uplift_mens": "Uplift, men's only",
        "uplift_best_email": "Uplift, best email each",
        "rule_buyer_category": "Rule: buyer category",
    }
    colors = {"random_womens": "#999999", "random_mens": "#BBBBBB", "uplift_womens": "#D55E00",
              "uplift_mens": "#0072B2", "uplift_best_email": "#009E73", "rule_buyer_category": "#E69F00"}
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8), dpi=170)
    for ax, metric, scale, lab in [(axes[0], "visit", 100, "Incremental visits per contacted customer (pp)"),
                                   (axes[1], "spend", 1, "Incremental spend per contacted customer ($)")]:
        for i, p in enumerate(order):
            s = summary[p]
            est = s[metric] * scale
            lo, hi = s[f"{metric}_ci"][0] * scale, s[f"{metric}_ci"][1] * scale
            ax.errorbar(est, i, xerr=[[est - lo], [hi - est]], fmt="o", color=colors[p], markersize=9, capsize=3, elinewidth=1.6)
        ax.set_yticks(range(len(order)), [short[p] for p in order])
        ax.axvline(0, color="#9CA3AF", linewidth=0.8)
        ax.set_xlabel(lab)
        ax.grid(axis="x", alpha=0.2)
    axes[1].set_yticklabels([])
    axes[0].set_title("Two-email decision, all 64,000, IPW, 95% intervals", loc="left", weight="bold")
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# --------------------------------------------------------------------------- entry


def redraw_figures(out: Path) -> None:
    """Rebuild all figures from results.json and the saved CSVs. Takes seconds."""
    r = json.loads((out / "results.json").read_text(encoding="utf-8"))
    cf = r["crossfit"]
    q = r["design"]["q"]
    save_balance(pd.read_csv(out / "covariate_balance.csv"), out / "balance.png")
    save_curves(cf["curves"], out / "uplift_at_q.png", q)
    save_qini(cf["qini_curves"], out / "qini_v2.png", q)
    at_cap = {p: {**v, "visit_ci": tuple(v["visit_ci"]), "spend_ci": tuple(v["spend_ci"])} for p, v in cf["at_cap"].items()}
    save_tradeoff(at_cap, out / "tradeoff_visit_vs_spend.png")
    save_split_sensitivity(r["split_sensitivity"], 42, out / "split_sensitivity.png")
    audit = pd.read_csv(out / "canonical_scores.csv")
    tr = audit["treatment"] == 1
    save_calibration(audit.loc[tr, "visit"].to_numpy(), audit.loc[tr, "mu1_raw"].to_numpy(),
                     audit.loc[tr, "p1_isotonic"].to_numpy(), out / "calibration_v2.png")
    if "tier2" in r:
        save_two_email(r["tier2"]["policies"], out / "two_email.png")
    print(f"Redrew figures in {out}")


def main() -> None:
    args = parse_args()
    if args.figures_only:
        redraw_figures(args.output_dir.resolve())
        return
    start = time.time()
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    data_path = args.data.resolve()
    digest = md5sum(data_path)
    if digest != EXPECTED_MD5:
        print(f"WARNING: data md5 {digest} differs from expected {EXPECTED_MD5}", file=sys.stderr)
    df_all = load_data(data_path)
    results = {
        "meta": {"script": "prospect_selection_v2.py", "quick": bool(args.quick)},
        "data": {"source": DATA_URL, "file": "data/hillstrom.csv", "md5": digest, "md5_expected": EXPECTED_MD5,
                 "md5_ok": digest == EXPECTED_MD5, "source_rows": int(len(df_all)),
                 "outcome_window": "Two weeks after the email (Hillstrom 2008)"},
        "design": {"primary_outcome": "visit", "secondary_outcome": "spend (gross revenue)"},
    }
    print("Tier 1: cross-fitted evaluation on Womens E-Mail vs No E-Mail", flush=True)
    run_tier1(args, df_all, out, results)
    if not args.skip_tier2:
        print("Tier 2: two-email extension on all customers", flush=True)
        t0 = time.time()
        run_tier2(args, df_all, out, results)
        print(f"  tier 2 done in {time.time() - t0:.0f}s", flush=True)
    results["meta"]["run_seconds"] = round(time.time() - start, 1)
    with (out / "results.json").open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, default=lambda o: list(o) if isinstance(o, tuple) else str(o))

    # console summary
    cf = results["crossfit"]["at_cap"]
    print(f"\nCap q = {args.q:.5f}, {results['design']['selected_n_at_cap']:,} of {results['data']['two_arm_n']:,} selected")
    print(f"{'policy':34s} {'visit pp':>9s} {'95% CI':>17s} {'rep mean±sd':>14s} {'spend $':>8s} {'95% CI':>17s}")
    for p in POLICIES:
        r = cf[p]
        print(f"{POLICIES[p]:34s} {100*r['visit_lift']:9.2f} [{100*r['visit_ci'][0]:6.2f},{100*r['visit_ci'][1]:6.2f}]"
              f" {100*r['repeat_visit_mean']:7.2f}±{100*r['repeat_visit_sd']:4.2f}"
              f" {r['spend_lift']:8.2f} [{r['spend_ci'][0]:6.2f},{r['spend_ci'][1]:6.2f}]")
    leg = results["legacy"]["reproduces_v1"]
    print(f"\nLegacy seed 42, K=1,500: X-learner visit {leg['x_learner_visit_lift']:.4f}, RFM spend {leg['rfm_spend_lift']:.4f}, match v1: {leg['match']}")
    print(f"Run time {results['meta']['run_seconds']}s. Outputs in {out}")


if __name__ == "__main__":
    main()
