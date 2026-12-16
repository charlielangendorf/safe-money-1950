#!/usr/bin/env python3
"""
Build the aggregated JSON files behind the website.

    python analysis/build_data.py

Reads the ICPSR file in analysis/raw/ (never published), reproduces the estimates
in Final.py, checks them against the papers' reference values, and writes only
weighted group percentages, cell counts and model coefficients to docs/data/.

Nothing is written unless every reference value is reproduced.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.optimize import minimize
from scipy.special import expit
from scipy.stats import poisson

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scf1950_parse as scf  # noqa: E402

RAW = HERE / "raw" / scf.DATA_FILENAME
OUT = HERE.parent / "docs" / "data"

MIN_CELL = 10          # rule 2: suppress groups with fewer unweighted households
BOOTSTRAP_REPS = 2000  # same as Final.py, with the same seed
Z = 1.96

# Consumer Price Index for all urban consumers, series CUUR0000SA0, annual averages (bls.gov/cpi)
CPI_1949, CPI_NOW, CPI_YEAR = 23.8, 321.943, 2025

ASSETS = {  # key: (label, column)
    "stock": ("Stock", "own_stock"),
    "war_bonds": ("War bonds", "has_war_bonds"),
    "savings": ("Savings accounts", "has_savings_account"),
    "checking": ("Checking accounts", "has_checking_account"),
    "life_insurance": ("Life insurance", "has_life_insurance"),
}

REFERENCE = {
    "education": "High school",
    "age_group": "35-44",
    "occupation_group": "Unskilled/service",
    "place_size": "Metro central city",
}
MAIN_PREDICTORS = ["log_income", "education", "age_group", "occupation_group",
                   "south", "place_size", "owns_business"]

INCOME_BANDS = {
    "Negative": "Under $2,000", "$0-999": "Under $2,000", "$1,000-1,999": "Under $2,000",
    "$2,000-2,999": "$2,000-3,999", "$3,000-3,999": "$2,000-3,999",
    "$4,000-4,999": "$4,000-7,499", "$5,000-7,499": "$4,000-7,499",
    "$7,500-9,999": "$7,500+", "$10,000+": "$7,500+",
}
BAND_ORDER = ["Under $2,000", "$2,000-3,999", "$4,000-7,499", "$7,500+"]

EDUCATION = ["None", "Grammar school", "High school", "College"]
AGES = ["18-24", "25-34", "35-44", "45-54", "55-64", "65+"]
OCCUPATIONS = ["Professional", "Manager/official", "Self-employed business", "Clerical/sales",
               "Skilled/semi-skilled", "Unskilled/service", "Farm operator", "Retired",
               "Unemployed", "Housewife/student"]
PLACES = ["Metro central city", "Metro suburb/rural", "City 50,000+", "City 2,500-50,000",
          "Town under 2,500", "Open country"]


# ---------------------------------------------------------------------------
# Estimators (same formulas as Final.py)
# ---------------------------------------------------------------------------

def weighted_estimate(data: pd.DataFrame, var: str, weight: str = "weight", keep_unclustered=False):
    """Weighted mean, cluster-robust SE, unweighted n.

    Final.py leaves out households without a recorded sample point in Figures 1 and 3,
    but keeps them in Figure 2 and the group tables (keep_unclustered=True).
    """
    s = data[[var, weight, "cluster_id"]].dropna(subset=[var, weight] if keep_unclustered else None)
    s = s[s[weight] > 0]
    n = len(s)
    if n == 0:
        return float("nan"), float("nan"), 0
    y, w = s[var].to_numpy(float), s[weight].to_numpy(float)
    mean = np.average(y, weights=w)
    sums = pd.Series(w * (y - mean)).groupby(s["cluster_id"].to_numpy()).sum()
    g = len(sums)
    # No interval when everyone (or no one) owns: the formula would give a false zero width.
    if g < 2 or mean in (0.0, 1.0):
        return mean, float("nan"), n
    var_ = g / (g - 1) * (sums ** 2).sum() / w.sum() ** 2
    return mean, math.sqrt(var_), n


def rate_record(data: pd.DataFrame, var: str, weight: str = "weight", keep_unclustered=False) -> dict:
    """Percent with a 95% CI clipped to 0-100, suppressed for small cells."""
    mean, se, n = weighted_estimate(data, var, weight, keep_unclustered)
    if n < MIN_CELL:
        return {"suppressed": True}
    rec = {"rate": r(mean * 100), "n": n}
    if not math.isnan(se):
        rec["lo"] = r(max(0.0, mean - Z * se) * 100)
        rec["hi"] = r(min(1.0, mean + Z * se) * 100)
    return rec


def make_design(data: pd.DataFrame, predictors: list[str]) -> pd.DataFrame:
    X = pd.DataFrame({"const": 1.0}, index=data.index)
    for v in predictors:
        if v in REFERENCE:
            for cat in sorted(data[v].unique()):
                if cat != REFERENCE[v]:
                    X[f"{v}: {cat}"] = (data[v] == cat).astype(float)
        else:
            X[v] = data[v].astype(float)
    return X


def weighted_logit(y, X: pd.DataFrame, w, clusters):
    """Survey-weighted logit. Returns coefficients and the cluster-robust covariance."""
    y, A, w = np.asarray(y, float), X.to_numpy(float), np.asarray(w, float)
    n, k = A.shape
    fit = sm.GLM(y, A, family=sm.families.Binomial(), freq_weights=w).fit(maxiter=200)
    if not fit.converged:
        raise SystemExit("ERROR: logit did not converge.")
    p = np.asarray(fit.fittedvalues)
    scores = pd.DataFrame(A * (w * (y - p))[:, None]).groupby(np.asarray(clusters)).sum().to_numpy()
    g = len(scores)
    bread = np.linalg.inv(A.T @ ((w * p * (1 - p))[:, None] * A))
    cov = g / (g - 1) * (n - 1) / (n - k) * bread @ (scores.T @ scores) @ bread
    return np.asarray(fit.params), cov


def delta(fn, beta, cov):
    """Estimate and numerical delta-method SE of fn(beta)."""
    grad = np.zeros(len(beta))
    for j in range(len(beta)):
        step = 1e-5 * max(1, abs(beta[j]))
        up, down = beta.copy(), beta.copy()
        up[j] += step
        down[j] -= step
        grad[j] = (fn(up) - fn(down)) / (2 * step)
    return fn(beta), math.sqrt(max(float(grad @ cov @ grad), 0))


def avg_prob(X, beta, w):
    return np.average(expit(np.asarray(X, float) @ beta), weights=w)


def marginal_effect(X: pd.DataFrame, beta, cov, w, name: str):
    """Average marginal effect: derivative for income, discrete change for dummies."""
    A, cols = X.to_numpy(float), list(X.columns)
    pos = cols.index(name)
    if name == "log_income":
        def fn(b):
            p = expit(A @ b)
            return np.average(b[pos] * p * (1 - p), weights=w)
    else:
        group = [pos]
        if ": " in name:
            stem = name.split(": ")[0] + ": "
            group = [i for i, c in enumerate(cols) if c.startswith(stem)]
        off, on = A.copy(), A.copy()
        off[:, group] = 0
        on[:, group] = 0
        on[:, pos] = 1

        def fn(b):
            return avg_prob(on, b, w) - avg_prob(off, b, w)
    return delta(fn, beta, cov)


def multinomial_logit(outcome, X: pd.DataFrame, w, clusters, n_out: int):
    """Survey-weighted multinomial logit (outcome 0 = base) with clustered covariance."""
    A, w = X.to_numpy(float), np.asarray(w, float) / np.mean(w)
    n, k = A.shape
    m = n_out - 1
    Y = np.eye(n_out)[np.asarray(outcome, int)][:, 1:]

    def probs(t):
        eta = np.column_stack([np.zeros(n), A @ t.reshape(m, k).T])
        eta -= eta.max(axis=1, keepdims=True)
        e = np.exp(eta)
        return e / e.sum(axis=1, keepdims=True)

    def objective(t):
        P = np.clip(probs(t), 1e-300, 1)
        full = np.column_stack([1 - Y.sum(axis=1), Y])
        return -(w * (full * np.log(P)).sum(axis=1)).sum()

    def gradient(t):
        return -((w[:, None] * (Y - probs(t)[:, 1:])).T @ A).ravel()

    def hessian(t):
        P = probs(t)[:, 1:]
        H = np.zeros((m * k, m * k))
        for a in range(m):
            for b in range(m):
                d = w * P[:, a] * ((a == b) - P[:, b])
                H[a*k:(a+1)*k, b*k:(b+1)*k] = A.T @ (d[:, None] * A)
        return H

    t = minimize(objective, np.zeros(m * k), jac=gradient, method="BFGS").x
    for _ in range(25):  # polish with Newton steps
        step = np.linalg.solve(hessian(t), gradient(t))
        t = t - step
        if np.abs(step).max() < 1e-10:
            break
    R = Y - probs(t)[:, 1:]
    scores = np.hstack([A * (w * R[:, j])[:, None] for j in range(m)])
    S = pd.DataFrame(scores).groupby(np.asarray(clusters)).sum().to_numpy()
    g = len(S)
    bread = np.linalg.inv(hessian(t))
    cov = g / (g - 1) * (n - 1) / (n - m * k) * bread @ (S.T @ S) @ bread
    return t.reshape(m, k), cov


def concentration(Y, income, w):
    """Concentration index of each column of Y over income ranks (ties share a rank)."""
    keep = w > 0
    Y, income, w = Y[keep], income[keep], w[keep]
    _, inv = np.unique(income, return_inverse=True)
    mass = np.bincount(inv, weights=w)
    ranks = ((np.cumsum(mass) - mass / 2) / mass.sum())[inv]
    means = np.average(Y, axis=0, weights=w)
    cov = (w[:, None] * (Y - means) * (ranks - np.average(ranks, weights=w))[:, None]).sum(0) / w.sum()
    return 2 * cov / means


# ---------------------------------------------------------------------------
# Output and checking helpers
# ---------------------------------------------------------------------------

def r(x, digits=3):
    return round(float(x), digits)


def ci(est, se, scale=100.0):
    return {"est": r(est * scale), "lo": r((est - Z * se) * scale), "hi": r((est + Z * se) * scale)}


class Checks:
    def __init__(self):
        self.failed, self.passed = [], 0

    def near(self, name, got, want, tol):
        if abs(float(got) - want) <= tol:
            self.passed += 1
        else:
            self.failed.append(f"{name}: expected {want}, got {got}")

    def finish(self):
        if self.failed:
            print("REFERENCE VALUES NOT REPRODUCED. Nothing was written.")
            for f in self.failed:
                print("  FAIL", f)
            raise SystemExit(1)
        print(f"All {self.passed} reference values reproduced.")


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

def load() -> pd.DataFrame:
    if not RAW.is_file():
        raise SystemExit(f"ERROR: {RAW} not found. Download ICPSR study 3612 "
                         "(https://doi.org/10.3886/ICPSR03612.v1) and put the data file there.")
    df, _ = scf.load_analysis(str(RAW))
    # The parser names clusters by city, which merges cities with two sample books.
    # The papers cluster on the 73 sample points: the book number's first two digits.
    book = scf.build_clean(str(RAW))["sample_book"].astype(str)
    df["cluster_id"] = book.str[:2].replace("99", np.nan)
    for col in ["education", "age_group", "occupation_group", "place_size", "income_bracket"]:
        df[col] = df[col].astype(object).where(df[col].notna())
    df["income_band"] = df["income_bracket"].map(INCOME_BANDS)
    # Negative incomes (amount unknown) rank below zero.
    negative = df["income_1949"].isna() & (df["income_nonpositive"] == 1)
    df["rank_income"] = df["income_1949"].mask(negative, -1)
    return df


# ---------------------------------------------------------------------------
# One function per section of the site
# ---------------------------------------------------------------------------

def asset_rates(df, chk):
    spec = [
        ("life_insurance", "Life insurance", "has_life_insurance", 76.99),
        ("home", "Own home", "owns_home", 50.99),
        ("savings", "Savings accounts", "has_savings_account", 42.0),
        ("checking", "Checking accounts", "has_checking_account", 41.14),
        ("war_bonds", "War bonds", "has_war_bonds", 39.17),
        ("business", "Own business", "owns_business", 9.51),
        ("stock", "Any stock", "own_stock", 9.15),
        ("public_stock", "Public stock", "own_public_stock", 6.88),
        ("private_stock", "Private stock", "own_private_stock", 2.37),
    ]
    rows = []
    for key, label, col, want in spec:
        rec = rate_record(df, col)
        flat = df.assign(one=1.0)
        unw = rate_record(flat, col, "one")
        rows.append({"key": key, "label": label, "n": rec["n"],
                     "weighted": {k: rec[k] for k in ("rate", "lo", "hi")},
                     "unweighted": {k: unw[k] for k in ("rate", "lo", "hi")}})
        chk.near(f"{label} rate", rec["rate"], want, 0.011)
        if key == "stock":
            chk.near("Stock, unweighted", unw["rate"], 12.1, 0.05)
    return {"units": len(df), "total_weight": int(df["weight"].sum()), "assets": rows}


def by_decile(df, chk):
    d = df[df["income_decile"].notna()]
    reported = d[d["income_1949"].notna()]
    # Published cut points are rounded to $50 and the extremes left open, so no
    # household's exact income can be read off the chart.
    floors = reported.groupby("income_decile")["income_1949"].min()
    cut = {i: int(round(floors[i] / 50) * 50) for i in range(2, 11)}
    deciles = []
    for i in range(1, 11):
        sub = d[d["income_decile"] == i]
        rng = (f"under ${cut[2]:,}" if i == 1 else f"${cut[10]:,} or more" if i == 10
               else f"${cut[i]:,} to ${cut[i + 1]:,}")
        deciles.append({"decile": i, "income": rng,
                        "rates": {k: rate_record(sub, col, keep_unclustered=True) for k, (_, col) in ASSETS.items()}})
    want = {"stock": [2.161, 3.771, 2.092, 4.253, 4.814, 7.714, 9.374, 13.278, 13.608, 30.304],
            "checking": [22.784, 25.868, 25.927, 33.317, 26.748, 42.529, 35.246, 55.663, 59.576, 83.538]}
    for key, values in want.items():
        for i, v in enumerate(values):
            chk.near(f"{key} rate, decile {i + 1}", deciles[i]["rates"][key]["rate"], v, 0.011)
    # Where stockholders stood in the income ranking. The tenths are nearly equal in size,
    # so the shares must agree closely with the published rates above.
    owners = d[d["own_stock"] == 1]
    top = {k: np.average(owners["income_decile"] >= k, weights=owners["weight"]) * 100 for k in (10, 9)}
    total = sum(want["stock"])
    chk.near("Stockholders in the top tenth", top[10], want["stock"][9] / total * 100, 1)
    chk.near("Stockholders in the top fifth", top[9], sum(want["stock"][8:]) / total * 100, 1)
    return {"assets": [{"key": k, "label": v[0]} for k, v in ASSETS.items()], "deciles": deciles,
            "stockholders_in_top_tenth": r(top[10]), "stockholders_in_top_fifth": r(top[9])}


def concentration_json(df, chk):
    cols = [v[1] for v in ASSETS.values()]
    s = df[["rank_income", "weight", "cluster_id"] + cols].dropna().sort_values("rank_income")
    Y, inc, w = s[cols].to_numpy(float), s["rank_income"].to_numpy(float), s["weight"].to_numpy(float)
    obs = concentration(Y, inc, w)
    _, codes = np.unique(s["cluster_id"].astype(str), return_inverse=True)
    g = codes.max() + 1
    rng = np.random.default_rng(42)
    boot = np.array([concentration(Y, inc, w * np.bincount(rng.integers(0, g, size=g), minlength=g)[codes])
                     for _ in range(BOOTSTRAP_REPS)])
    lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
    for (key, _), got, want in zip(ASSETS.items(), obs, [0.44, 0.21, 0.16, 0.23, 0.12]):
        chk.near(f"Concentration index, {key}", got, want, 0.005)
    rows = [{"key": k, "label": v[0], "index": r(obs[i], 3), "lo": r(lo[i], 3), "hi": r(hi[i], 3)}
            for i, (k, v) in enumerate(ASSETS.items())]
    return {"n": len(s), "assets": sorted(rows, key=lambda a: -a["index"])}


def explorer(df, chk):
    d = df.copy()
    d["region"] = d["south"].map({0.0: "Non-South", 1.0: "South"})
    d["farm_label"] = d["farm"].map({0.0: "Non-farm", 1.0: "Farm"})
    d["business_label"] = d["owns_business"].map({0.0: "No business", 1.0: "Owns a business"})
    d["sex_label"] = d["woman_head"].map({0.0: "Man", 1.0: "Woman"})
    groups = [
        ("education", "Education", "education", EDUCATION),
        ("age", "Age", "age_group", AGES),
        ("occupation", "Occupation", "occupation_group", OCCUPATIONS),
        ("region", "Region", "region", ["Non-South", "South"]),
        ("place", "Size of place", "place_size", PLACES),
        ("farm", "Farm or non-farm", "farm_label", ["Non-farm", "Farm"]),
        ("business", "Business ownership", "business_label", ["No business", "Owns a business"]),
        ("sex", "Sex", "sex_label", ["Man", "Woman"]),
    ]
    bands = ["All incomes"] + BAND_ORDER
    subsets = {b: d if b == "All incomes" else d[d["income_band"] == b] for b in bands}
    out = []
    for key, label, col, cats in groups:
        cells = {b: [{"category": c, **rate_record(s[s[col] == c], "own_stock", keep_unclustered=True)} for c in cats]
                 for b, s in subsets.items()}
        out.append({"key": key, "label": label, "cells": cells})
    edu = {c["category"]: c["rate"] for c in out[0]["cells"]["All incomes"]}
    for cat, want in zip(EDUCATION, [2.1, 6.0, 8.5, 19.7]):
        chk.near(f"Stock ownership, {cat}", edu[cat], want, 0.06)
    reg = {c["category"]: c["rate"] for c in out[3]["cells"]["All incomes"]}
    chk.near("Stock ownership, South", reg["South"], 5.0, 0.06)
    chk.near("Stock ownership, non-South", reg["Non-South"], 10.6, 0.06)
    overall = {b: rate_record(s, "own_stock", keep_unclustered=True) for b, s in subsets.items()}
    return {"min_cell": MIN_CELL, "bands": bands, "overall": overall, "groups": out}


def edu_by_income(df, chk):
    d = df.assign(edu3=df["education"].replace({"None": "Below high school",
                                                "Grammar school": "Below high school"}))
    cats = ["Below high school", "High school", "College"]
    bands = [{"band": b, "cells": [{"education": e, **rate_record(
        d[(d["income_band"] == b) & (d["edu3"] == e)], "own_stock")} for e in cats]}
        for b in BAND_ORDER]
    for b, want in zip(bands, [(3.234, 8.661), (5.943, 12.270), (13.041, 18.793), (37.939, 51.381)]):
        chk.near(f"High school, {b['band']}", b["cells"][1]["rate"], want[0], 0.011)
        chk.near(f"College, {b['band']}", b["cells"][2]["rate"], want[1], 0.011)
    for b in bands:  # how many times likelier college households were than high-school ones
        b["college_ratio"] = r(b["cells"][2]["rate"] / b["cells"][1]["rate"])
    return {"bands": bands}


def college_business(df):
    cells = [{"college": bool(c), "business": bool(b),
              **rate_record(df[(df["college"] == c) & (df["owns_business"] == b)], "own_stock")}
             for c in (0, 1) for b in (0, 1)]
    return {"cells": cells}


def asset_college_effects(df, chk):
    """College effect on each asset, adjusting for income (Final.py analysis 10).

    The stacked model is fully interacted by asset, so each asset's coefficients equal
    those of its own logit. Only the small-sample factor uses the stacked sample size.
    """
    cols = [v[1] for v in ASSETS.values()]
    s = df[["education", "log_income", "weight", "cluster_id"] + cols].dropna()
    w = s["weight"].to_numpy(float)
    X = pd.DataFrame({"const": 1.0, "college": (s["education"] == "College").astype(float),
                      "income": s["log_income"] - np.average(s["log_income"], weights=w)}, index=s.index)
    n, N, k = len(s), len(s) * len(ASSETS), 3 * len(ASSETS)
    rescale = ((N - 1) / (N - k)) / ((n - 1) / (n - 3))
    rows = []
    for key, (label, col) in ASSETS.items():
        beta, cov = weighted_logit(s[col], X, w, s["cluster_id"])
        est, se = marginal_effect(X, beta, cov * rescale, w, "college")
        rows.append({"key": key, "label": label, **ci(est, se)})
    for row, want in zip(rows, [6.186, 13.060, 11.455, 29.040, 0.472]):
        chk.near(f"College effect, {row['key']}", row["est"], want, 0.011)
    return {"n": n, "effects": sorted(rows, key=lambda a: -a["est"])}


def stock_type_model(df, chk):
    """Public vs. private stock: multinomial logit (Final.py analysis 9)."""
    s = df[["stock_type_code", "log_income", "education", "owns_business", "weight", "cluster_id"]].dropna().copy()
    X = pd.DataFrame({
        "const": 1.0, "log_income": s["log_income"].astype(float),
        "below_hs": s["education"].isin(["None", "Grammar school"]).astype(float),
        "college": (s["education"] == "College").astype(float),
        "business": s["owns_business"].astype(float)}, index=s.index)
    beta, cov = multinomial_logit(s["stock_type_code"], X, s["weight"], s["cluster_id"], 4)
    se = np.sqrt(np.diag(cov)).reshape(beta.shape)
    rows = []
    for j, kind in enumerate(["public", "private"]):
        for name in ("college", "business"):
            i = list(X.columns).index(name)
            b, s_ = beta[j, i], se[j, i]
            rows.append({"stock": kind, "predictor": name, "ratio": r(math.exp(b)),
                         "lo": r(math.exp(b - Z * s_)), "hi": r(math.exp(b + Z * s_))})
    for row, want in zip(rows, [2.4204, 0.9520, 1.0341, 2.9154]):
        chk.near(f"Relative risk, {row['predictor']} on {row['stock']}", row["ratio"], want, 0.011)
    return {"n": len(s), "effects": rows}


def main_model(df, chk):
    s = df[["own_stock", "weight", "cluster_id"] + MAIN_PREDICTORS].dropna()
    s = s[s["weight"] > 0]
    X, w = make_design(s, MAIN_PREDICTORS), s["weight"].to_numpy(float)
    beta, cov = weighted_logit(s["own_stock"], X, w, s["cluster_id"])
    coef = dict(zip(X.columns, beta))
    chk.near("Main-model sample", len(s), 3446, 0)
    chk.near("Sampling clusters", s["cluster_id"].nunique(), 73, 0)
    chk.near("Coefficient, log income", coef["log_income"], 1.0467, 5e-5)
    chk.near("Coefficient, college", coef["education: College"], 0.6564, 5e-5)
    chk.near("Coefficient, South", coef["south"], -0.6211, 5e-5)

    # Table 1 and every other predictor
    effects = []
    for name in X.columns[1:]:
        est, se = marginal_effect(X, beta, cov, w, name)
        var, _, cat = name.partition(": ")
        effects.append({"variable": var, "category": cat or None, **ci(est, se)})
    by = {(e["variable"], e["category"]): e for e in effects}
    chk.near("AME, college", by["education", "College"]["est"], 6.1, 0.05)
    A = X.to_numpy(float)
    up = A.copy()
    up[:, 1] += math.log(2)
    est, se = delta(lambda b: avg_prob(up, b, w) - avg_prob(A, b, w), beta, cov)
    chk.near("Doubling income", est * 100, 6.3, 0.05)
    ame = {"n": len(s), "clusters": int(s["cluster_id"].nunique()), "reference": REFERENCE,
           "college_odds_ratio": r(math.exp(coef["education: College"])),
           "doubling_income": ci(est, se), "effects": effects}

    terms = {v: {REFERENCE[v]: 0.0, **{c.split(": ")[1]: round(float(b), 8)
                                       for c, b in coef.items() if c.startswith(v + ": ")}}
             for v in REFERENCE}
    order = {"education": EDUCATION, "age_group": AGES, "occupation_group": OCCUPATIONS, "place_size": PLACES}
    model = {"intercept": round(float(coef["const"]), 8), "log_income": round(float(coef["log_income"]), 8),
             "south": round(float(coef["south"]), 8), "owns_business": round(float(coef["owns_business"]), 8),
             "categories": {v: {c: terms[v][c] for c in order[v]} for v in order},
             "reference": REFERENCE, "n": len(s),
             # Covariance of the coefficients (lower triangle), for the calculator's 95% range
             "terms": list(X.columns),
             "covariance": [[float(f"{cov[i, j]:.6g}") for j in range(i + 1)] for i in range(len(X.columns))]}

    # Predictions for made-up profiles, computed from the design matrix columns rather
    # than from the JSON, so the JavaScript test is an independent check.
    def predict(p):
        x = pd.Series(0.0, index=X.columns)
        x["const"], x["log_income"] = 1.0, math.log(p["income"])
        x["south"], x["owns_business"] = float(p["south"]), float(p["owns_business"])
        for v in REFERENCE:
            if p[v] != REFERENCE[v]:
                x[f"{v}: {p[v]}"] = 1.0
        v = x.to_numpy()
        z, se = v @ beta, math.sqrt(v @ cov @ v)
        return [round(float(expit(k)), 8) for k in (z, z - Z * se, z + Z * se)]

    med = s["log_income"].to_numpy()
    order_ = np.argsort(med)
    cw = np.cumsum(w[order_]) / w.sum()
    median_income = round(math.exp(med[order_][np.searchsorted(cw, 0.5)]) / 100) * 100
    profiles = [
        ("median-income household", dict(income=median_income, education="High school", age_group="35-44",
            occupation_group="Skilled/semi-skilled", south=0, place_size="City 2,500-50,000", owns_business=0)),
        ("college-educated manager", dict(income=6000, education="College", age_group="45-54",
            occupation_group="Manager/official", south=0, place_size="Metro central city", owns_business=0)),
        ("young Southern laborer", dict(income=1200, education="Grammar school", age_group="18-24",
            occupation_group="Unskilled/service", south=1, place_size="Open country", owns_business=0)),
        ("older business owner", dict(income=12000, education="High school", age_group="65+",
            occupation_group="Self-employed business", south=1, place_size="Town under 2,500", owns_business=1)),
    ]
    checks = [{"name": n, "inputs": p, **dict(zip(("probability", "lo", "hi"), predict(p)))} for n, p in profiles]
    # Calibration: over the whole sample the average prediction must equal the observed rate.
    # (A household with median income sits well below that average, because stock
    # ownership was concentrated among high incomes.)
    chk.near("Average prediction equals observed rate", avg_prob(X, beta, w),
             np.average(s["own_stock"], weights=w), 1e-8)
    chk.near("AME, 65 or older", by["age_group", "65+"]["est"], 13.15, 0.01)
    today = CPI_NOW / CPI_1949
    dollars = {"median_income": median_income, "median_income_today": int(round(median_income * today / 1000) * 1000),
               "multiplier": r(today), "year": CPI_YEAR, "source": "BLS CPI-U"}
    return ame, model, checks, dollars


def race_counterfactual(df, chk):
    d = df[["race", "own_stock", "weight", "cluster_id"] + MAIN_PREDICTORS]
    black_all = d[(d["race"] == "Negro") & d["own_stock"].notna()]
    d = d.dropna()
    white, black = d[d["race"] == "White"], d[d["race"] == "Negro"]
    Xw = make_design(white, MAIN_PREDICTORS)
    beta, cov = weighted_logit(white["own_stock"], Xw, white["weight"], white["cluster_id"])
    Xb = make_design(black, MAIN_PREDICTORS).reindex(columns=Xw.columns, fill_value=0.0).to_numpy(float)
    p = expit(Xb @ beta)
    grad = Xb.T @ (p * (1 - p))
    se, expected, observed = math.sqrt(grad @ cov @ grad), p.sum(), int(black["own_stock"].sum())
    pval = poisson.cdf(observed, expected)
    chk.near("Black households, all", len(black_all), 185, 0)
    chk.near("Black households, model", len(black), 182, 0)
    chk.near("Observed Black stockholders", observed, 0, 0)
    chk.near("Expected Black stockholders", expected, 5.71, 0.005)
    chk.near("Poisson p", pval, 0.003, 0.0005)
    white_rate = rate_record(df[df["race"] == "White"], "own_stock")
    chk.near("Stock ownership, white households", white_rate["rate"], 9.8954, 0.001)
    return {"households": len(black_all), "owners": int(black_all["own_stock"].sum()),
            "model_households": len(black), "observed": observed, "white_households": len(white), "white": white_rate,
            "expected": r(expected), "lo": r(expected - Z * se), "hi": r(expected + Z * se),
            "poisson_p": r(pval, 4)}


def region(df, chk):
    s = df[["own_stock", "liquid_assets", "weight", "cluster_id"] + MAIN_PREDICTORS].dropna().copy()
    s["log_liquid_assets"] = np.log1p(s["liquid_assets"])
    w = s["weight"].to_numpy(float)
    models = []
    for key, label, preds, want in [
        ("without", "Without liquid assets", MAIN_PREDICTORS, -3.9),
        ("with", "With liquid assets", MAIN_PREDICTORS + ["log_liquid_assets"], -3.3)]:
        X = make_design(s, preds)
        beta, cov = weighted_logit(s["own_stock"], X, w, s["cluster_id"])
        est, se = marginal_effect(X, beta, cov, w, "south")
        chk.near(f"South effect, {label}", est * 100, want, 0.05)
        rates = {name: ci(*delta(lambda b, M=X.assign(south=v): avg_prob(M, b, w), beta, cov))
                 for name, v in (("non_south", 0.0), ("south", 1.0))}
        models.append({"key": key, "label": label, "effect": ci(est, se), **rates})
    no_savings = {name: r(np.average(g["liquid_assets"] == 0, weights=g["weight"]) * 100)
                  for name, g in (("non_south", s[s["south"] == 0]), ("south", s[s["south"] == 1]))}
    return {"n": len(s), "models": models, "no_liquid_assets": no_savings}


def war_bonds(df, chk):
    """Final.py analysis 11: stock ownership with and without war bonds."""
    s = df[["own_stock", "has_war_bonds", "weight", "cluster_id"] + MAIN_PREDICTORS].dropna()
    X, w = make_design(s, ["has_war_bonds"] + MAIN_PREDICTORS), s["weight"].to_numpy(float)
    beta, cov = weighted_logit(s["own_stock"], X, w, s["cluster_id"])
    chk.near("War bond sample", len(s), 3445, 0)
    out = {"n": len(s)}
    for key, v, raw, adjusted in (("with", 1.0, 16.951, 12.0061), ("without", 0.0, 4.176, 5.9718)):
        rate = rate_record(s[s["has_war_bonds"] == v], "own_stock")
        adj = ci(*delta(lambda b, M=X.assign(has_war_bonds=v): avg_prob(M, b, w), beta, cov))
        chk.near(f"Stock ownership {key} war bonds", rate["rate"], raw, 0.001)
        chk.near(f"Stock ownership {key} war bonds, adjusted", adj["est"], adjusted, 0.001)
        out[key] = {"raw": {"est": rate["rate"], "lo": rate["lo"], "hi": rate["hi"], "n": rate["n"]}, "adjusted": adj}
    return out


CARDS = {
    "1": "Personal data", "2": "Attitudes and expectations", "3": "Housing",
    "4": "House purchase plans, other real estate", "5": "Income", "6": "Cars and durable goods",
    "7": "Saving in 1949", "8": "Liquid assets: bonds and bank accounts",
    "9": "Other debts and assets, including stock", "Y": "Family totals",
    "Z": "Family debts and filters",
}
PLAIN = {
    "sample_book": "Sample book number: which of the 73 sample points",
    "sampling_ratio": "How heavily this dwelling was sampled",
    "place_code": "Size of place, and South or not",
    "race": "Race of head, as coded by the interviewer",
    "housing_tenure": "Owns home or pays rent",
    "monthly_rent": "Monthly rent, in dollars",
    "house_value": "Owner's estimate of house value, in hundreds of dollars",
    "housing_filter": "Is the housing information usable?",
    "saving_sign": "Saved or overspent in 1949?",
    "securities_net_amount": "Net purchase or sale of securities, in hundreds of dollars",
    "total_debt": "Total debt, in hundreds of dollars",
    "liquid_assets_class": "Total liquid assets, by class",
    "family_liquid_assets": "Family liquid assets, in tens of dollars",
    "family_filter": "Is the family information usable?",
    "war_bonds": "U.S. savings bonds held (Series A-F), in dollars",
    "savings_accounts": "Money in savings accounts, in dollars",
    "income_1949": "Total money income in 1949, in dollars",
    "liquid_assets": "Total liquid assets, in dollars",
}


def card_layout():
    """Column positions and code meanings from the codebook. Contains no responses."""
    fixed = [(1, 2, "Study number (59)"), (3, 3, "Card number within the household"),
             (4, 7, "Interview number")]
    cards = []
    for card, title in CARDS.items():
        fields = [{"start": a, "end": b, "label": t} for a, b, t in fixed]
        for name, s in scf.VARIABLES.items():
            if s["card"] != card:
                continue
            f = {"start": s["start"], "end": s["end"], "label": PLAIN.get(name, s["desc"])}
            if card in "19" and s["kind"] == "cat" and name != "occupation_head":
                f["codes"] = {k: ("Black" if v == "Negro" else v) for k, v in s["labels"].items() if isinstance(v, str)}
            fields.append(f)
        fields.append({"start": 79, "end": 80, "label": "Survey weight"})
        cards.append({"card": card, "title": title, "fields": sorted(fields, key=lambda f: f["start"])})
    return {"cards": cards}


def main():
    df = load()
    chk = Checks()
    chk.near("Spending units", len(df), 3512, 0)
    chk.near("Total weight", df["weight"].sum(), 100021, 0)
    ame, model, model_checks, dollars = main_model(df, chk)
    files = {
        "asset_rates": asset_rates(df, chk),
        "by_income_decile": by_decile(df, chk),
        "concentration": concentration_json(df, chk),
        "explorer": explorer(df, chk),
        "edu_by_income": edu_by_income(df, chk),
        "ame": ame,
        "asset_college_effects": asset_college_effects(df, chk),
        "stock_type_model": stock_type_model(df, chk),
        "college_business": college_business(df),
        "model_coefficients": model,
        "model_checks": model_checks,
        "dollars": dollars,
        "race_counterfactual": race_counterfactual(df, chk),
        "region": region(df, chk),
        "war_bonds": war_bonds(df, chk),
        "card_layout": card_layout(),
    }
    chk.finish()
    OUT.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        path = OUT / f"{name}.json"
        path.write_text(json.dumps(content, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n")
        print(f"  {path.relative_to(HERE.parent)}  {path.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
