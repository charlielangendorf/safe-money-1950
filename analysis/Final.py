# -*- coding: utf-8 -*-
"""
Created on Sat Dec  5 16:09:22 2026

@author: dltha
"""


# ============================================================
# 1950 SURVEY OF CONSUMER FINANCES
# PART 1: DATA CLEANING AND VALIDATION
# ============================================================

import json
import sys
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

# ============================================================
# RECORD ALL CONSOLE OUTPUT
# ============================================================

output_path = (
    Path.home()
    / "Downloads"
    / "1950_SCF_Analysis_Results.txt"
)

class ConsoleRecorder:

    def __init__(self, console, file):
        self.console = console
        self.file = file

    def write(self, message):
        self.console.write(message)
        self.file.write(message)
        self.file.flush()

    def flush(self):
        self.console.flush()
        self.file.flush()

original_stdout = sys.stdout

results_file = open(
    output_path,
    "w",
    encoding="utf-8"
)

sys.stdout = ConsoleRecorder(
    original_stdout,
    results_file
)

print("=" * 100)
print("1950 SURVEY OF CONSUMER FINANCES")
print("COMPLETE STATISTICAL ANALYSIS")
print("=" * 100)


# %% 1. IMPORT AND READ ORIGINAL DATA

folder = Path(__file__).resolve().parent
downloads = Path.home() / "Downloads"

files = list(
    downloads.rglob("*03612*Data*card_image*.txt")
)

if not files:
    raise FileNotFoundError(
        "Data file not found in Downloads."
    )

if len(files) > 1:
    print("Multiple matching files found:")
    for file in files:
        print(file)
    raise ValueError(
        "Please select the correct data file."
    )

path = files[0]

print("Data file found:", path)

lines = path.read_text(
    encoding="latin-1"
).splitlines()

order = list("123456789YZ")

assert len(lines) == 38632

assert all(
    len(s) == 80 and s[:2] == "59"
    for s in lines
)

records = []

for i in range(0, len(lines), 11):

    block = lines[i:i+11]

    assert [s[2] for s in block] == order
    assert len({s[3:7] for s in block}) == 1

    records.append({
        "id": block[0][3:7],
        **dict(zip(order, block))
    })

cards = pd.DataFrame(records).set_index("id")

assert cards.index.is_unique
assert len(cards) == 3512

print("Original data successfully imported.")
print("Number of punchcards:", len(lines))
print("Number of spending units:", len(cards))


def field(card, start, end=None):

    return (
        cards[card]
        .str.slice(start-1, end or start)
        .str.replace("-", "X", regex=False)
        .str.replace("&", "Y", regex=False)
    )


# %% 2. CREATE CLEAN DATAFRAME AND SURVEY WEIGHTS

df = pd.DataFrame(index=cards.index)

for name, card in [
    ("weight", "1"),
    ("weight_housing", "3"),
    ("weight_family", "Y")
]:

    df[name] = pd.to_numeric(
        field(card, 79, 80)
    )

assert df["weight"].sum() == 100021


def category(name, card, start, end, labels):

    code = field(card, start, end)

    df[name + "_code"] = code
    df[name] = code.map(labels)


def indicator(code, yes, no):

    return code.map({
        **{k: 1.0 for k in yes},
        **{k: 0.0 for k in no}
    })


# %% 3. CLEAN DEMOGRAPHIC VARIABLES

# Age of spending-unit head
# Card 1, column 31

category("age_group", "1", 31, 31, {
    "1": "18-24",
    "2": "25-34",
    "3": "35-44",
    "4": "45-54",
    "5": "55-64",
    "6": "65+"
})

# Education of spending-unit head
# Card 1, column 32

category("education", "1", 32, 32, {
    "0": "None",
    "1": "Grammar school",
    "2": "High school",
    "3": "College"
})

# Race
# Card 1, column 36

category("race", "1", 36, 36, {
    "1": "White",
    "2": "Black",
    "3": "Other"
})

# Sex of spending-unit head
# Card 1, column 34

category("sex_head", "1", 34, 34, {
    "1": "Man",
    "2": "Woman"
})

# Income brackets
# Card 5, column 63

category("income_bracket", "5", 63, 63, {
    "9": "Negative",
    "1": "0-999",
    "2": "1,000-1,999",
    "3": "2,000-2,999",
    "4": "3,000-3,999",
    "5": "4,000-4,999",
    "6": "5,000-7,499",
    "7": "7,500-9,999",
    "8": "10,000+"
})


# %% 4. CLEAN OCCUPATIONAL CLASSIFICATIONS

# Card 1, columns 38-39

occ = field("1", 38, 39)

df["occupation_code"] = occ

occupation_groups = {

    "Professional": [
        "11"
    ],

    "Manager/official": [
        "22"
    ],

    "Self-employed business": [
        "21", "24", "2X"
    ],

    "Clerical/sales": [
        "31", "32"
    ],

    "Skilled/semi-skilled": [
        "41", "42", "4X"
    ],

    "Unskilled/service": [
        "51", "52", "53", "54", "5X", "61"
    ],

    "Farm operator": [
        "23", "88"
    ],

    "Retired": [
        "81", "98", "99"
    ],

    "Unemployed": [
        "71", "72", "73", "74",
        "75", "76", "78", "7X"
    ],

    "Housewife/student": [
        "00", "01", "YY", "Y8"
    ]
}

occupation_lookup = {
    code: group
    for group, codes in occupation_groups.items()
    for code in codes
}

df["occupation_group"] = occ.map(
    occupation_lookup
)


# %% 5. CLEAN GEOGRAPHIC VARIABLES

# Sample point identifier
# Card 1, columns 9-10

df["cluster_id"] = field(
    "1", 9, 10
).replace("99", np.nan)

# Size of place
# Card 1, column 14

place = field("1", 14)

df["place_size"] = place.map({
    "1": "Metro central city",
    "2": "Metro suburb/rural",
    "3": "Metro suburb/rural",
    "4": "City 50,000+",
    "5": "City 2,500-50,000",
    "6": "City 2,500-50,000",
    "7": "Town under 2,500",
    "8": "Town under 2,500",
    "9": "Open country",
    "0": "Open country"
})

# Identify Southern sample points

south_points = """
01 19 21 27 28 30 31 32 37 39
41 43 44 46 48 49 51 52 58 59
60 63 67
""".split()

# South = 1
# Non-South = 0

df["south"] = place.map({
    "5": 1,
    "7": 1,
    "9": 1,
    "6": 0,
    "8": 0,
    "0": 0
})

# For metropolitan areas, use sample-point location

m = (
    place.isin(list("1234"))
    & df["cluster_id"].notna()
)

df.loc[m, "south"] = (
    df.loc[m, "cluster_id"]
    .isin(south_points)
    .astype(int)
)

# Additional demographic indicators

df["farm"] = indicator(
    field("1", 13), "78", "126"
)

df["owns_business"] = indicator(
    field("1", 42), "1", "35"
)

df["college"] = indicator(
    field("1", 32), "3", "012"
)

df["race_black"] = indicator(
    field("1", 36), "2", "1"
)

df["woman_head"] = indicator(
    field("1", 34), "2", "1"
)


# %% 6. CLEAN MONETARY VARIABLES

# Convert numeric codes into dollar amounts.
# Special nonnumeric codes become missing values.
# Preserve original codes.

def money(name, card, start, end, scale=1):

    code = field(card, start, end)

    df[name + "_code"] = code

    df[name] = pd.to_numeric(
        code.where(code.str.fullmatch(r"\d+")),
        errors="coerce"
    ) * scale

    return code


# Total annual income in 1949
# Card 5, columns 23-27

income = money(
    "income_1949", "5", 23, 27
)

# Original survey income imputation indicator

df["income_imputed"] = indicator(
    field("5", 22), "1", "5"
)

# Identify zero and negative income observations

df["income_nonpositive"] = (
    (df["income_1949"] <= 0)
    | (income == "0000Y")
).astype(float).where(
    df["income_1949"].notna()
    | (income == "0000Y")
)

# Log income
# Minimum income for logarithmic transformation = $100

df["log_income"] = np.log(
    df["income_1949"]
    .mask(income == "0000Y", 100)
    .clip(lower=100)
)


# %% 7. CLEAN LIQUID ASSETS

# Extract monetary holdings from Card 8

asset_fields = [
    ("war_bonds", 10, 14),
    ("savings_account", 28, 32),
    ("checking_account", 36, 40),
    ("liquid_assets", 45, 49)
]

for name, start, end in asset_fields:

    code = money(
        name + "_dollars",
        "8",
        start,
        end
    )

    # Positive amount = ownership
    # Zero amount = nonownership
    # Unknown ownership = NaN

    df["has_" + name] = (
        df[name + "_dollars"] > 0
    ).astype(float).where(
        df[name + "_dollars"].notna()
    )

    # Known ownership but unknown or top-coded amount

    df.loc[
        code.isin(["X0000", "Y0000"]),
        "has_" + name
    ] = 1.0


# Correct documented monetary overflow values
# Codebook pages 191-192

# They describe single households, so they stay in the gitignored raw/ folder.

overflow_values = json.loads(
    (folder / "raw" / "overflow_values.json").read_text()
)["liquid_assets"]

for ident, value in overflow_values.items():

    df.loc[
        ident, "liquid_assets_dollars"
    ] = value

    df.loc[
        ident, "has_liquid_assets"
    ] = 1.0


# Total liquid assets

df["liquid_assets"] = (
    df["liquid_assets_dollars"]
)

# Log-transformed liquid assets

df["log_liquid_assets"] = np.log1p(
    df["liquid_assets"]
)

# Original survey liquid-asset imputation indicator

df["liquid_imputed"] = indicator(
    field("8", 44), "1", "5"
)


# %% 8. CLEAN STOCK OWNERSHIP VARIABLES

# Card 9, column 40

category("stock_type", "9", 40, 40, {
    "0": "None",
    "1": "Public only",
    "2": "Private only",
    "3": "Both",
    "4": "Unknown type",
    "X": "Unknown type"
})

stock = field("9", 40)

# Owns any stock

df["own_stock"] = indicator(
    stock, "1234X", "0"
)

# Owns publicly traded stock

df["own_public_stock"] = indicator(
    stock, "13", "02"
)

# Owns privately held stock

df["own_private_stock"] = indicator(
    stock, "23", "01"
)

# Stock value brackets
# Card 9, column 41

category("stock_value_bracket", "9", 41, 41, {
    "1": "Under 500",
    "2": "500-999",
    "3": "1,000-4,999",
    "4": "5,000-24,999",
    "5": "25,000-99,999",
    "6": "100,000+"
})

# Estimate stock values using bracket midpoints.
# $150,000 is an assumption for the open-ended bracket.

stock_midpoints = {
    "1": 250,
    "2": 750,
    "3": 3000,
    "4": 15000,
    "5": 62500,
    "6": 150000
}

df["public_stock_value_mid"] = (
    field("9", 41).map(stock_midpoints)
)

# Non-owners of public stock receive zero

df.loc[
    df["own_public_stock"] == 0,
    "public_stock_value_mid"
] = 0

# Unknown public stock ownership remains missing

df.loc[
    df["own_public_stock"].isna(),
    "public_stock_value_mid"
] = np.nan


# %% 9. CLEAN LIFE INSURANCE AND HOME OWNERSHIP

# Life insurance
# Card 9, column 62

df["has_life_insurance"] = indicator(
    field("9", 62),
    "12345689X",
    "0"
)

# Homeownership
# Card 3, column 8
# Only include valid housing observations

df["owns_home"] = indicator(
    field("3", 8),
    "157",
    "23469"
).where(
    field("3", 78).isin(["1", "2"])
)


# %% 10. CREATE FINANCIAL PORTFOLIO VARIABLES

# Approximate financial assets:
# liquid assets plus estimated public stock value

df["financial_assets_approx"] = (
    df["liquid_assets"]
    + df["public_stock_value_mid"]
)

# Approximate share invested in public stock

df["stock_share_financial"] = (
    df["public_stock_value_mid"]
    / df["financial_assets_approx"]
).where(
    df["financial_assets_approx"] > 0
)


# %% 11. CLEAN SECURITIES TRADING VARIABLES

# Card 9, column 42

trade = field("9", 42)

# Bought or sold securities during 1949

df["traded_securities_1949"] = indicator(
    trade, "123456", "0"
)

# Bought securities during 1949

df["bought_securities_1949"] = indicator(
    trade, "13456", "20"
)

# Sold securities during 1949

df["sold_securities_1949"] = indicator(
    trade, "23456", "10"
)


# %% 12. CREATE ORDERED NUMERICAL SCORES

ordered_variables = [
    ("education", "0123"),
    ("age_group", "123456"),
    ("income_bracket", "912345678"),
    ("stock_value_bracket", "123456")
]

for name, codes in ordered_variables:

    df[name + "_score"] = (
        df[name + "_code"].map({
            code: i + 1
            for i, code in enumerate(codes)
        })
    )


# %% 13. CREATE WEIGHTED INCOME PERCENTILES AND DECILES

# Negative income observations ranked below zero income.
# Exact negative income amounts are unknown.

rank_income = df["income_1949"].mask(
    income == "0000Y", -1
)

# Combine weights for observations with equal income

weights = (
    df.loc[rank_income.notna()]
    .groupby(rank_income)["weight"]
    .sum()
    .sort_index()
)

# Weighted percentile using midpoint rule

percentile = (
    (weights.cumsum() - weights / 2)
    / weights.sum()
    * 100
)

df["income_percentile"] = rank_income.map(
    percentile
)

# Divide observations into ten income groups

df["income_decile"] = (
    df["income_percentile"] // 10 + 1
).clip(upper=10)


# %% 14. IDENTIFY VALID REGRESSION SAMPLES

main_variables = [
    "own_stock",
    "log_income",
    "education",
    "age_group",
    "occupation_group",
    "south",
    "place_size",
    "owns_business"
]

# Observations with complete information

df["in_main_sample"] = (
    df[main_variables].notna().all(axis=1)
)

# White spending units in main sample

df["in_white_main_sample"] = (
    df["in_main_sample"]
    & df["race_black"].eq(0)
)

# Black spending units in main sample

df["in_black_main_sample"] = (
    df["in_main_sample"]
    & df["race_black"].eq(1)
)


# %% 15. CREATE LONG-FORMAT ASSET DATASET

# One observation per spending unit per asset type

assets = {
    "stock": "own_stock",
    "war_bonds": "has_war_bonds",
    "savings_account": "has_savings_account",
    "checking_account": "has_checking_account",
    "life_insurance": "has_life_insurance"
}

keep = [
    "weight",
    "cluster_id",
    "income_1949",
    "education",
    "age_group",
    "occupation_group",
    "race"
]

parts = []

for name, col in assets.items():

    temp = df[keep].copy()

    temp["asset"] = name
    temp["holds"] = df[col]

    parts.append(temp.reset_index())

long = pd.concat(
    parts,
    ignore_index=True
)

assert len(long) == 17560


# %% 16. PRESERVE ORIGINAL PUNCHCARD DATA

# Preserve original symbols and values

raw_wide = pd.DataFrame({
    f"c{card}_{col:02d}": cards[card].str[col-1]
    for card in order
    for col in range(8, 81)
})


# %% 17. VALIDATE CLEANED DATA

print("\n" + "=" * 60)
print("DATA CLEANING VALIDATION")
print("=" * 60)

print("\nTotal spending units:", len(df))

print(
    "Total survey weight:",
    df["weight"].sum()
)

print(
    "Number of variables:",
    len(df.columns)
)

print(
    "Main regression sample:",
    df["in_main_sample"].sum()
)

print(
    "White regression sample:",
    df["in_white_main_sample"].sum()
)

print(
    "Black regression sample:",
    df["in_black_main_sample"].sum()
)

print(
    "Long-format observations:",
    len(long)
)


# Check weighted asset ownership rates

print("\nWEIGHTED ASSET OWNERSHIP")
print("-" * 60)

for name, col in assets.items():

    valid = df[col].notna()

    rate = np.average(
        df.loc[valid, col],
        weights=df.loc[valid, "weight"]
    ) * 100

    print(
        f"{name:25s}",
        f"{rate:6.2f}%",
        "Missing:", (~valid).sum()
    )


# Check missing values

print("\nMISSING VALUES")
print("-" * 60)

missing = df.isna().sum()

print(missing[missing > 0])


# Display first five observations

print("\nFIRST FIVE OBSERVATIONS")
print("-" * 60)

print(df.head())

print("\nData cleaning completed successfully.")


# ============================================================
# END OF PART 1
# ============================================================
# ============================================================
# PART 2: DESCRIPTIVE STATISTICS AND BIVARIATE ANALYSIS
# ANALYSES 1-5
# ============================================================

from math import erfc, sqrt
import statsmodels.api as sm
from scipy.stats import chi2, norm
import warnings


# %% ANALYSIS 1A: WEIGHTED ASSET OWNERSHIP RATES

asset_variables = {
    "Any stock": "own_stock",
    "Public stock": "own_public_stock",
    "Private stock": "own_private_stock",
    "War bonds": "has_war_bonds",
    "Savings accounts": "has_savings_account",
    "Checking accounts": "has_checking_account",
    "Life insurance": "has_life_insurance",
    "Homeownership": "owns_home",
    "Business ownership": "owns_business"
}


# Weighted mean and cluster-robust standard error

def weighted_estimate(data, variable):

    sample = data[
        [variable, "weight", "cluster_id"]
    ].dropna().copy()

    sample = sample[sample["weight"] > 0]

    y = sample[variable].to_numpy(dtype=float)
    w = sample["weight"].to_numpy(dtype=float)

    mean = np.average(y, weights=w)

    sample["weighted_residual"] = w * (y - mean)

    cluster_scores = sample.groupby(
        "cluster_id"
    )["weighted_residual"].sum()

    G = len(cluster_scores)

    if G < 2:
        raise ValueError(
            "At least two clusters are required."
        )

    variance = (
        G / (G - 1)
        * np.sum(cluster_scores ** 2)
        / np.sum(w) ** 2
    )

    se = np.sqrt(variance)

    return mean, se, len(sample), G


# Calculate weighted ownership rates

ownership_results = []

for asset, variable in asset_variables.items():

    rate, se, n, clusters = weighted_estimate(
        df, variable
    )

    lower = max(0, rate - 1.96 * se)
    upper = min(1, rate + 1.96 * se)

    ownership_results.append({
        "Asset": asset,
        "Observations": n,
        "Clusters": clusters,
        "Ownership (%)": rate * 100,
        "Standard Error": se * 100,
        "95% CI Lower": lower * 100,
        "95% CI Upper": upper * 100
    })

ownership_table = pd.DataFrame(
    ownership_results
)

print("\n" + "=" * 90)
print("WEIGHTED FINANCIAL ASSET OWNERSHIP, 1950")
print("=" * 90)

print(
    ownership_table.round(3).to_string(index=False)
)


# %% ANALYSIS 1C: WEIGHTED PAIRED HYPOTHESIS TESTS

safe_assets = {
    "War bonds": "has_war_bonds",
    "Savings accounts": "has_savings_account",
    "Checking accounts": "has_checking_account",
    "Life insurance": "has_life_insurance"
}


# Holm correction for multiple hypothesis tests

def holm_adjust(p_values):

    p_values = np.asarray(
        p_values, dtype=float
    )

    m = len(p_values)

    order = np.argsort(p_values)

    sorted_p = p_values[order]

    adjusted = np.maximum.accumulate(
        (m - np.arange(m)) * sorted_p
    )

    result = np.empty(m)

    result[order] = np.minimum(
        adjusted, 1
    )

    return result


paired_results = []

for asset, variable in safe_assets.items():

    # Use observations with valid responses for both assets

    sample = df[
        [
            "own_stock",
            variable,
            "weight",
            "cluster_id"
        ]
    ].dropna().copy()

    sample = sample[sample["weight"] > 0]

    sample["difference"] = (
        sample["own_stock"] - sample[variable]
    )

    stock_rate = np.average(
        sample["own_stock"],
        weights=sample["weight"]
    )

    safe_rate = np.average(
        sample[variable],
        weights=sample["weight"]
    )

    difference, se, n, clusters = weighted_estimate(
        sample, "difference"
    )

    z_stat = (
        difference / se
        if se > 0
        else np.nan
    )

    # One-sided alternative:
    # Stock ownership is lower than safe asset ownership

    p_value = 0.5 * erfc(
        -z_stat / sqrt(2)
    )

    lower = difference - 1.96 * se
    upper = difference + 1.96 * se

    paired_results.append({
        "Comparison": "Stock vs. " + asset,
        "Observations": n,
        "Stock (%)": stock_rate * 100,
        "Safe Asset (%)": safe_rate * 100,
        "Difference (pp)": difference * 100,
        "Standard Error": se * 100,
        "95% CI Lower": lower * 100,
        "95% CI Upper": upper * 100,
        "Z-statistic": z_stat,
        "P-value": p_value
    })


paired_table = pd.DataFrame(paired_results)

paired_table["Adjusted P-value"] = holm_adjust(
    paired_table["P-value"]
)

paired_table["Decision"] = np.where(
    paired_table["Adjusted P-value"] < 0.05,
    "Reject H0",
    "Fail to reject H0"
)

print("\n" + "=" * 100)
print("WEIGHTED PAIRED TESTS: STOCK VS. SAFE ASSETS")
print("=" * 100)

print(
    paired_table.round(4).to_string(index=False)
)


# %% ANALYSIS 2A: DISTRIBUTION OF STOCK HOLDINGS

# Select public stock owners

stock_owners = df[
    df["own_public_stock"] == 1
].copy()

# Exclude observations with unknown stock values

stock_sample = stock_owners.dropna(
    subset=["stock_value_bracket", "weight"]
).copy()

stock_sample = stock_sample[
    stock_sample["weight"] > 0
]

bracket_order = [
    "Under 500",
    "500-999",
    "1,000-4,999",
    "5,000-24,999",
    "25,000-99,999",
    "100,000+"
]

# Unweighted frequency

counts = stock_sample[
    "stock_value_bracket"
].value_counts().reindex(
    bracket_order,
    fill_value=0
)

# Weighted frequency

weighted_counts = stock_sample.groupby(
    "stock_value_bracket"
)["weight"].sum().reindex(
    bracket_order,
    fill_value=0
)

# Weighted percentages

weighted_percent = (
    weighted_counts
    / weighted_counts.sum()
    * 100
)

cumulative_percent = weighted_percent.cumsum()

stock_distribution = pd.DataFrame({
    "Stock Value Bracket": bracket_order,
    "Observations": counts.to_numpy(),
    "Weighted Frequency": weighted_counts.to_numpy(),
    "Weighted Percentage": weighted_percent.to_numpy(),
    "Cumulative Percentage": cumulative_percent.to_numpy()
})

print("\n" + "=" * 90)
print("DISTRIBUTION OF PUBLIC STOCK HOLDINGS, 1950")
print("=" * 90)

print(
    stock_distribution.round(2).to_string(index=False)
)

print(
    "\nTotal public stockholders:",
    len(stock_owners)
)

print(
    "Stockholders with known values:",
    len(stock_sample)
)

print(
    "Excluded stockholders:",
    len(stock_owners) - len(stock_sample)
)

median_bracket = stock_distribution.loc[
    stock_distribution["Cumulative Percentage"] >= 50,
    "Stock Value Bracket"
].iloc[0]

print(
    "\nWeighted median stock value bracket:",
    median_bracket
)


# %% ANALYSIS 3A: CONCENTRATION INDICES

concentration_assets = {
    "Any stock": "own_stock",
    "War bonds": "has_war_bonds",
    "Savings accounts": "has_savings_account",
    "Checking accounts": "has_checking_account",
    "Life insurance": "has_life_insurance"
}

# Use original income rather than log income

concentration_data = df.copy()

concentration_data["rank_income"] = (
    concentration_data["income_1949"]
)

# Negative incomes are ranked below zero income

concentration_data.loc[
    concentration_data["income_1949_code"] == "0000Y",
    "rank_income"
] = -1

# Select common analytical sample

required_variables = [
    "rank_income",
    "weight",
    "cluster_id"
] + list(concentration_assets.values())

concentration_sample = concentration_data[
    required_variables
].dropna().copy()

concentration_sample = concentration_sample[
    concentration_sample["weight"] > 0
]

concentration_sample = concentration_sample.sort_values(
    "rank_income"
)

print(
    "\nCommon concentration analysis sample:",
    len(concentration_sample)
)


# Calculate weighted income ranks
# Identical incomes receive identical ranks

def weighted_rank(income, weights):

    temp = pd.DataFrame({
        "income": np.asarray(income),
        "weight": np.asarray(weights)
    })

    grouped = temp.groupby(
        "income"
    )["weight"].sum().sort_index()

    ranks = (
        grouped.cumsum() - grouped / 2
    ) / grouped.sum()

    return temp["income"].map(
        ranks
    ).to_numpy()


# Calculate concentration index

def concentration_index(y, income, weights):

    y = np.asarray(y, dtype=float)
    income = np.asarray(income, dtype=float)
    weights = np.asarray(weights, dtype=float)

    valid = weights > 0

    y = y[valid]
    income = income[valid]
    weights = weights[valid]

    ranks = weighted_rank(
        income, weights
    )

    mean_y = np.average(
        y, weights=weights
    )

    if mean_y == 0:
        return np.nan

    mean_rank = np.average(
        ranks,
        weights=weights
    )

    covariance = np.average(
        (y - mean_y) * (ranks - mean_rank),
        weights=weights
    )

    return 2 * covariance / mean_y


# Calculate concentration index for each asset

concentration_results = []

for asset, variable in concentration_assets.items():

    index = concentration_index(
        concentration_sample[variable],
        concentration_sample["rank_income"],
        concentration_sample["weight"]
    )

    concentration_results.append({
        "Asset": asset,
        "Concentration Index": index
    })


concentration_table = pd.DataFrame(
    concentration_results
)

concentration_table = concentration_table.sort_values(
    "Concentration Index",
    ascending=False
)

print("\n" + "=" * 70)
print("INCOME CONCENTRATION OF FINANCIAL ASSET OWNERSHIP")
print("=" * 70)

print(
    concentration_table.round(4).to_string(index=False)
)


# %% ANALYSIS 3B: CONCENTRATION CURVE CALCULATIONS

# Retain the calculation function without producing a graph

def concentration_curve(data, variable):

    temp = data[
        ["rank_income", "weight", variable]
    ].copy()

    temp["weighted_owners"] = (
        temp[variable] * temp["weight"]
    )

    grouped = temp.groupby("rank_income")[
        ["weight", "weighted_owners"]
    ].sum().sort_index()

    population_share = (
        grouped["weight"].cumsum()
        / grouped["weight"].sum()
    )

    owner_share = (
        grouped["weighted_owners"].cumsum()
        / grouped["weighted_owners"].sum()
    )

    x = np.concatenate([
        [0],
        population_share.to_numpy()
    ])

    y = np.concatenate([
        [0],
        owner_share.to_numpy()
    ])

    return x, y


# %% ANALYSIS 3C: CLUSTER BOOTSTRAP

# Number of bootstrap replications

B = 2000

# Random seed for reproducibility

rng = np.random.default_rng(42)

sample = concentration_sample.reset_index(
    drop=True
)

income = sample["rank_income"].to_numpy()

weights = sample["weight"].to_numpy(
    dtype=float
)

asset_names = list(
    concentration_assets.keys()
)

asset_columns = list(
    concentration_assets.values()
)

Y = sample[asset_columns].to_numpy(
    dtype=float
)

# Identify geographic clusters

clusters, cluster_codes = np.unique(
    sample["cluster_id"].astype(str),
    return_inverse=True
)

G = len(clusters)

if G < 2:
    raise ValueError(
        "Insufficient sampling clusters."
    )

print("\nNumber of sampling clusters:", G)


# Calculate all concentration indices simultaneously

def all_concentration_indices(Y, income, weights):

    valid = weights > 0

    y = Y[valid]
    inc = income[valid]
    w = weights[valid]

    ranks = weighted_rank(inc, w)

    means = np.average(
        y,
        axis=0,
        weights=w
    )

    mean_rank = np.average(
        ranks,
        weights=w
    )

    covariance = np.sum(
        w[:, None]
        * (y - means)
        * (ranks[:, None] - mean_rank),
        axis=0
    ) / w.sum()

    indices = np.divide(
        2 * covariance,
        means,
        out=np.full(len(means), np.nan),
        where=means > 0
    )

    return indices


# Original concentration indices

observed_indices = all_concentration_indices(
    Y,
    income,
    weights
)

# Store bootstrap results

bootstrap_indices = np.full(
    (B, len(asset_names)),
    np.nan
)

# Bootstrap geographic clusters with replacement

for b in range(B):

    selected_clusters = rng.integers(
        0,
        G,
        size=G
    )

    multiplicity = np.bincount(
        selected_clusters,
        minlength=G
    )

    bootstrap_weights = (
        weights
        * multiplicity[cluster_codes]
    )

    bootstrap_indices[b] = all_concentration_indices(
        Y,
        income,
        bootstrap_weights
    )

    if (b + 1) % 500 == 0:

        print(
            "Bootstrap replications completed:",
            b + 1,
            "/",
            B
        )


# Calculate bootstrap confidence intervals

bootstrap_summary = []

for j, asset in enumerate(asset_names):

    distribution = bootstrap_indices[:, j]

    bootstrap_summary.append({
        "Asset": asset,
        "Concentration Index": observed_indices[j],
        "Bootstrap SE": np.nanstd(
            distribution,
            ddof=1
        ),
        "95% CI Lower": np.nanpercentile(
            distribution,
            2.5
        ),
        "95% CI Upper": np.nanpercentile(
            distribution,
            97.5
        )
    })


concentration_ci_table = pd.DataFrame(
    bootstrap_summary
)

print("\n" + "=" * 90)
print("CONCENTRATION INDICES WITH BOOTSTRAP CONFIDENCE INTERVALS")
print("=" * 90)

print(
    concentration_ci_table.round(4).to_string(index=False)
)


# %% ANALYSIS 3D: TEST CONCENTRATION DIFFERENCES

concentration_tests = []

# Stock is the first asset in asset_names

stock_position = 0

for j in range(1, len(asset_names)):

    asset = asset_names[j]

    observed_difference = (
        observed_indices[stock_position]
        - observed_indices[j]
    )

    # Paired bootstrap differences

    bootstrap_difference = (
        bootstrap_indices[:, stock_position]
        - bootstrap_indices[:, j]
    )

    bootstrap_difference = bootstrap_difference[
        np.isfinite(bootstrap_difference)
    ]

    se = np.std(
        bootstrap_difference,
        ddof=1
    )

    lower = np.percentile(
        bootstrap_difference,
        2.5
    )

    upper = np.percentile(
        bootstrap_difference,
        97.5
    )

    # Center bootstrap distribution under the null

    null_distribution = (
        bootstrap_difference
        - observed_difference
    )

    # One-sided alternative:
    # Stock concentration exceeds safe asset concentration

    p_value = (
        1 + np.sum(
            null_distribution >= observed_difference
        )
    ) / (len(null_distribution) + 1)

    concentration_tests.append({
        "Comparison": "Stock vs. " + asset,
        "Stock Index": observed_indices[stock_position],
        "Asset Index": observed_indices[j],
        "Difference": observed_difference,
        "Bootstrap SE": se,
        "95% CI Lower": lower,
        "95% CI Upper": upper,
        "P-value": p_value
    })


concentration_test_table = pd.DataFrame(
    concentration_tests
)

concentration_test_table["Adjusted P-value"] = holm_adjust(
    concentration_test_table["P-value"]
)

concentration_test_table["Decision"] = np.where(
    concentration_test_table["Adjusted P-value"] < 0.05,
    "Reject H0",
    "Fail to reject H0"
)

print("\n" + "=" * 100)
print("BOOTSTRAP HYPOTHESIS TESTS: CONCENTRATION DIFFERENCES")
print("=" * 100)

print(
    concentration_test_table.round(4).to_string(
        index=False
    )
)


# %% ANALYSIS 4: ASSET OWNERSHIP BY INCOME GROUP

income_sample = concentration_sample.copy()

# Calculate weighted income percentiles

income_sample["percentile"] = weighted_rank(
    income_sample["rank_income"],
    income_sample["weight"]
) * 100

# Lower income: bottom 20%
# Middle income: middle 60%
# Upper income: top 20%

income_sample["income_group"] = pd.cut(
    income_sample["percentile"],
    bins=[0, 20, 80, 100],
    labels=[
        "Lower income",
        "Middle income",
        "Upper income"
    ],
    include_lowest=True
)

income_results = []

for group in [
    "Lower income",
    "Middle income",
    "Upper income"
]:

    subset = income_sample[
        income_sample["income_group"] == group
    ]

    for asset, variable in concentration_assets.items():

        rate, se, n, clusters = weighted_estimate(
            subset,
            variable
        )

        income_results.append({
            "Income Group": group,
            "Asset": asset,
            "Observations": n,
            "Ownership (%)": rate * 100,
            "95% CI Lower": max(
                0, rate - 1.96 * se
            ) * 100,
            "95% CI Upper": min(
                1, rate + 1.96 * se
            ) * 100
        })


income_ownership_table = pd.DataFrame(
    income_results
)

income_pivot = income_ownership_table.pivot(
    index="Asset",
    columns="Income Group",
    values="Ownership (%)"
)

income_pivot = income_pivot[
    [
        "Lower income",
        "Middle income",
        "Upper income"
    ]
]

print("\n" + "=" * 80)
print("WEIGHTED ASSET OWNERSHIP BY INCOME GROUP")
print("=" * 80)

print(
    income_pivot.round(2).to_string()
)


# ============================================================
# WHO OWNED STOCK? BIVARIATE ANALYSIS
# ============================================================

# %% ANALYSIS 4A: WEIGHTED CROSS-TABULATIONS

group_variables = {
    "Income bracket": "income_bracket",
    "Education": "education",
    "Age": "age_group",
    "Occupation": "occupation_group",
    "South": "south",
    "Place size": "place_size",
    "Farm status": "farm",
    "Business ownership": "owns_business"
}

# Order categories for presentation

category_orders = {

    "income_bracket": [
        "Negative",
        "0-999",
        "1,000-1,999",
        "2,000-2,999",
        "3,000-3,999",
        "4,000-4,999",
        "5,000-7,499",
        "7,500-9,999",
        "10,000+"
    ],

    "education": [
        "None",
        "Grammar school",
        "High school",
        "College"
    ],

    "age_group": [
        "18-24",
        "25-34",
        "35-44",
        "45-54",
        "55-64",
        "65+"
    ],

    "place_size": [
        "Metro central city",
        "Metro suburb/rural",
        "City 50,000+",
        "City 2,500-50,000",
        "Town under 2,500",
        "Open country"
    ],

    "south": [0, 1],
    "farm": [0, 1],
    "owns_business": [0, 1]
}

# Labels for binary variables

binary_labels = {

    "south": {
        0: "Non-South",
        1: "South"
    },

    "farm": {
        0: "Non-farm",
        1: "Farm"
    },

    "owns_business": {
        0: "Non-business owner",
        1: "Business owner"
    }
}


# Function for weighted cross-tabulations

def weighted_crosstab(data, variable):

    sample = data[
        [variable, "own_stock", "weight"]
    ].dropna().copy()

    sample = sample[sample["weight"] > 0]

    sample["weighted_stock"] = (
        sample["own_stock"] * sample["weight"]
    )

    sample["weighted_nonstock"] = (
        (1 - sample["own_stock"])
        * sample["weight"]
    )

    table = sample.groupby(
        variable,
        observed=True
    ).agg(
        Observations=("own_stock", "size"),
        Stockholders=("own_stock", "sum"),
        Weighted_Population=("weight", "sum"),
        Weighted_Stockholders=("weighted_stock", "sum"),
        Weighted_Nonstockholders=("weighted_nonstock", "sum")
    )

    # Percentage of each group owning stock

    table["Stock Ownership (%)"] = (
        table["Weighted_Stockholders"]
        / table["Weighted_Population"]
        * 100
    )

    # Percentage of each group not owning stock

    table["No Stock (%)"] = (
        table["Weighted_Nonstockholders"]
        / table["Weighted_Population"]
        * 100
    )

    # Percentage of total population in each group

    table["Population Share (%)"] = (
        table["Weighted_Population"]
        / table["Weighted_Population"].sum()
        * 100
    )

    # Percentage of all stockholders in each group

    table["Share of Stockholders (%)"] = (
        table["Weighted_Stockholders"]
        / table["Weighted_Stockholders"].sum()
        * 100
    )

    # Arrange ordered categories

    if variable in category_orders:

        order = [
            category
            for category in category_orders[variable]
            if category in table.index
        ]

        order += [
            category
            for category in table.index
            if category not in order
        ]

        table = table.reindex(order)

    else:

        table = table.sort_values(
            "Stock Ownership (%)",
            ascending=False
        )

    if variable in binary_labels:

        table = table.rename(
            index=binary_labels[variable]
        )

    return table


# Generate all cross-tabulations

group_tables = {}

for name, variable in group_variables.items():

    table = weighted_crosstab(
        df, variable
    )

    group_tables[name] = table

    print("\n" + "=" * 100)
    print("STOCK OWNERSHIP BY " + name.upper())
    print("=" * 100)

    print(
        table[[
            "Observations",
            "Stockholders",
            "Stock Ownership (%)",
            "No Stock (%)",
            "Population Share (%)",
            "Share of Stockholders (%)"
        ]].round(2).to_string()
    )


# Combine all cross-tabulations

all_group_tables = pd.concat(
    group_tables,
    names=["Characteristic", "Category"]
)


# %% ANALYSIS 4B: OVERALL STOCK OWNERSHIP RATE

# Retain the overall ownership calculation without plotting

overall_sample = df[
    ["own_stock", "weight"]
].dropna()

overall_sample = overall_sample[
    overall_sample["weight"] > 0
]

overall_stock_rate = np.average(
    overall_sample["own_stock"],
    weights=overall_sample["weight"]
) * 100

print(
    "\nOverall weighted stock ownership rate:",
    round(overall_stock_rate, 3),
    "%"
)


# %% ANALYSIS 4C: WEIGHTED LOGISTIC REGRESSION AND WALD TESTS

# Survey-weighted logistic regression
# with cluster-robust covariance

def weighted_logit_cluster(y, X, weights, clusters):

    y = np.asarray(y, dtype=float)
    X = np.asarray(X, dtype=float)
    weights = np.asarray(weights, dtype=float)
    clusters = np.asarray(clusters)

    n, k = X.shape

    if n <= k:
        raise ValueError(
            "Insufficient observations."
        )

    if np.linalg.matrix_rank(X) < k:
        raise ValueError(
            "Model matrix is rank deficient."
        )

    # Fit weighted logistic regression

    model = sm.GLM(
        y,
        X,
        family=sm.families.Binomial(),
        freq_weights=weights
    )

    with warnings.catch_warnings():

        warnings.simplefilter(
            "error", RuntimeWarning
        )

        result = model.fit(
            maxiter=200
        )

    if not result.converged:

        raise ValueError(
            "Model did not converge."
        )

    probabilities = np.asarray(
        result.fittedvalues
    )

    # Check for possible separation

    if np.max(np.abs(result.params)) > 25:

        raise ValueError(
            "Possible complete or quasi-complete separation."
        )

    # Weighted score for each observation

    scores = (
        X
        * (weights * (y - probabilities))[:, None]
    )

    # Aggregate scores within geographic clusters

    score_df = pd.DataFrame(scores)

    score_df["cluster"] = clusters

    cluster_scores = score_df.groupby(
        "cluster"
    ).sum().to_numpy()

    G = len(cluster_scores)

    if G <= k:

        raise ValueError(
            "Too few clusters for reliable joint inference."
        )

    # Information matrix

    working_weights = (
        weights
        * probabilities
        * (1 - probabilities)
    )

    information = (
        X.T @ (working_weights[:, None] * X)
    )

    bread = np.linalg.inv(
        information
    )

    # Cluster score covariance

    meat = (
        cluster_scores.T @ cluster_scores
    )

    # Finite-sample adjustment

    correction = (
        G / (G - 1)
        * (n - 1) / (n - k)
    )

    # Cluster-robust covariance matrix

    covariance = (
        correction
        * bread
        @ meat
        @ bread
    )

    return result, covariance, G


# Store regression results

wald_results = []

bivariate_models = {}

# Estimate separate model for each variable

for name, variable in group_variables.items():

    sample = df[
        [
            "own_stock",
            variable,
            "weight",
            "cluster_id"
        ]
    ].dropna().copy()

    sample = sample[sample["weight"] > 0]

    try:

        # Create dummy variables
        # First category becomes reference group

        X = pd.get_dummies(
            sample[variable].astype(str),
            prefix=variable,
            drop_first=True,
            dtype=float
        )

        X = sm.add_constant(
            X,
            has_constant="add"
        )

        y = sample["own_stock"]

        result, covariance, G = weighted_logit_cluster(
            y,
            X,
            sample["weight"],
            sample["cluster_id"]
        )

        # Exclude intercept from joint Wald test

        coefficients = np.asarray(
            result.params
        )[1:]

        coefficient_covariance = covariance[1:, 1:]

        degrees_freedom = len(
            coefficients
        )

        if degrees_freedom == 0:

            raise ValueError(
                "Only one valid group category."
            )

        if np.linalg.matrix_rank(
            coefficient_covariance
        ) < degrees_freedom:

            raise ValueError(
                "Wald covariance matrix is singular."
            )

        # Joint Wald chi-square statistic

        wald_statistic = float(
            coefficients.T
            @ np.linalg.solve(
                coefficient_covariance,
                coefficients
            )
        )

        p_value = chi2.sf(
            wald_statistic,
            degrees_freedom
        )

        # Save regression model

        bivariate_models[name] = {
            "model": result,
            "covariance": covariance,
            "predictors": X.columns.tolist()
        }

        wald_results.append({
            "Characteristic": name,
            "Observations": len(sample),
            "Clusters": G,
            "Categories": sample[variable].nunique(),
            "Wald Chi-square": wald_statistic,
            "Degrees of Freedom": degrees_freedom,
            "P-value": p_value,
            "Status": "Estimated"
        })

    except Exception as error:

        print(
            "\nModel could not be estimated:",
            name,
            error
        )

        wald_results.append({
            "Characteristic": name,
            "Observations": len(sample),
            "Clusters": sample["cluster_id"].nunique(),
            "Categories": sample[variable].nunique(),
            "Wald Chi-square": np.nan,
            "Degrees of Freedom": np.nan,
            "P-value": np.nan,
            "Status": str(error)
        })


# Create summary table

wald_table = pd.DataFrame(
    wald_results
)

# Adjust for multiple comparisons

valid = wald_table["P-value"].notna()

wald_table["Adjusted P-value"] = np.nan

if valid.any():

    wald_table.loc[
        valid,
        "Adjusted P-value"
    ] = holm_adjust(
        wald_table.loc[valid, "P-value"]
    )


wald_table["Decision"] = np.select(
    [
        wald_table["P-value"].isna(),
        wald_table["Adjusted P-value"] < 0.05
    ],
    [
        "Not estimated",
        "Reject H0"
    ],
    default="Fail to reject H0"
)

print("\n" + "=" * 110)
print("BIVARIATE STOCK OWNERSHIP: CLUSTER-ROBUST WALD TESTS")
print("=" * 110)

print(
    wald_table.round(4).to_string(index=False)
)


# %% ANALYSIS 5A: CREATE ORDERED SCORES

# Income bracket scores

income_score_map = {
    "Negative": 0,
    "0-999": 1,
    "1,000-1,999": 2,
    "2,000-2,999": 3,
    "3,000-3,999": 4,
    "4,000-4,999": 5,
    "5,000-7,499": 6,
    "7,500-9,999": 7,
    "10,000+": 8
}

# Education scores

education_score_map = {
    "None": 0,
    "Grammar school": 1,
    "High school": 2,
    "College": 3
}

# Age scores

age_score_map = {
    "18-24": 0,
    "25-34": 1,
    "35-44": 2,
    "45-54": 3,
    "55-64": 4,
    "65+": 5
}

# Create ordered scores

df["trend_income"] = (
    df["income_bracket"].map(
        income_score_map
    )
)

df["trend_education"] = (
    df["education"].map(
        education_score_map
    )
)

df["trend_age"] = (
    df["age_group"].map(
        age_score_map
    )
)

# Verify category coding

print("\nINCOME SCORE CODING")

print(
    df[["income_bracket", "trend_income"]]
    .drop_duplicates()
    .sort_values("trend_income")
    .to_string(index=False)
)

print("\nEDUCATION SCORE CODING")

print(
    df[["education", "trend_education"]]
    .drop_duplicates()
    .sort_values("trend_education")
    .to_string(index=False)
)

print("\nAGE SCORE CODING")

print(
    df[["age_group", "trend_age"]]
    .drop_duplicates()
    .sort_values("trend_age")
    .to_string(index=False)
)


# %% ANALYSIS 5B: WEIGHTED LOGISTIC TREND TESTS

trend_variables = {
    "Income": "trend_income",
    "Education": "trend_education",
    "Age": "trend_age"
}

trend_results = []

trend_models = {}

for name, variable in trend_variables.items():

    sample = df[
        [
            "own_stock",
            variable,
            "weight",
            "cluster_id"
        ]
    ].dropna().copy()

    sample = sample[sample["weight"] > 0]

    try:

        # Independent variable and intercept

        X = sm.add_constant(
            sample[[variable]].astype(float),
            has_constant="add"
        )

        y = sample["own_stock"]

        # Estimate weighted logistic regression

        result, covariance, G = weighted_logit_cluster(
            y,
            X,
            sample["weight"],
            sample["cluster_id"]
        )

        coefficient = np.asarray(
            result.params
        )[1]

        # Cluster-robust standard error

        se = np.sqrt(
            covariance[1, 1]
        )

        if not np.isfinite(se) or se <= 0:

            raise ValueError(
                "Invalid standard error."
            )

        z_stat = coefficient / se

        # One-sided alternative: positive trend

        p_one_sided = norm.sf(
            z_stat
        )

        # Two-sided alternative: nonzero trend

        p_two_sided = 2 * norm.sf(
            abs(z_stat)
        )

        odds_ratio = np.exp(
            coefficient
        )

        lower = coefficient - 1.96 * se
        upper = coefficient + 1.96 * se

        or_lower = np.exp(lower)
        or_upper = np.exp(upper)

        odds_change = (
            odds_ratio - 1
        ) * 100

        # Save regression model

        trend_models[name] = {
            "model": result,
            "covariance": covariance
        }

        # Store results

        trend_results.append({
            "Variable": name,
            "Observations": len(sample),
            "Clusters": G,
            "Coefficient": coefficient,
            "Standard Error": se,
            "Z-statistic": z_stat,
            "Odds Ratio": odds_ratio,
            "OR 95% CI Lower": or_lower,
            "OR 95% CI Upper": or_upper,
            "Change in Odds (%)": odds_change,
            "One-sided P-value": p_one_sided,
            "Two-sided P-value": p_two_sided,
            "Status": "Estimated"
        })

    except Exception as error:

        print(
            "\nTrend model could not be estimated:",
            name,
            error
        )

        trend_results.append({
            "Variable": name,
            "Observations": len(sample),
            "One-sided P-value": np.nan,
            "Status": str(error)
        })


# Create results table

trend_table = pd.DataFrame(
    trend_results
)

# Holm correction

valid = trend_table[
    "One-sided P-value"
].notna()

trend_table["Adjusted P-value"] = np.nan

if valid.any():

    trend_table.loc[
        valid,
        "Adjusted P-value"
    ] = holm_adjust(
        trend_table.loc[
            valid,
            "One-sided P-value"
        ]
    )


# Hypothesis decisions

trend_table["Decision"] = np.select(
    [
        trend_table["One-sided P-value"].isna(),
        trend_table["Adjusted P-value"] < 0.05
    ],
    [
        "Not estimated",
        "Reject H0"
    ],
    default="Fail to reject H0"
)

print("\n" + "=" * 120)
print("WEIGHTED LOGISTIC REGRESSION: ORDERED TREND TESTS")
print("=" * 120)

print(
    trend_table.round(4).to_string(index=False)
)


# ============================================================
# END OF PART 2
# ============================================================

print("\nAnalyses 1-5 completed successfully.")

# ============================================================
# PART 3: MULTIVARIATE STATISTICAL ANALYSIS
# ANALYSES 6-9
# ============================================================

from scipy.special import expit


# %% COLLEGE EDUCATION AND BUSINESS OWNERSHIP

joint_sample = df[
    ["education", "owns_business", "own_stock", "weight"]
].dropna().copy()

joint_sample = joint_sample[joint_sample["weight"] > 0]

joint_sample["college"] = (
    joint_sample["education"] == "College"
).astype(int)

joint_sample["Education and Business"] = np.select(
    [
        (joint_sample["college"] == 0)
        & (joint_sample["owns_business"] == 0),

        (joint_sample["college"] == 1)
        & (joint_sample["owns_business"] == 0),

        (joint_sample["college"] == 0)
        & (joint_sample["owns_business"] == 1),

        (joint_sample["college"] == 1)
        & (joint_sample["owns_business"] == 1)
    ],
    [
        "Non-college, non-business owner",
        "College, non-business owner",
        "Non-college, business owner",
        "College, business owner"
    ],
    default="Unknown"
)

education_business_table = weighted_crosstab(
    joint_sample,
    "Education and Business"
)

print("\n" + "=" * 100)
print("STOCK OWNERSHIP BY EDUCATION AND BUSINESS OWNERSHIP")
print("=" * 100)

print(
    education_business_table[
        [
            "Observations",
            "Stockholders",
            "Stock Ownership (%)",
            "Population Share (%)",
            "Share of Stockholders (%)"
        ]
    ].round(2).to_string()
)


# %% ANALYSIS 6A: PREPARE MULTIVARIATE REGRESSION DATA

main_variables = [
    "own_stock",
    "log_income",
    "education",
    "age_group",
    "occupation_group",
    "south",
    "place_size",
    "owns_business",
    "weight",
    "cluster_id"
]

main_sample = df[main_variables].dropna().copy()

main_sample = main_sample[
    main_sample["weight"] > 0
].reset_index(drop=True)

print("\n" + "=" * 100)
print("MAIN MULTIVARIATE REGRESSION SAMPLE")
print("=" * 100)

print("Observations:", len(main_sample))
print("Excluded observations:", len(df) - len(main_sample))
print("Sampling clusters:", main_sample["cluster_id"].nunique())
print("Stockholders:", int(main_sample["own_stock"].sum()))

reference_categories = {
    "education": "High school",
    "age_group": "35-44",
    "occupation_group": "Unskilled/service",
    "place_size": "Metro central city"
}


# Construct regression design matrix

def make_design(data, predictors):

    X = pd.DataFrame(
        {"const": 1.0},
        index=data.index
    )

    for variable in predictors:

        if variable in reference_categories:

            categories = sorted(
                data[variable].dropna().unique()
            )

            reference = reference_categories[variable]

            if reference not in categories:
                reference = categories[0]

            for category in categories:

                if category == reference:
                    continue

                X[variable + ": " + str(category)] = (
                    data[variable] == category
                ).astype(float)

        else:

            X[variable] = data[variable].astype(float)

    return X.astype(float)


main_predictors = [
    "log_income",
    "education",
    "age_group",
    "occupation_group",
    "south",
    "place_size",
    "owns_business"
]

X_main = make_design(
    main_sample,
    main_predictors
)

y_main = main_sample["own_stock"]
w_main = main_sample["weight"]
clusters_main = main_sample["cluster_id"]

print("\nReference categories:")

for variable, reference in reference_categories.items():
    print(variable, ":", reference)


# %% ANALYSIS 6B: MAIN WEIGHTED LOGISTIC REGRESSION

main_model, main_covariance, main_clusters = (
    weighted_logit_cluster(
        y_main,
        X_main,
        w_main,
        clusters_main
    )
)


# Create regression results table

def regression_table(model, covariance, names):

    coefficients = np.asarray(model.params)

    standard_errors = np.sqrt(
        np.maximum(np.diag(covariance), 0)
    )

    z_statistics = coefficients / standard_errors

    p_values = 2 * norm.sf(
        np.abs(z_statistics)
    )

    lower = coefficients - 1.96 * standard_errors
    upper = coefficients + 1.96 * standard_errors

    table = pd.DataFrame({
        "Variable": list(names),
        "Coefficient": coefficients,
        "Robust SE": standard_errors,
        "Z-statistic": z_statistics,
        "P-value": p_values,
        "Odds Ratio": np.exp(coefficients),
        "OR 95% CI Lower": np.exp(lower),
        "OR 95% CI Upper": np.exp(upper)
    })

    table["Significance"] = np.select(
        [
            table["P-value"] < 0.01,
            table["P-value"] < 0.05,
            table["P-value"] < 0.10
        ],
        ["***", "**", "*"],
        default=""
    )

    return table


main_regression_table = regression_table(
    main_model,
    main_covariance,
    X_main.columns
)

print("\n" + "=" * 120)
print("MAIN WEIGHTED LOGISTIC REGRESSION: STOCK OWNERSHIP")
print("=" * 120)

print(
    main_regression_table.round(4).to_string(index=False)
)

print("\nObservations:", len(main_sample))
print("Sampling clusters:", main_clusters)
print("Survey weights: Yes")
print("Cluster-robust standard errors: Yes")
print("*** p < 0.01, ** p < 0.05, * p < 0.10")


# %% ANALYSIS 6C: AVERAGE MARGINAL EFFECTS

beta_main = np.asarray(main_model.params)

X_array = X_main.to_numpy(dtype=float)

weights_array = w_main.to_numpy(dtype=float)

column_names = X_main.columns.tolist()


# Survey-weighted average predicted probability

def average_probability(X, beta, weights):

    probabilities = expit(
        np.asarray(X, dtype=float) @ beta
    )

    return np.average(
        probabilities,
        weights=weights
    )


# Numerical delta method for standard errors

def delta_method(function, beta, covariance):

    beta = np.asarray(beta, dtype=float)

    gradient = np.zeros(len(beta))

    for j in range(len(beta)):

        step = 1e-5 * max(1, abs(beta[j]))

        beta_plus = beta.copy()
        beta_minus = beta.copy()

        beta_plus[j] += step
        beta_minus[j] -= step

        gradient[j] = (
            function(beta_plus)
            - function(beta_minus)
        ) / (2 * step)

    variance = float(
        gradient.T @ covariance @ gradient
    )

    return np.sqrt(max(variance, 0))


# Calculate average marginal effects

ame_results = []

for variable in column_names:

    if variable == "const":
        continue

    position = column_names.index(variable)

    # Continuous variable: derivative of probability

    if variable == "log_income":

        def effect_function(beta):

            probabilities = expit(X_array @ beta)

            effects = (
                beta[position]
                * probabilities
                * (1 - probabilities)
            )

            return np.average(
                effects,
                weights=weights_array
            )

    # Categorical variables:
    # Compare category with its reference group

    elif ": " in variable:

        original_variable = variable.split(": ", 1)[0]

        related_positions = [
            i for i, name in enumerate(column_names)
            if name.startswith(original_variable + ": ")
        ]

        X_reference = X_array.copy()
        X_category = X_array.copy()

        X_reference[:, related_positions] = 0
        X_category[:, related_positions] = 0

        X_category[:, position] = 1

        def effect_function(beta):

            return (
                average_probability(
                    X_category,
                    beta,
                    weights_array
                )
                - average_probability(
                    X_reference,
                    beta,
                    weights_array
                )
            )

    # Binary variables: discrete change from zero to one

    else:

        X_zero = X_array.copy()
        X_one = X_array.copy()

        X_zero[:, position] = 0
        X_one[:, position] = 1

        def effect_function(beta):

            return (
                average_probability(
                    X_one,
                    beta,
                    weights_array
                )
                - average_probability(
                    X_zero,
                    beta,
                    weights_array
                )
            )

    ame = effect_function(beta_main)

    se = delta_method(
        effect_function,
        beta_main,
        main_covariance
    )

    z_stat = ame / se if se > 0 else np.nan

    p_value = 2 * norm.sf(abs(z_stat))

    ame_results.append({
        "Variable": variable,
        "AME (pp)": ame * 100,
        "Robust SE (pp)": se * 100,
        "Z-statistic": z_stat,
        "P-value": p_value,
        "95% CI Lower": (ame - 1.96 * se) * 100,
        "95% CI Upper": (ame + 1.96 * se) * 100
    })


ame_table = pd.DataFrame(ame_results)

ame_table["Significance"] = np.select(
    [
        ame_table["P-value"] < 0.01,
        ame_table["P-value"] < 0.05,
        ame_table["P-value"] < 0.10
    ],
    ["***", "**", "*"],
    default=""
)

print("\n" + "=" * 120)
print("AVERAGE MARGINAL EFFECTS ON STOCK OWNERSHIP")
print("=" * 120)

print(
    ame_table.round(4).to_string(index=False)
)

print("\nEffects are reported in percentage points.")
print("Education reference category: High school")


# %% ANALYSIS 6D: EFFECT OF DOUBLING INCOME

income_position = column_names.index("log_income")

X_original_income = X_array.copy()

X_double_income = X_array.copy()

X_double_income[:, income_position] += np.log(2)


def doubling_income_effect(beta):

    return (
        average_probability(
            X_double_income,
            beta,
            weights_array
        )
        - average_probability(
            X_original_income,
            beta,
            weights_array
        )
    )


doubling_effect = doubling_income_effect(beta_main)

doubling_se = delta_method(
    doubling_income_effect,
    beta_main,
    main_covariance
)

doubling_z = (
    doubling_effect / doubling_se
    if doubling_se > 0
    else np.nan
)

doubling_income_table = pd.DataFrame({
    "Income Change": ["Doubling income"],
    "Marginal Effect (pp)": [doubling_effect * 100],
    "Robust SE (pp)": [doubling_se * 100],
    "95% CI Lower": [
        (doubling_effect - 1.96 * doubling_se) * 100
    ],
    "95% CI Upper": [
        (doubling_effect + 1.96 * doubling_se) * 100
    ],
    "P-value": [2 * norm.sf(abs(doubling_z))]
})

print("\n" + "=" * 100)
print("ESTIMATED EFFECT OF DOUBLING INCOME")
print("=" * 100)

print(
    doubling_income_table.round(4).to_string(index=False)
)


# %% ANALYSIS 6E: MAIN HYPOTHESIS TESTS

main_hypotheses = {
    "College education increases stock ownership":
        "education: College",

    "Income increases stock ownership":
        "log_income"
}

main_hypothesis_results = []

for hypothesis, variable in main_hypotheses.items():

    position = column_names.index(variable)

    coefficient = beta_main[position]

    se = np.sqrt(
        main_covariance[position, position]
    )

    z_stat = coefficient / se

    # One-sided positive alternative

    p_value = norm.sf(z_stat)

    main_hypothesis_results.append({
        "Hypothesis": hypothesis,
        "Variable": variable,
        "Coefficient": coefficient,
        "Robust SE": se,
        "Z-statistic": z_stat,
        "Odds Ratio": np.exp(coefficient),
        "One-sided P-value": p_value,
        "Two-sided P-value": 2 * norm.sf(abs(z_stat))
    })


main_hypothesis_table = pd.DataFrame(
    main_hypothesis_results
)

main_hypothesis_table["Adjusted P-value"] = holm_adjust(
    main_hypothesis_table["One-sided P-value"]
)

main_hypothesis_table["Decision"] = np.where(
    main_hypothesis_table["Adjusted P-value"] < 0.05,
    "Reject H0",
    "Fail to reject H0"
)

print("\n" + "=" * 120)
print("MAIN MULTIVARIATE HYPOTHESIS TESTS")
print("=" * 120)

print(
    main_hypothesis_table.round(4).to_string(index=False)
)


# ============================================================
# ANALYSIS 7: DOES EDUCATION ADD EXPLANATORY POWER?
# ============================================================

# %% ANALYSIS 7A: NESTED LOGISTIC REGRESSION MODELS

# Both models use the same complete-case sample.

X_income = make_design(
    main_sample,
    ["log_income"]
)

X_income_education = make_design(
    main_sample,
    ["log_income", "education"]
)


# Model 1: Income only

income_model, income_covariance, income_clusters = (
    weighted_logit_cluster(
        y_main,
        X_income,
        w_main,
        clusters_main
    )
)


# Model 2: Income and education

income_education_model, income_education_covariance, \
    income_education_clusters = weighted_logit_cluster(
        y_main,
        X_income_education,
        w_main,
        clusters_main
    )


print("\n" + "=" * 100)
print("MODEL 1: INCOME ONLY")
print("=" * 100)

print(
    regression_table(
        income_model,
        income_covariance,
        X_income.columns
    ).round(4).to_string(index=False)
)

print("\n" + "=" * 100)
print("MODEL 2: INCOME AND EDUCATION")
print("=" * 100)

print(
    regression_table(
        income_education_model,
        income_education_covariance,
        X_income_education.columns
    ).round(4).to_string(index=False)
)


# %% ANALYSIS 7B: MODEL FIT AND PREDICTIVE PERFORMANCE

def weighted_log_likelihood(y, probabilities, weights):

    y = np.asarray(y, dtype=float)

    probabilities = np.clip(
        np.asarray(probabilities, dtype=float),
        1e-12,
        1 - 1e-12
    )

    weights = np.asarray(weights, dtype=float)

    return np.sum(
        weights * (
            y * np.log(probabilities)
            + (1 - y) * np.log(1 - probabilities)
        )
    )


# Weighted area under the ROC curve
# Correctly accounts for tied predictions

def weighted_auc(y, probabilities, weights):

    temp = pd.DataFrame({
        "outcome": np.asarray(y, dtype=float),
        "probability": np.asarray(
            probabilities,
            dtype=float
        ),
        "weight": np.asarray(weights, dtype=float)
    })

    temp["positive_weight"] = (
        temp["weight"] * temp["outcome"]
    )

    temp["negative_weight"] = (
        temp["weight"] * (1 - temp["outcome"])
    )

    grouped = temp.groupby(
        "probability"
    )[
        ["positive_weight", "negative_weight"]
    ].sum().sort_index()

    total_positive = grouped["positive_weight"].sum()
    total_negative = grouped["negative_weight"].sum()

    if total_positive == 0 or total_negative == 0:
        return np.nan

    cumulative_negative = (
        grouped["negative_weight"].cumsum()
        - grouped["negative_weight"] / 2
    )

    auc = np.sum(
        grouped["positive_weight"]
        * cumulative_negative
    ) / (total_positive * total_negative)

    return auc


# Intercept-only log likelihood

null_probability = np.average(
    y_main,
    weights=w_main
)

null_predictions = np.full(
    len(y_main),
    null_probability
)

null_ll = weighted_log_likelihood(
    y_main,
    null_predictions,
    w_main
)


# Compare income-only, income + education, and full models

comparison_models = [
    (
        "Income only",
        income_model,
        X_income
    ),
    (
        "Income + education",
        income_education_model,
        X_income_education
    ),
    (
        "Full model",
        main_model,
        X_main
    )
]

model_comparison_results = []

for name, model, design in comparison_models:

    predictions = expit(
        design.to_numpy(dtype=float)
        @ np.asarray(model.params)
    )

    log_likelihood = weighted_log_likelihood(
        y_main,
        predictions,
        w_main
    )

    pseudo_r2 = 1 - (
        log_likelihood / null_ll
    )

    auc = weighted_auc(
        y_main,
        predictions,
        w_main
    )

    model_comparison_results.append({
        "Model": name,
        "Observations": len(main_sample),
        "Parameters": design.shape[1],
        "Log Likelihood": log_likelihood,
        "McFadden Pseudo R2": pseudo_r2,
        "Weighted AUC": auc
    })


model_comparison_table = pd.DataFrame(
    model_comparison_results
)

print("\n" + "=" * 110)
print("MODEL COMPARISON: EXPLANATORY AND PREDICTIVE PERFORMANCE")
print("=" * 110)

print(
    model_comparison_table.round(4).to_string(index=False)
)

income_r2 = model_comparison_table.loc[
    model_comparison_table["Model"] == "Income only",
    "McFadden Pseudo R2"
].iloc[0]

education_r2 = model_comparison_table.loc[
    model_comparison_table["Model"] == "Income + education",
    "McFadden Pseudo R2"
].iloc[0]

income_auc = model_comparison_table.loc[
    model_comparison_table["Model"] == "Income only",
    "Weighted AUC"
].iloc[0]

education_auc = model_comparison_table.loc[
    model_comparison_table["Model"] == "Income + education",
    "Weighted AUC"
].iloc[0]

print(
    "\nIncrease in McFadden pseudo R2:",
    round(education_r2 - income_r2, 4)
)

print(
    "Increase in weighted AUC:",
    round(education_auc - income_auc, 4)
)


# %% ANALYSIS 7C: JOINT WALD TEST FOR EDUCATION

def joint_wald_test(beta, covariance, positions):

    beta = np.asarray(beta, dtype=float)

    selected_beta = beta[positions]

    selected_covariance = covariance[
        np.ix_(positions, positions)
    ]

    degrees_freedom = len(positions)

    if degrees_freedom == 0:

        raise ValueError(
            "No coefficients selected for Wald test."
        )

    if np.linalg.matrix_rank(
        selected_covariance
    ) < degrees_freedom:

        raise ValueError(
            "Selected covariance matrix is singular."
        )

    statistic = float(
        selected_beta.T
        @ np.linalg.solve(
            selected_covariance,
            selected_beta
        )
    )

    p_value = chi2.sf(
        statistic,
        degrees_freedom
    )

    return statistic, degrees_freedom, p_value


education_positions_nested = [
    i for i, name in enumerate(X_income_education.columns)
    if name.startswith("education: ")
]

education_positions_full = [
    i for i, name in enumerate(X_main.columns)
    if name.startswith("education: ")
]

education_wald_results = []

for name, model, covariance, positions in [
    (
        "Income + education",
        income_education_model,
        income_education_covariance,
        education_positions_nested
    ),
    (
        "Full model",
        main_model,
        main_covariance,
        education_positions_full
    )
]:

    statistic, degrees_freedom, p_value = joint_wald_test(
        model.params,
        covariance,
        positions
    )

    education_wald_results.append({
        "Model": name,
        "Wald Chi-square": statistic,
        "Degrees of Freedom": degrees_freedom,
        "P-value": p_value,
        "Decision": (
            "Reject H0"
            if p_value < 0.05
            else "Fail to reject H0"
        )
    })


education_wald_table = pd.DataFrame(
    education_wald_results
)

print("\n" + "=" * 100)
print("JOINT WALD TEST: EDUCATION AFTER CONTROLLING FOR INCOME")
print("=" * 100)

print(
    education_wald_table.round(4).to_string(index=False)
)

print(
    "\nH0: All education coefficients are jointly zero."
)

print(
    "H1: At least one education coefficient is nonzero."
)


# ============================================================
# ANALYSIS 8: INCOME AND COLLEGE INTERACTION
# ============================================================

# %% ANALYSIS 8A: INCOME X COLLEGE INTERACTION

interaction_sample = main_sample.copy()

interaction_sample["college"] = (
    interaction_sample["education"] == "College"
).astype(int)

weighted_mean_log_income = np.average(
    interaction_sample["log_income"],
    weights=interaction_sample["weight"]
)

interaction_sample["centered_log_income"] = (
    interaction_sample["log_income"]
    - weighted_mean_log_income
)

interaction_sample["income_college"] = (
    interaction_sample["centered_log_income"]
    * interaction_sample["college"]
)

interaction_predictors = [
    "centered_log_income",
    "education",
    "age_group",
    "occupation_group",
    "south",
    "place_size",
    "owns_business",
    "income_college"
]

X_interaction = make_design(
    interaction_sample,
    interaction_predictors
)

y_interaction = interaction_sample["own_stock"]

w_interaction = interaction_sample["weight"]

clusters_interaction = interaction_sample["cluster_id"]

interaction_model, interaction_covariance, interaction_clusters = (
    weighted_logit_cluster(
        y_interaction,
        X_interaction,
        w_interaction,
        clusters_interaction
    )
)

interaction_table = regression_table(
    interaction_model,
    interaction_covariance,
    X_interaction.columns
)

print("\n" + "=" * 120)
print("WEIGHTED LOGIT: INCOME X COLLEGE INTERACTION")
print("=" * 120)

print(
    interaction_table.round(4).to_string(index=False)
)


# Formal interaction hypothesis test

interaction_position = (
    X_interaction.columns.tolist()
    .index("income_college")
)

interaction_coefficient = np.asarray(
    interaction_model.params
)[interaction_position]

interaction_se = np.sqrt(
    interaction_covariance[
        interaction_position,
        interaction_position
    ]
)

interaction_z = (
    interaction_coefficient / interaction_se
)

interaction_p = 2 * norm.sf(
    abs(interaction_z)
)

interaction_test = pd.DataFrame({
    "Hypothesis": [
        "College effect varies with income"
    ],
    "Coefficient": [interaction_coefficient],
    "Robust SE": [interaction_se],
    "Z-statistic": [interaction_z],
    "P-value": [interaction_p],
    "Decision": [
        "Reject H0"
        if interaction_p < 0.05
        else "Fail to reject H0"
    ]
})

print("\nINTERACTION HYPOTHESIS TEST")

print(
    interaction_test.round(4).to_string(index=False)
)


# %% ANALYSIS 8B: PREDICTED PROBABILITIES BY INCOME

def weighted_quantile(values, quantiles, weights):

    values = np.asarray(values, dtype=float)
    quantiles = np.asarray(quantiles, dtype=float)
    weights = np.asarray(weights, dtype=float)

    order = np.argsort(values)

    values = values[order]
    weights = weights[order]

    cumulative = (
        np.cumsum(weights) - weights / 2
    ) / weights.sum()

    return np.interp(
        quantiles,
        cumulative,
        values
    )


income_percentiles = np.arange(
    10, 91, 5
)

income_quantiles = weighted_quantile(
    interaction_sample["log_income"],
    income_percentiles / 100,
    interaction_sample["weight"]
)

interaction_beta = np.asarray(
    interaction_model.params
)

interaction_weights = w_interaction.to_numpy(
    dtype=float
)

interaction_columns = (
    X_interaction.columns.tolist()
)

education_positions = [
    i for i, name in enumerate(interaction_columns)
    if name.startswith("education: ")
]

college_position = interaction_columns.index(
    "education: College"
)

centered_income_position = interaction_columns.index(
    "centered_log_income"
)

income_college_position = interaction_columns.index(
    "income_college"
)


# Create counterfactual design matrices
# Compare high school with college at the same income

def education_income_design(log_income, college):

    X = X_interaction.to_numpy(
        dtype=float
    ).copy()

    centered_income = (
        log_income - weighted_mean_log_income
    )

    X[:, centered_income_position] = centered_income

    X[:, education_positions] = 0

    X[:, college_position] = college

    X[:, income_college_position] = (
        centered_income * college
    )

    return X


def college_effect_at_income(beta, log_income):

    X_high_school = education_income_design(
        log_income,
        0
    )

    X_college = education_income_design(
        log_income,
        1
    )

    return (
        average_probability(
            X_college,
            beta,
            interaction_weights
        )
        - average_probability(
            X_high_school,
            beta,
            interaction_weights
        )
    )


interaction_prediction_results = []

for percentile, log_income in zip(
    income_percentiles,
    income_quantiles
):

    X_high_school = education_income_design(
        log_income,
        0
    )

    X_college = education_income_design(
        log_income,
        1
    )

    def high_school_function(beta):

        return average_probability(
            X_high_school,
            beta,
            interaction_weights
        )

    def college_function(beta):

        return average_probability(
            X_college,
            beta,
            interaction_weights
        )

    def difference_function(beta):

        return college_effect_at_income(
            beta,
            log_income
        )

    high_school_probability = high_school_function(
        interaction_beta
    )

    college_probability = college_function(
        interaction_beta
    )

    high_school_se = delta_method(
        high_school_function,
        interaction_beta,
        interaction_covariance
    )

    college_se = delta_method(
        college_function,
        interaction_beta,
        interaction_covariance
    )

    college_effect = difference_function(
        interaction_beta
    )

    effect_se = delta_method(
        difference_function,
        interaction_beta,
        interaction_covariance
    )

    interaction_prediction_results.append({
        "Income Percentile": percentile,
        "Income ($)": np.exp(log_income),

        "High School Probability (%)":
            high_school_probability * 100,

        "High School CI Lower":
            max(0, high_school_probability
                - 1.96 * high_school_se) * 100,

        "High School CI Upper":
            min(1, high_school_probability
                + 1.96 * high_school_se) * 100,

        "College Probability (%)":
            college_probability * 100,

        "College CI Lower":
            max(0, college_probability
                - 1.96 * college_se) * 100,

        "College CI Upper":
            min(1, college_probability
                + 1.96 * college_se) * 100,

        "College Effect (pp)":
            college_effect * 100,

        "Effect Robust SE (pp)":
            effect_se * 100,

        "Effect CI Lower":
            (college_effect - 1.96 * effect_se) * 100,

        "Effect CI Upper":
            (college_effect + 1.96 * effect_se) * 100
    })


interaction_predictions = pd.DataFrame(
    interaction_prediction_results
)

print("\n" + "=" * 120)
print("PREDICTED STOCK OWNERSHIP BY INCOME AND EDUCATION")
print("=" * 120)

print(
    interaction_predictions.round(3).to_string(index=False)
)


# %% ANALYSIS 8E: EXPLORATORY MIDDLE-INCOME COMPARISON

# Test whether the college effect is greater at median income
# than at the 10th and 90th income percentiles.

low_income, middle_income, high_income = weighted_quantile(
    interaction_sample["log_income"],
    [0.10, 0.50, 0.90],
    interaction_sample["weight"]
)

middle_income_results = []

for comparison, other_income in [
    ("Median vs. 10th percentile", low_income),
    ("Median vs. 90th percentile", high_income)
]:

    def middle_difference(beta):

        return (
            college_effect_at_income(
                beta,
                middle_income
            )
            - college_effect_at_income(
                beta,
                other_income
            )
        )

    difference = middle_difference(
        interaction_beta
    )

    se = delta_method(
        middle_difference,
        interaction_beta,
        interaction_covariance
    )

    z_stat = (
        difference / se
        if se > 0
        else np.nan
    )

    p_value = norm.sf(z_stat)

    middle_income_results.append({
        "Comparison": comparison,
        "Difference (pp)": difference * 100,
        "Robust SE (pp)": se * 100,
        "Z-statistic": z_stat,
        "95% CI Lower": (difference - 1.96 * se) * 100,
        "95% CI Upper": (difference + 1.96 * se) * 100,
        "One-sided P-value": p_value
    })


middle_income_effect_table = pd.DataFrame(
    middle_income_results
)

middle_income_effect_table["Adjusted P-value"] = holm_adjust(
    middle_income_effect_table["One-sided P-value"]
)

middle_income_effect_table["Decision"] = np.where(
    middle_income_effect_table["Adjusted P-value"] < 0.05,
    "Reject H0",
    "Fail to reject H0"
)

print("\n" + "=" * 110)
print("EXPLORATORY TEST: COLLEGE EFFECT AT MIDDLE INCOME")
print("=" * 110)

print(
    middle_income_effect_table.round(4).to_string(index=False)
)


# ============================================================
# ANALYSIS 9: MULTINOMIAL LOGISTIC REGRESSION
# ============================================================

# %% ANALYSIS 9A: PREPARE MULTINOMIAL DATA

# Outcomes:
# 0 = No stock
# 1 = Public stock only
# 2 = Private stock only
# 3 = Both public and private stock

stock_type_map = {
    "None": 0,
    "Public only": 1,
    "Private only": 2,
    "Both": 3
}

outcome_labels = {
    0: "No stock",
    1: "Public stock only",
    2: "Private stock only",
    3: "Both"
}

multi_variables = [
    "stock_type",
    "log_income",
    "education",
    "owns_business",
    "weight",
    "cluster_id"
]

multinomial_sample = df[
    multi_variables
].dropna().copy()


# IMPORTANT:
# Combine no formal education and grammar school
# to address separation in the multinomial model.
# This does not change the original df.

multinomial_sample["education"] = (
    multinomial_sample["education"].replace({
        "None": "Below high school",
        "Grammar school": "Below high school"
    })
)

multinomial_sample["stock_outcome"] = (
    multinomial_sample["stock_type"].map(
        stock_type_map
    )
)

multinomial_sample = multinomial_sample.dropna(
    subset=["stock_outcome"]
)

multinomial_sample = multinomial_sample[
    (multinomial_sample["weight"] > 0)
    & np.isfinite(multinomial_sample["weight"])
    & np.isfinite(multinomial_sample["log_income"])
].reset_index(drop=True)

multinomial_sample["stock_outcome"] = (
    multinomial_sample["stock_outcome"].astype(int)
)


# Outcome distribution

multinomial_distribution = multinomial_sample.groupby(
    "stock_outcome"
).agg(
    Observations=("stock_outcome", "size"),
    Weighted_Population=("weight", "sum")
).reindex(
    range(4),
    fill_value=0
)

multinomial_distribution["Weighted Percentage"] = (
    multinomial_distribution["Weighted_Population"]
    / multinomial_distribution["Weighted_Population"].sum()
    * 100
)

multinomial_distribution = (
    multinomial_distribution.rename(
        index=outcome_labels
    )
)

print("\n" + "=" * 100)
print("MULTINOMIAL STOCK OWNERSHIP DISTRIBUTION")
print("=" * 100)

print(
    multinomial_distribution.round(3).to_string()
)

print(
    "\nMultinomial observations:",
    len(multinomial_sample)
)

print(
    "Excluded observations:",
    len(df) - len(multinomial_sample)
)


# Diagnostic cross-tabulations

print("\nEDUCATION BY STOCK TYPE")

print(
    pd.crosstab(
        multinomial_sample["education"],
        multinomial_sample["stock_type"]
    ).to_string()
)

print("\nBUSINESS OWNERSHIP BY STOCK TYPE")

print(
    pd.crosstab(
        multinomial_sample["owns_business"],
        multinomial_sample["stock_type"]
    ).to_string()
)

print("\nEDUCATION AND BUSINESS OWNERSHIP BY STOCK TYPE")

print(
    pd.crosstab(
        [
            multinomial_sample["education"],
            multinomial_sample["owns_business"]
        ],
        multinomial_sample["stock_type"]
    ).to_string()
)


# %% ANALYSIS 9B: CONSTRUCT REGRESSION MATRIX

# Standardize log income for numerical stability.
# Coefficients are transformed back after estimation.

income_mean_multi = np.average(
    multinomial_sample["log_income"],
    weights=multinomial_sample["weight"]
)

income_sd_multi = np.sqrt(
    np.average(
        (
            multinomial_sample["log_income"]
            - income_mean_multi
        ) ** 2,
        weights=multinomial_sample["weight"]
    )
)

if income_sd_multi <= 0:

    raise ValueError(
        "Insufficient income variation."
    )

multinomial_sample["standardized_income"] = (
    (
        multinomial_sample["log_income"]
        - income_mean_multi
    ) / income_sd_multi
)

education_categories = sorted(
    multinomial_sample["education"].unique()
)

education_reference = "High school"

X_multi = pd.DataFrame(
    index=multinomial_sample.index
)

X_multi["const"] = 1.0

X_multi["log_income"] = (
    multinomial_sample["standardized_income"]
)

for category in education_categories:

    if category == education_reference:
        continue

    X_multi["education: " + category] = (
        multinomial_sample["education"] == category
    ).astype(float)

X_multi["owns_business"] = (
    multinomial_sample["owns_business"].astype(float)
)

y_multi = multinomial_sample[
    "stock_outcome"
].to_numpy(dtype=int)

w_multi = multinomial_sample[
    "weight"
].to_numpy(dtype=float)

clusters_multi = multinomial_sample[
    "cluster_id"
].to_numpy()

print("\nMULTINOMIAL MODEL PREDICTORS")

print(X_multi.columns.tolist())


# %% ANALYSIS 9C: WEIGHTED MULTINOMIAL LOGIT FUNCTION

def weighted_multinomial_logit(
    y,
    X,
    weights,
    clusters
):

    from scipy.optimize import minimize
    from scipy.special import logsumexp

    y = np.asarray(y, dtype=int)
    X = np.asarray(X, dtype=float)
    weights = np.asarray(weights, dtype=float)
    clusters = np.asarray(clusters)

    n, k = X.shape

    J = 4
    m = J - 1

    if np.linalg.matrix_rank(X) < k:

        raise ValueError(
            "Multinomial design matrix is rank deficient."
        )

    if len(np.unique(y)) != J:

        raise ValueError(
            "All four stock ownership outcomes are required."
        )

    # Normalize weights for numerical optimization

    weights = weights / weights.mean()

    Y = np.eye(J)[y]


    # Predicted outcome probabilities

    def probabilities(theta):

        coefficients = theta.reshape(m, k)

        linear_predictors = X @ coefficients.T

        logits = np.column_stack([
            np.zeros(n),
            linear_predictors
        ])

        log_probabilities = (
            logits
            - logsumexp(
                logits,
                axis=1,
                keepdims=True
            )
        )

        return np.exp(log_probabilities), log_probabilities


    # Negative weighted log likelihood

    def objective(theta):

        _, log_probabilities = probabilities(theta)

        return -np.sum(
            weights
            * log_probabilities[
                np.arange(n),
                y
            ]
        )


    # Analytical gradient

    def gradient(theta):

        P, _ = probabilities(theta)

        residuals = (
            P[:, 1:] - Y[:, 1:]
        )

        grad = (
            residuals * weights[:, None]
        ).T @ X

        return grad.ravel()


    # Initialize intercepts using weighted outcome shares

    weighted_shares = np.array([
        weights[y == j].sum()
        for j in range(J)
    ])

    weighted_shares = (
        weighted_shares / weighted_shares.sum()
    )

    starting_values = np.zeros((m, k))

    starting_values[:, 0] = np.log(
        weighted_shares[1:]
        / weighted_shares[0]
    )


    # Optimize multinomial likelihood

    result = minimize(
        objective,
        starting_values.ravel(),
        jac=gradient,
        method="L-BFGS-B",
        options={
            "maxiter": 15000,
            "maxfun": 100000,
            "ftol": 1e-12,
            "gtol": 1e-6,
            "maxcor": 30,
            "maxls": 50
        }
    )

    max_gradient = np.max(
        np.abs(gradient(result.x))
    )

    print("\nMultinomial optimization status:")
    print(result.message)
    print("Iterations:", result.nit)
    print("Maximum absolute gradient:", max_gradient)

    if not result.success:

        raise ValueError(
            "Multinomial model did not converge."
        )

    if max_gradient > 0.01:

        raise ValueError(
            "Multinomial gradient remains too large."
        )

    beta = result.x.reshape(m, k)

    if np.max(np.abs(beta)) > 25:

        raise ValueError(
            "Possible complete or quasi-complete separation."
        )

    P, _ = probabilities(result.x)


    # Information matrix

    information = np.zeros(
        (m * k, m * k)
    )

    for a in range(m):

        for b in range(m):

            working_weights = (
                weights
                * P[:, a + 1]
                * (
                    float(a == b)
                    - P[:, b + 1]
                )
            )

            block = (
                X.T
                @ (working_weights[:, None] * X)
            )

            information[
                a*k:(a+1)*k,
                b*k:(b+1)*k
            ] = block

    if np.linalg.matrix_rank(
        information
    ) < m * k:

        raise ValueError(
            "Multinomial information matrix is singular."
        )

    if np.linalg.cond(information) > 1e12:

        raise ValueError(
            "Multinomial information matrix is ill-conditioned."
        )

    bread = np.linalg.inv(
        information
    )


    # Individual score contributions

    individual_scores = np.concatenate(
        [
            X * (
                weights
                * (Y[:, j] - P[:, j])
            )[:, None]

            for j in range(1, J)
        ],
        axis=1
    )


    # Cluster-robust covariance

    score_df = pd.DataFrame(
        individual_scores
    )

    score_df["cluster"] = clusters

    cluster_scores = score_df.groupby(
        "cluster"
    ).sum().to_numpy()

    G = len(cluster_scores)

    if G <= m * k:

        raise ValueError(
            "Too few clusters for multinomial inference."
        )

    meat = (
        cluster_scores.T
        @ cluster_scores
    )

    correction = (
        G / (G - 1)
        * (n - 1) / (n - m * k)
    )

    covariance = (
        correction
        * bread
        @ meat
        @ bread
    )

    covariance = (
        covariance + covariance.T
    ) / 2

    return {
        "result": result,
        "coefficients": beta,
        "covariance": covariance,
        "probabilities": P,
        "clusters": G,
        "log_likelihood": -result.fun
    }


# %% ANALYSIS 9D: ESTIMATE MULTINOMIAL MODEL

multi_model = None

multinomial_table = pd.DataFrame()

multinomial_wald_table = pd.DataFrame()

try:

    multi_model = weighted_multinomial_logit(
        y_multi,
        X_multi,
        w_multi,
        clusters_multi
    )

    multi_column_names = (
        X_multi.columns.tolist()
    )

    k_multi = len(multi_column_names)

    # Transform standardized income coefficients
    # back to original log-income units

    transformation = np.eye(k_multi)

    const_position = multi_column_names.index(
        "const"
    )

    log_income_position = multi_column_names.index(
        "log_income"
    )

    transformation[
        log_income_position,
        log_income_position
    ] = 1 / income_sd_multi

    transformation[
        const_position,
        log_income_position
    ] = -income_mean_multi / income_sd_multi

    full_transformation = np.kron(
        np.eye(3),
        transformation
    )

    multi_beta = (
        full_transformation
        @ multi_model["coefficients"].ravel()
    )

    multi_covariance = (
        full_transformation
        @ multi_model["covariance"]
        @ full_transformation.T
    )

    multi_beta_matrix = multi_beta.reshape(
        3,
        k_multi
    )

    multinomial_results = []

    for outcome in range(1, 4):

        for j, variable in enumerate(multi_column_names):

            position = (
                (outcome - 1) * k_multi + j
            )

            coefficient = multi_beta[position]

            se = np.sqrt(
                max(
                    multi_covariance[position, position],
                    0
                )
            )

            z_stat = (
                coefficient / se
                if se > 0
                else np.nan
            )

            p_value = 2 * norm.sf(
                abs(z_stat)
            )

            multinomial_results.append({
                "Outcome": outcome_labels[outcome],
                "Variable": variable,
                "Coefficient": coefficient,
                "Robust SE": se,
                "Z-statistic": z_stat,
                "P-value": p_value,
                "Relative Risk Ratio": np.exp(coefficient),
                "RRR 95% CI Lower": np.exp(
                    coefficient - 1.96 * se
                ),
                "RRR 95% CI Upper": np.exp(
                    coefficient + 1.96 * se
                )
            })

    multinomial_table = pd.DataFrame(
        multinomial_results
    )

    multinomial_table["Significance"] = np.select(
        [
            multinomial_table["P-value"] < 0.01,
            multinomial_table["P-value"] < 0.05,
            multinomial_table["P-value"] < 0.10
        ],
        ["***", "**", "*"],
        default=""
    )

    print("\n" + "=" * 130)
    print("WEIGHTED MULTINOMIAL LOGISTIC REGRESSION")
    print("=" * 130)

    print(
        multinomial_table.round(4).to_string(index=False)
    )

    print("\nReference outcome: No stock")
    print("Education reference: High school")
    print("Observations:", len(multinomial_sample))
    print("Sampling clusters:", multi_model["clusters"])

except Exception as error:

    multi_model = None

    print("\nMultinomial model could not be estimated.")

    print(error)


# %% ANALYSIS 9E: CROSS-EQUATION WALD TESTS

# Hypothesis 1:
# College education has a greater positive coefficient
# for public stock than private stock.

# Hypothesis 2:
# Business ownership has a greater positive coefficient
# for private stock than public stock.

if multi_model is not None:

    multinomial_hypotheses = [
        {
            "Hypothesis":
                "College effect: Public > Private",

            "Variable":
                "education: College",

            "Positive Outcome": 1,

            "Negative Outcome": 2
        },

        {
            "Hypothesis":
                "Business effect: Private > Public",

            "Variable":
                "owns_business",

            "Positive Outcome": 2,

            "Negative Outcome": 1
        }
    ]

    multinomial_wald_results = []

    for hypothesis in multinomial_hypotheses:

        variable_position = multi_column_names.index(
            hypothesis["Variable"]
        )

        positive_position = (
            (hypothesis["Positive Outcome"] - 1)
            * k_multi
            + variable_position
        )

        negative_position = (
            (hypothesis["Negative Outcome"] - 1)
            * k_multi
            + variable_position
        )

        contrast = np.zeros(
            len(multi_beta)
        )

        contrast[positive_position] = 1
        contrast[negative_position] = -1

        difference = float(
            contrast @ multi_beta
        )

        variance = float(
            contrast
            @ multi_covariance
            @ contrast
        )

        se = np.sqrt(
            max(variance, 0)
        )

        z_stat = (
            difference / se
            if se > 0
            else np.nan
        )

        p_one_sided = norm.sf(
            z_stat
        )

        p_two_sided = 2 * norm.sf(
            abs(z_stat)
        )

        multinomial_wald_results.append({
            "Hypothesis": hypothesis["Hypothesis"],
            "Coefficient Difference": difference,
            "Robust SE": se,
            "Z-statistic": z_stat,
            "95% CI Lower": difference - 1.96 * se,
            "95% CI Upper": difference + 1.96 * se,
            "One-sided P-value": p_one_sided,
            "Two-sided P-value": p_two_sided
        })

    multinomial_wald_table = pd.DataFrame(
        multinomial_wald_results
    )

    multinomial_wald_table["Adjusted P-value"] = holm_adjust(
        multinomial_wald_table["One-sided P-value"]
    )

    multinomial_wald_table["Decision"] = np.where(
        multinomial_wald_table["Adjusted P-value"] < 0.05,
        "Reject H0",
        "Fail to reject H0"
    )

    print("\n" + "=" * 120)
    print("MULTINOMIAL CROSS-EQUATION WALD TESTS")
    print("=" * 120)

    print(
        multinomial_wald_table.round(4).to_string(index=False)
    )

else:

    print(
        "\nMultinomial Wald tests skipped "
        "because the model could not be estimated."
    )


# ============================================================
# END OF PART 3
# ============================================================

print("\nAnalyses 6-9 completed.")

# ============================================================
# PART 4: STOCKS COMPARED WITH SAFE FINANCIAL ASSETS
# ANALYSES 10-12
# ============================================================

from statsmodels.stats.multitest import multipletests
from scipy.stats import t as student_t


# %% ANALYSIS 10A: PREPARE STACKED DATA

asset_columns = {
    "Stock": "own_stock",
    "War bonds": "has_war_bonds",
    "Savings account": "has_savings_account",
    "Checking account": "has_checking_account",
    "Life insurance": "has_life_insurance"
}

safe_asset_names = [
    "War bonds",
    "Savings account",
    "Checking account",
    "Life insurance"
]

stack_variables = [
    "education",
    "log_income",
    "weight",
    "cluster_id"
] + list(asset_columns.values())

# Common complete-case sample

stack_sample = df[stack_variables].dropna().copy()

stack_sample = stack_sample[
    (stack_sample["weight"] > 0)
    & np.isfinite(stack_sample["log_income"])
    & np.isfinite(stack_sample["weight"])
].copy()

# Unique spending-unit identifier

stack_sample["spending_unit_id"] = np.arange(
    len(stack_sample)
)

# College versus non-college education

stack_sample["college"] = (
    stack_sample["education"] == "College"
).astype(int)

# Center log income around its weighted mean

stack_income_mean = np.average(
    stack_sample["log_income"],
    weights=stack_sample["weight"]
)

stack_sample["centered_income"] = (
    stack_sample["log_income"]
    - stack_income_mean
)

# Create one observation per spending unit per asset

stacked_parts = []

for asset_name, asset_column in asset_columns.items():

    asset_part = stack_sample[
        [
            "spending_unit_id",
            "cluster_id",
            "weight",
            "college",
            "centered_income"
        ]
    ].copy()

    asset_part["asset"] = asset_name

    asset_part["holds_asset"] = (
        stack_sample[asset_column].astype(float)
    )

    stacked_parts.append(asset_part)

stacked_data = pd.concat(
    stacked_parts,
    ignore_index=True
)

print("\n" + "=" * 90)
print("ANALYSIS 10: STACKED ASSET OWNERSHIP DATA")
print("=" * 90)

print(
    "Number of spending units:",
    stack_sample["spending_unit_id"].nunique()
)

print(
    "Number of stacked observations:",
    len(stacked_data)
)

print(
    "Number of sampling clusters:",
    stacked_data["cluster_id"].nunique()
)

print("\nObservations by asset:")

print(
    stacked_data["asset"].value_counts()
)

# Verify that spending units are nested within sample points

cluster_check = (
    stacked_data.groupby("spending_unit_id")
    ["cluster_id"].nunique()
)

if cluster_check.max() > 1:

    raise ValueError(
        "Spending units are not nested within sample points."
    )


# %% ANALYSIS 10B: CONSTRUCT INTERACTION MODEL

# Stock ownership is the reference asset.
# Include asset-specific college and income interactions.

X_stack = pd.DataFrame(
    index=stacked_data.index
)

X_stack["const"] = 1.0

X_stack["college"] = (
    stacked_data["college"].astype(float)
)

X_stack["centered_income"] = (
    stacked_data["centered_income"]
)

for asset_name in safe_asset_names:

    dummy = (
        stacked_data["asset"] == asset_name
    ).astype(float)

    X_stack["Asset: " + asset_name] = dummy

    X_stack["College x " + asset_name] = (
        dummy * stacked_data["college"]
    )

    X_stack["Income x " + asset_name] = (
        dummy * stacked_data["centered_income"]
    )

y_stack = stacked_data["holds_asset"]

w_stack = stacked_data["weight"]

clusters_stack = stacked_data["cluster_id"]

# Weighted logistic regression
# Cluster at the geographic sample-point level

stack_model, stack_covariance, stack_clusters = (
    weighted_logit_cluster(
        y_stack,
        X_stack,
        w_stack,
        clusters_stack
    )
)

stack_beta = np.asarray(
    stack_model.params
)

stack_se = np.sqrt(
    np.maximum(
        np.diag(stack_covariance),
        0
    )
)

stack_z = np.divide(
    stack_beta,
    stack_se,
    out=np.full_like(stack_beta, np.nan),
    where=stack_se > 0
)

stack_p = 2 * norm.sf(
    np.abs(stack_z)
)

# Regression results table

stack_regression_table = pd.DataFrame({
    "Variable": X_stack.columns,
    "Coefficient": stack_beta,
    "Robust SE": stack_se,
    "Z-statistic": stack_z,
    "P-value": stack_p,
    "Odds Ratio": np.exp(stack_beta),
    "OR 95% CI Lower": np.exp(
        stack_beta - 1.96 * stack_se
    ),
    "OR 95% CI Upper": np.exp(
        stack_beta + 1.96 * stack_se
    )
})

print("\n" + "=" * 110)
print("STACKED WEIGHTED LOGISTIC REGRESSION")
print("=" * 110)

print("Reference asset: Stock")
print("Education comparison: College vs non-college")
print("Sampling clusters:", stack_clusters)

print(
    stack_regression_table.round(4).to_string(
        index=False
    )
)


# %% ANALYSIS 10C: JOINT WALD TEST

# H0: College education has the same log-odds effect
# across all financial assets.
#
# H1: At least one asset has a different college effect.

college_positions = [
    X_stack.columns.get_loc(
        "College x " + asset_name
    )
    for asset_name in safe_asset_names
]

college_interaction_beta = (
    stack_beta[college_positions]
)

college_interaction_cov = (
    stack_covariance[
        np.ix_(
            college_positions,
            college_positions
        )
    ]
)

joint_df = len(college_positions)

if np.linalg.matrix_rank(
    college_interaction_cov
) == joint_df:

    joint_wald = (
        college_interaction_beta.T
        @ np.linalg.solve(
            college_interaction_cov,
            college_interaction_beta
        )
    )

    joint_p = chi2.sf(
        joint_wald,
        joint_df
    )

else:

    joint_wald = np.nan
    joint_p = np.nan

print("\n" + "=" * 90)
print("JOINT WALD TEST: ASSET x COLLEGE INTERACTIONS")
print("=" * 90)

print("Null hypothesis: All interactions equal zero")

print(
    "Wald chi-square:",
    round(joint_wald, 4)
)

print(
    "Degrees of freedom:",
    joint_df
)

print(
    "P-value:",
    round(joint_p, 6)
)

if not np.isfinite(joint_p):

    print("Joint test could not be estimated.")

elif joint_p < 0.05:

    print("Decision: Reject H0")

else:

    print("Decision: Fail to reject H0")


# %% ANALYSIS 10D: PAIRWISE HYPOTHESIS TESTS

# Compare the college coefficient for stocks
# against the college coefficient for each safe asset.

# H0: College effect on stocks <= college effect on safe asset
# H1: College effect on stocks > college effect on safe asset

stack_pairwise_results = []

for asset_name in safe_asset_names:

    position = X_stack.columns.get_loc(
        "College x " + asset_name
    )

    # Stock coefficient minus safe asset coefficient

    difference = -stack_beta[position]

    se = stack_se[position]

    z_stat = (
        difference / se
        if se > 0
        else np.nan
    )

    p_one_sided = norm.sf(
        z_stat
    )

    p_two_sided = 2 * norm.sf(
        abs(z_stat)
    )

    stack_pairwise_results.append({
        "Comparison": "Stock vs " + asset_name,
        "College Effect Difference": difference,
        "Robust SE": se,
        "Z-statistic": z_stat,
        "One-sided P-value": p_one_sided,
        "Two-sided P-value": p_two_sided,
        "95% CI Lower": difference - 1.96 * se,
        "95% CI Upper": difference + 1.96 * se
    })

stack_pairwise_table = pd.DataFrame(
    stack_pairwise_results
)

# Holm adjustment for multiple comparisons

valid = stack_pairwise_table[
    "One-sided P-value"
].notna()

stack_pairwise_table[
    "Adjusted P-value"
] = np.nan

if valid.any():

    stack_pairwise_table.loc[
        valid,
        "Adjusted P-value"
    ] = multipletests(
        stack_pairwise_table.loc[
            valid,
            "One-sided P-value"
        ],
        method="holm"
    )[1]

stack_pairwise_table["Decision"] = np.select(
    [
        ~valid,
        stack_pairwise_table[
            "Adjusted P-value"
        ] < 0.05
    ],
    [
        "Not estimated",
        "Reject H0"
    ],
    default="Fail to reject H0"
)

print("\n" + "=" * 110)
print("PAIRWISE TESTS: COLLEGE EFFECT ON STOCKS VS SAFE ASSETS")
print("=" * 110)

print(
    stack_pairwise_table.round(4).to_string(
        index=False
    )
)


# %% ANALYSIS 10E: AVERAGE MARGINAL EFFECTS

# Calculate the average difference in predicted ownership
# probability between college and non-college spending units.

def asset_college_effect(beta, asset_name):

    base = pd.DataFrame(
        0.0,
        index=stack_sample.index,
        columns=X_stack.columns
    )

    base["const"] = 1.0

    base["centered_income"] = (
        stack_sample["centered_income"]
    )

    # Set asset-specific indicators

    if asset_name != "Stock":

        base["Asset: " + asset_name] = 1.0

        base["Income x " + asset_name] = (
            stack_sample["centered_income"]
        )

    # Non-college counterfactual

    X_noncollege = base.copy()

    X_noncollege["college"] = 0.0

    # College counterfactual

    X_college = base.copy()

    X_college["college"] = 1.0

    if asset_name != "Stock":

        X_college[
            "College x " + asset_name
        ] = 1.0

    # Predicted probabilities

    p_noncollege = expit(
        X_noncollege.to_numpy() @ beta
    )

    p_college = expit(
        X_college.to_numpy() @ beta
    )

    # Survey-weighted average probability difference

    effect = np.average(
        p_college - p_noncollege,
        weights=stack_sample["weight"]
    )

    return effect


# Numerical delta method
# Retain this function for later analyses.

def asset_effect_delta(function, beta, covariance):

    beta = np.asarray(
        beta,
        dtype=float
    )

    gradient = np.zeros(
        len(beta)
    )

    for j in range(len(beta)):

        step = 1e-5 * max(
            1,
            abs(beta[j])
        )

        beta_plus = beta.copy()
        beta_minus = beta.copy()

        beta_plus[j] += step
        beta_minus[j] -= step

        gradient[j] = (
            function(beta_plus)
            - function(beta_minus)
        ) / (2 * step)

    variance = float(
        gradient.T
        @ covariance
        @ gradient
    )

    return np.sqrt(
        max(variance, 0)
    )


# Calculate marginal effects for each asset

asset_ame_results = []

for asset_name in asset_columns.keys():

    def effect_function(beta):

        return asset_college_effect(
            beta,
            asset_name
        )

    effect = effect_function(
        stack_beta
    )

    se = asset_effect_delta(
        effect_function,
        stack_beta,
        stack_covariance
    )

    z_stat = (
        effect / se
        if se > 0
        else np.nan
    )

    p_value = 2 * norm.sf(
        abs(z_stat)
    )

    asset_ame_results.append({
        "Asset": asset_name,
        "College Effect (pp)": effect * 100,
        "Robust SE (pp)": se * 100,
        "95% CI Lower": (
            effect - 1.96 * se
        ) * 100,
        "95% CI Upper": (
            effect + 1.96 * se
        ) * 100,
        "P-value": p_value
    })

asset_ame_table = pd.DataFrame(
    asset_ame_results
)

print("\n" + "=" * 110)
print("AVERAGE MARGINAL EFFECT OF COLLEGE EDUCATION BY ASSET")
print("=" * 110)

print(
    asset_ame_table.round(4).to_string(
        index=False
    )
)

print(
    "\nEffects are measured in percentage points."
)

print(
    "Comparison: College vs non-college education."
)

print(
    "All effects are adjusted for income."
)


# %% ANALYSIS 10F: COMPARE MARGINAL EFFECTS DIRECTLY

# Compare the college effect on stock ownership probability
# with the college effect on each safe asset.

asset_ame_comparison_results = []

for asset_name in safe_asset_names:

    def difference_function(beta):

        return (
            asset_college_effect(
                beta,
                "Stock"
            )
            - asset_college_effect(
                beta,
                asset_name
            )
        )

    difference = difference_function(
        stack_beta
    )

    se = asset_effect_delta(
        difference_function,
        stack_beta,
        stack_covariance
    )

    z_stat = (
        difference / se
        if se > 0
        else np.nan
    )

    p_one_sided = norm.sf(
        z_stat
    )

    asset_ame_comparison_results.append({
        "Comparison": "Stock vs " + asset_name,
        "Difference (pp)": difference * 100,
        "Robust SE (pp)": se * 100,
        "Z-statistic": z_stat,
        "95% CI Lower": (
            difference - 1.96 * se
        ) * 100,
        "95% CI Upper": (
            difference + 1.96 * se
        ) * 100,
        "One-sided P-value": p_one_sided
    })

asset_ame_comparison_table = pd.DataFrame(
    asset_ame_comparison_results
)

# Holm correction

valid = asset_ame_comparison_table[
    "One-sided P-value"
].notna()

asset_ame_comparison_table[
    "Adjusted P-value"
] = np.nan

if valid.any():

    asset_ame_comparison_table.loc[
        valid,
        "Adjusted P-value"
    ] = multipletests(
        asset_ame_comparison_table.loc[
            valid,
            "One-sided P-value"
        ],
        method="holm"
    )[1]

asset_ame_comparison_table["Decision"] = np.select(
    [
        ~valid,
        asset_ame_comparison_table[
            "Adjusted P-value"
        ] < 0.05
    ],
    [
        "Not estimated",
        "Reject H0"
    ],
    default="Fail to reject H0"
)

print("\n" + "=" * 120)
print("PAIRWISE COMPARISONS OF COLLEGE MARGINAL EFFECTS")
print("=" * 120)

print(
    asset_ame_comparison_table.round(4).to_string(
        index=False
    )
)


# ============================================================
# ANALYSIS 11: WAR BONDS AND STOCK OWNERSHIP
# ============================================================

# %% ANALYSIS 11A: PREPARE REGRESSION SAMPLE

# Examine whether war bond ownership is positively
# or negatively associated with stock ownership
# after controlling for socioeconomic characteristics.

bond_model_variables = [
    "own_stock",
    "has_war_bonds",
    "log_income",
    "education",
    "age_group",
    "occupation_group",
    "south",
    "place_size",
    "owns_business",
    "weight",
    "cluster_id"
]

bond_sample = df[
    bond_model_variables
].dropna().copy()

bond_sample = bond_sample[
    (bond_sample["weight"] > 0)
    & np.isfinite(bond_sample["weight"])
    & np.isfinite(bond_sample["log_income"])
].reset_index(drop=True)

print("\n" + "=" * 100)
print("ANALYSIS 11: WAR BONDS AND STOCK OWNERSHIP")
print("=" * 100)

print(
    "Regression observations:",
    len(bond_sample)
)

print(
    "Sampling clusters:",
    bond_sample["cluster_id"].nunique()
)

print(
    "Stockholders:",
    int(bond_sample["own_stock"].sum())
)

print(
    "War bond owners:",
    int(bond_sample["has_war_bonds"].sum())
)

# Weighted cross-tabulation

bond_crosstab = pd.crosstab(
    bond_sample["has_war_bonds"],
    bond_sample["own_stock"],
    values=bond_sample["weight"],
    aggfunc="sum",
    normalize="index"
) * 100

bond_crosstab = bond_crosstab.rename(
    index={
        0: "No war bonds",
        1: "Owns war bonds"
    },
    columns={
        0: "No stock (%)",
        1: "Owns stock (%)"
    }
)

print("\nWEIGHTED STOCK OWNERSHIP BY WAR BOND OWNERSHIP")

print(
    bond_crosstab.round(3).to_string()
)


# %% ANALYSIS 11B: ESTIMATE WEIGHTED LOGIT

bond_predictors = [
    "has_war_bonds",
    "log_income",
    "education",
    "age_group",
    "occupation_group",
    "south",
    "place_size",
    "owns_business"
]

X_bond = make_design(
    bond_sample,
    bond_predictors
)

y_bond = bond_sample["own_stock"]

w_bond = bond_sample["weight"]

clusters_bond = bond_sample["cluster_id"]

bond_model, bond_covariance, bond_clusters = (
    weighted_logit_cluster(
        y_bond,
        X_bond,
        w_bond,
        clusters_bond
    )
)

bond_beta = np.asarray(
    bond_model.params
)

bond_se = np.sqrt(
    np.maximum(
        np.diag(bond_covariance),
        0
    )
)

bond_z = np.divide(
    bond_beta,
    bond_se,
    out=np.full_like(bond_beta, np.nan),
    where=bond_se > 0
)

bond_p = 2 * norm.sf(
    np.abs(bond_z)
)

bond_regression_table = pd.DataFrame({
    "Variable": X_bond.columns,
    "Coefficient": bond_beta,
    "Robust SE": bond_se,
    "Z-statistic": bond_z,
    "P-value": bond_p,
    "Odds Ratio": np.exp(bond_beta),
    "OR 95% CI Lower": np.exp(
        bond_beta - 1.96 * bond_se
    ),
    "OR 95% CI Upper": np.exp(
        bond_beta + 1.96 * bond_se
    )
})

print("\n" + "=" * 120)
print("WEIGHTED LOGIT: STOCK OWNERSHIP AND WAR BONDS")
print("=" * 120)

print(
    bond_regression_table.round(4).to_string(
        index=False
    )
)


# %% ANALYSIS 11C: HYPOTHESIS TEST

# H0: War bond ownership has no conditional association
# with stock ownership.
#
# H1: War bond ownership has a nonzero conditional association
# with stock ownership.

bond_position = X_bond.columns.get_loc(
    "has_war_bonds"
)

bond_coefficient = bond_beta[
    bond_position
]

bond_standard_error = bond_se[
    bond_position
]

bond_z_stat = (
    bond_coefficient / bond_standard_error
    if bond_standard_error > 0
    else np.nan
)

bond_p_value = 2 * norm.sf(
    abs(bond_z_stat)
)

bond_odds_ratio = np.exp(
    bond_coefficient
)

bond_hypothesis_table = pd.DataFrame({
    "Variable": ["War bond ownership"],
    "Coefficient": [bond_coefficient],
    "Robust SE": [bond_standard_error],
    "Z-statistic": [bond_z_stat],
    "P-value": [bond_p_value],
    "Odds Ratio": [bond_odds_ratio],
    "OR 95% CI Lower": [
        np.exp(
            bond_coefficient
            - 1.96 * bond_standard_error
        )
    ],
    "OR 95% CI Upper": [
        np.exp(
            bond_coefficient
            + 1.96 * bond_standard_error
        )
    ],
    "Decision": [
        "Reject H0"
        if bond_p_value < 0.05
        else "Fail to reject H0"
    ]
})

print("\n" + "=" * 100)
print("HYPOTHESIS TEST: WAR BOND OWNERSHIP")
print("=" * 100)

print(
    bond_hypothesis_table.round(4).to_string(
        index=False
    )
)

if bond_p_value < 0.05:

    if bond_coefficient > 0:

        print(
            "\nWar bond ownership is positively associated "
            "with stock ownership after adjustment."
        )

        print(
            "This is consistent with complementary "
            "asset ownership."
        )

    else:

        print(
            "\nWar bond ownership is negatively associated "
            "with stock ownership after adjustment."
        )

        print(
            "This is consistent with possible substitution "
            "between the two assets."
        )

else:

    print(
        "\nNo statistically significant conditional "
        "association was detected."
    )

print(
    "\nThe regression identifies an association, "
    "not a causal relationship."
)


# %% ANALYSIS 11D: AVERAGE MARGINAL EFFECT OF BOND OWNERSHIP

# Compare predicted stock ownership when every spending unit
# is assigned no war bonds versus ownership of war bonds.

X_no_bonds = X_bond.copy()

X_has_bonds = X_bond.copy()

X_no_bonds["has_war_bonds"] = 0.0

X_has_bonds["has_war_bonds"] = 1.0


def bond_probability_difference(beta):

    p_no_bonds = expit(
        X_no_bonds.to_numpy(dtype=float) @ beta
    )

    p_has_bonds = expit(
        X_has_bonds.to_numpy(dtype=float) @ beta
    )

    return np.average(
        p_has_bonds - p_no_bonds,
        weights=w_bond
    )


bond_ame = bond_probability_difference(
    bond_beta
)

bond_ame_se = asset_effect_delta(
    bond_probability_difference,
    bond_beta,
    bond_covariance
)

bond_ame_z = (
    bond_ame / bond_ame_se
    if bond_ame_se > 0
    else np.nan
)

bond_ame_table = pd.DataFrame({
    "Variable": ["War bond ownership"],
    "AME (pp)": [bond_ame * 100],
    "Robust SE (pp)": [bond_ame_se * 100],
    "95% CI Lower": [
        (bond_ame - 1.96 * bond_ame_se) * 100
    ],
    "95% CI Upper": [
        (bond_ame + 1.96 * bond_ame_se) * 100
    ],
    "P-value": [
        2 * norm.sf(abs(bond_ame_z))
    ]
})

print("\n" + "=" * 100)
print("AVERAGE MARGINAL EFFECT OF WAR BOND OWNERSHIP")
print("=" * 100)

print(
    bond_ame_table.round(4).to_string(
        index=False
    )
)


# %% ANALYSIS 11E: ADJUSTED PREDICTED PROBABILITIES

bond_probability_results = []

for label, design in [
    ("No war bonds", X_no_bonds),
    ("Owns war bonds", X_has_bonds)
]:

    def probability_function(beta):

        probabilities = expit(
            design.to_numpy(dtype=float) @ beta
        )

        return np.average(
            probabilities,
            weights=w_bond
        )

    probability = probability_function(
        bond_beta
    )

    se = asset_effect_delta(
        probability_function,
        bond_beta,
        bond_covariance
    )

    bond_probability_results.append({
        "War Bond Ownership": label,
        "Predicted Stock Ownership (%)":
            probability * 100,
        "Robust SE (%)": se * 100,
        "95% CI Lower": max(
            0,
            probability - 1.96 * se
        ) * 100,
        "95% CI Upper": min(
            1,
            probability + 1.96 * se
        ) * 100
    })

bond_probability_table = pd.DataFrame(
    bond_probability_results
)

print("\n" + "=" * 110)
print("ADJUSTED STOCK OWNERSHIP PROBABILITIES BY BOND OWNERSHIP")
print("=" * 110)

print(
    bond_probability_table.round(4).to_string(
        index=False
    )
)


# ============================================================
# ANALYSIS 12: FINANCIAL PORTFOLIO ALLOCATION
# ============================================================

# %% ANALYSIS 12A: CONSTRUCT APPROXIMATE PORTFOLIO SHARE

# Estimate public stock values using bracket midpoints.
#
# The highest stock value bracket is open-ended.
# $150,000 is an analytical assumption.

stock_midpoints = {
    "Under 500": 250,
    "500-999": 750,
    "1,000-4,999": 3000,
    "5,000-24,999": 15000,
    "25,000-99,999": 62500,
    "100,000+": 150000
}

portfolio_sample = df[
    [
        "own_public_stock",
        "stock_value_bracket",
        "liquid_assets",
        "income_1949",
        "income_percentile",
        "log_income",
        "weight",
        "cluster_id"
    ]
].copy()

# Estimate public stock value

portfolio_sample["stock_value_approx"] = (
    portfolio_sample["stock_value_bracket"]
    .map(stock_midpoints)
)

# Non-owners of public stock receive zero

portfolio_sample.loc[
    portfolio_sample["own_public_stock"] == 0,
    "stock_value_approx"
] = 0.0

# Unknown ownership remains missing

portfolio_sample.loc[
    portfolio_sample["own_public_stock"].isna(),
    "stock_value_approx"
] = np.nan

# Approximate financial assets

portfolio_sample["financial_assets_approx"] = (
    portfolio_sample["stock_value_approx"]
    + portfolio_sample["liquid_assets"]
)

# Exclude missing analytical variables

portfolio_sample = portfolio_sample.dropna(
    subset=[
        "own_public_stock",
        "stock_value_approx",
        "liquid_assets",
        "financial_assets_approx",
        "income_percentile",
        "log_income",
        "weight",
        "cluster_id"
    ]
).copy()

# Exclude observations with invalid or zero denominators

portfolio_sample = portfolio_sample[
    (portfolio_sample["financial_assets_approx"] > 0)
    & (portfolio_sample["liquid_assets"] >= 0)
    & (portfolio_sample["stock_value_approx"] >= 0)
    & (portfolio_sample["weight"] > 0)
    & np.isfinite(portfolio_sample["weight"])
    & np.isfinite(portfolio_sample["log_income"])
].reset_index(drop=True)

# Share of approximate financial assets in public stock

portfolio_sample["stock_share_approx"] = (
    portfolio_sample["stock_value_approx"]
    / portfolio_sample["financial_assets_approx"]
)

portfolio_sample["stock_share_pct"] = (
    portfolio_sample["stock_share_approx"] * 100
)

# Validate portfolio shares

assert portfolio_sample[
    "stock_share_approx"
].between(0, 1).all()

print("\n" + "=" * 100)
print("ANALYSIS 12: APPROXIMATE FINANCIAL PORTFOLIO ALLOCATION")
print("=" * 100)

print(
    "Total spending units:",
    len(df)
)

print(
    "Valid portfolio observations:",
    len(portfolio_sample)
)

print(
    "Excluded observations:",
    len(df) - len(portfolio_sample)
)

print(
    "Public stockholders in portfolio sample:",
    int(portfolio_sample["own_public_stock"].sum())
)

print(
    "Sampling clusters:",
    portfolio_sample["cluster_id"].nunique()
)

# Overall weighted average stock share

overall_portfolio_share = np.average(
    portfolio_sample["stock_share_pct"],
    weights=portfolio_sample["weight"]
)

# Aggregate stock share:
# Ratio of weighted stock values to weighted financial assets

overall_aggregate_share = (
    np.sum(
        portfolio_sample["stock_value_approx"]
        * portfolio_sample["weight"]
    )
    / np.sum(
        portfolio_sample["financial_assets_approx"]
        * portfolio_sample["weight"]
    )
    * 100
)

print(
    "\nWeighted mean public stock share (%):",
    round(overall_portfolio_share, 4)
)

print(
    "Aggregate public stock share (%):",
    round(overall_aggregate_share, 4)
)

print(
    "\nPortfolio denominator includes liquid assets "
    "and estimated public stock holdings."
)


# %% ANALYSIS 12B: CREATE INCOME QUINTILES

# Use weighted income percentiles calculated during cleaning.

portfolio_sample["Income Group"] = pd.cut(
    portfolio_sample["income_percentile"],
    bins=[0, 20, 40, 60, 80, 100],
    labels=[
        "Bottom 20%",
        "20-40%",
        "40-60%",
        "60-80%",
        "Top 20%"
    ],
    include_lowest=True
)

income_group_order = [
    "Bottom 20%",
    "20-40%",
    "40-60%",
    "60-80%",
    "Top 20%"
]

print("\nPORTFOLIO SAMPLE BY INCOME QUINTILE")

print(
    portfolio_sample["Income Group"]
    .value_counts()
    .reindex(income_group_order)
    .to_string()
)


# %% ANALYSIS 12C: WEIGHTED DESCRIPTIVE STATISTICS

portfolio_group_results = []

for group in income_group_order:

    subset = portfolio_sample[
        portfolio_sample["Income Group"] == group
    ].copy()

    if len(subset) == 0:

        continue

    # Weighted mean public stock value

    mean_stock_value = np.average(
        subset["stock_value_approx"],
        weights=subset["weight"]
    )

    # Weighted mean liquid assets

    mean_liquid_assets = np.average(
        subset["liquid_assets"],
        weights=subset["weight"]
    )

    # Weighted mean of individual portfolio shares

    mean_stock_share = np.average(
        subset["stock_share_pct"],
        weights=subset["weight"]
    )

    # Aggregate stock share within income group

    aggregate_stock_share = (
        np.sum(
            subset["stock_value_approx"]
            * subset["weight"]
        )
        / np.sum(
            subset["financial_assets_approx"]
            * subset["weight"]
        )
        * 100
    )

    # Portfolio share among public stockholders only

    stockholders = subset[
        subset["own_public_stock"] == 1
    ].copy()

    if len(stockholders) > 0:

        stockholder_share = np.average(
            stockholders["stock_share_pct"],
            weights=stockholders["weight"]
        )

    else:

        stockholder_share = np.nan

    # Cluster-robust standard error for weighted mean share

    subset["weighted_residual"] = (
        subset["weight"]
        * (
            subset["stock_share_pct"]
            - mean_stock_share
        )
    )

    cluster_scores = subset.groupby(
        "cluster_id"
    )["weighted_residual"].sum()

    G = len(cluster_scores)

    if G > 1:

        variance = (
            G / (G - 1)
            * np.sum(cluster_scores ** 2)
            / subset["weight"].sum() ** 2
        )

        se = np.sqrt(variance)

    else:

        se = np.nan

    lower = (
        max(0, mean_stock_share - 1.96 * se)
        if np.isfinite(se)
        else np.nan
    )

    upper = (
        min(100, mean_stock_share + 1.96 * se)
        if np.isfinite(se)
        else np.nan
    )

    portfolio_group_results.append({
        "Income Group": group,
        "Observations": len(subset),
        "Weighted Population": subset["weight"].sum(),
        "Mean Public Stock Value ($)": mean_stock_value,
        "Mean Liquid Assets ($)": mean_liquid_assets,
        "Mean Stock Share (%)": mean_stock_share,
        "Aggregate Stock Share (%)": aggregate_stock_share,
        "Stockholders Only Share (%)": stockholder_share,
        "Robust SE (%)": se,
        "95% CI Lower": lower,
        "95% CI Upper": upper
    })

portfolio_group_table = pd.DataFrame(
    portfolio_group_results
)

print("\n" + "=" * 130)
print("WEIGHTED FINANCIAL PORTFOLIO ALLOCATION BY INCOME GROUP")
print("=" * 130)

print(
    portfolio_group_table.round(3).to_string(
        index=False
    )
)


# %% ANALYSIS 12D: WEIGHTED LINEAR REGRESSION

# Dependent variable:
# Percentage of approximate financial assets held in public stock.
#
# Independent variable:
# Log annual income.

X_portfolio = sm.add_constant(
    portfolio_sample[["log_income"]],
    has_constant="add"
)

y_portfolio = portfolio_sample[
    "stock_share_pct"
]

w_portfolio = portfolio_sample[
    "weight"
]

clusters_portfolio = portfolio_sample[
    "cluster_id"
]

# Weighted least squares with cluster-robust standard errors

portfolio_model = sm.WLS(
    y_portfolio,
    X_portfolio,
    weights=w_portfolio
).fit(
    cov_type="cluster",
    cov_kwds={
        "groups": clusters_portfolio,
        "use_correction": True
    },
    use_t=True
)

print("\n" + "=" * 110)
print("WEIGHTED LINEAR REGRESSION: STOCK PORTFOLIO SHARE AND INCOME")
print("=" * 110)

print(
    portfolio_model.summary()
)


# %% ANALYSIS 12E: FORMAL HYPOTHESIS TEST

# H0: Income has no positive association with stock share.
#
# H1: Higher income is associated with a larger stock share.

portfolio_coefficient = portfolio_model.params[
    "log_income"
]

portfolio_se = portfolio_model.bse[
    "log_income"
]

portfolio_t = (
    portfolio_coefficient / portfolio_se
    if portfolio_se > 0
    else np.nan
)

portfolio_clusters = (
    clusters_portfolio.nunique()
)

portfolio_df = portfolio_clusters - 1

# One-sided test using cluster degrees of freedom

portfolio_p_one_sided = student_t.sf(
    portfolio_t,
    df=portfolio_df
)

portfolio_p_two_sided = 2 * student_t.sf(
    abs(portfolio_t),
    df=portfolio_df
)

critical_value = student_t.ppf(
    0.975,
    df=portfolio_df
)

portfolio_lower = (
    portfolio_coefficient
    - critical_value * portfolio_se
)

portfolio_upper = (
    portfolio_coefficient
    + critical_value * portfolio_se
)

portfolio_hypothesis_table = pd.DataFrame({
    "Hypothesis": [
        "Higher income predicts a larger public stock share"
    ],
    "Coefficient": [
        portfolio_coefficient
    ],
    "Robust SE": [
        portfolio_se
    ],
    "T-statistic": [
        portfolio_t
    ],
    "One-sided P-value": [
        portfolio_p_one_sided
    ],
    "Two-sided P-value": [
        portfolio_p_two_sided
    ],
    "95% CI Lower": [
        portfolio_lower
    ],
    "95% CI Upper": [
        portfolio_upper
    ],
    "R-squared": [
        portfolio_model.rsquared
    ],
    "Decision": [
        "Reject H0"
        if portfolio_p_one_sided < 0.05
        else "Fail to reject H0"
    ]
})

print("\n" + "=" * 120)
print("HYPOTHESIS TEST: INCOME AND PUBLIC STOCK PORTFOLIO SHARE")
print("=" * 120)

print(
    portfolio_hypothesis_table.round(4).to_string(
        index=False
    )
)

# Interpret coefficient in terms of doubling income

portfolio_doubling_effect = (
    portfolio_coefficient * np.log(2)
)

portfolio_doubling_se = (
    portfolio_se * np.log(2)
)

portfolio_doubling_lower = (
    portfolio_doubling_effect
    - critical_value * portfolio_doubling_se
)

portfolio_doubling_upper = (
    portfolio_doubling_effect
    + critical_value * portfolio_doubling_se
)

print(
    "\nEstimated percentage-point change in stock share "
    "associated with doubling income:",
    round(portfolio_doubling_effect, 4)
)

print(
    "95% confidence interval:",
    round(portfolio_doubling_lower, 4),
    "to",
    round(portfolio_doubling_upper, 4)
)

print(
    "Weighted R-squared:",
    round(portfolio_model.rsquared, 4)
)


# %% ANALYSIS 12F: REGRESSION AMONG STOCKHOLDERS ONLY

# Distinguish overall portfolio allocation
# from allocation among existing public stockholders.

portfolio_owners = portfolio_sample[
    portfolio_sample["own_public_stock"] == 1
].copy()

print("\n" + "=" * 110)
print("PORTFOLIO ALLOCATION AMONG PUBLIC STOCKHOLDERS ONLY")
print("=" * 110)

print(
    "Public stockholders:",
    len(portfolio_owners)
)

print(
    "Sampling clusters:",
    portfolio_owners["cluster_id"].nunique()
)

portfolio_owner_model = None

portfolio_model_comparison = pd.DataFrame()

if (
    len(portfolio_owners) > 2
    and portfolio_owners["cluster_id"].nunique() > 2
    and portfolio_owners["log_income"].nunique() > 1
):

    X_portfolio_owners = sm.add_constant(
        portfolio_owners[["log_income"]],
        has_constant="add"
    )

    y_portfolio_owners = portfolio_owners[
        "stock_share_pct"
    ]

    w_portfolio_owners = portfolio_owners[
        "weight"
    ]

    clusters_portfolio_owners = portfolio_owners[
        "cluster_id"
    ]

    portfolio_owner_model = sm.WLS(
        y_portfolio_owners,
        X_portfolio_owners,
        weights=w_portfolio_owners
    ).fit(
        cov_type="cluster",
        cov_kwds={
            "groups": clusters_portfolio_owners,
            "use_correction": True
        },
        use_t=True
    )

    print(
        portfolio_owner_model.summary()
    )

    # Compare the full portfolio sample
    # with the public-stockholder-only sample.

    portfolio_model_comparison = pd.DataFrame({
        "Model": [
            "All valid spending units",
            "Public stockholders only"
        ],
        "Observations": [
            len(portfolio_sample),
            len(portfolio_owners)
        ],
        "Income Coefficient": [
            portfolio_model.params["log_income"],
            portfolio_owner_model.params["log_income"]
        ],
        "Robust SE": [
            portfolio_model.bse["log_income"],
            portfolio_owner_model.bse["log_income"]
        ],
        "Two-sided P-value": [
            portfolio_model.pvalues["log_income"],
            portfolio_owner_model.pvalues["log_income"]
        ],
        "R-squared": [
            portfolio_model.rsquared,
            portfolio_owner_model.rsquared
        ]
    })

    print("\n" + "=" * 110)
    print("PORTFOLIO REGRESSION COMPARISON")
    print("=" * 110)

    print(
        portfolio_model_comparison.round(4).to_string(
            index=False
        )
    )

    print(
        "\nThe first model includes both public stockholders "
        "and non-stockholders."
    )

    print(
        "The second model examines allocation among "
        "existing public stockholders."
    )

else:

    print(
        "\nInsufficient observations, clusters, or income "
        "variation for the stockholder-only regression."
    )


# ============================================================
# END OF PART 4
# ============================================================

print("\nAnalyses 10-12 completed.")

# ============================================================
# PART 5: RACE AND REGION
# ANALYSES 14-15
# ============================================================

from scipy.stats import beta as beta_distribution
from scipy.stats import poisson


# %% ANALYSIS 14A: DESCRIPTIVE STATISTICS BY RACE

race_sample = df[
    ["race", "own_stock", "weight", "cluster_id"]
].dropna().copy()

race_sample = race_sample[
    race_sample["weight"] > 0
].copy()

race_results = []

for race_name, group in race_sample.groupby("race"):

    n = len(group)

    owners = int(group["own_stock"].sum())

    weighted_rate = np.average(
        group["own_stock"],
        weights=group["weight"]
    )

    race_results.append({
        "Race": race_name,
        "Observations": n,
        "Stockholders": owners,
        "Weighted Population": group["weight"].sum(),
        "Unweighted Ownership (%)": owners / n * 100,
        "Weighted Ownership (%)": weighted_rate * 100
    })

race_ownership_table = pd.DataFrame(race_results)

print("\n" + "=" * 90)
print("ANALYSIS 14: STOCK OWNERSHIP BY RACE")
print("=" * 90)

print(
    race_ownership_table.round(4).to_string(index=False)
)


# %% ANALYSIS 14B: EXACT UPPER CONFIDENCE BOUND

# One-sided exact Clopper-Pearson confidence bound
# for a binomial proportion.

black_sample = race_sample[
    race_sample["race"] == "Black"
].copy()

black_n = len(black_sample)

black_owners = int(
    black_sample["own_stock"].sum()
)

alpha = 0.05

if black_n == 0:

    black_upper_bound = np.nan

elif black_owners == 0:

    black_upper_bound = (
        1 - alpha ** (1 / black_n)
    )

elif black_owners == black_n:

    black_upper_bound = 1.0

else:

    black_upper_bound = beta_distribution.ppf(
        1 - alpha,
        black_owners + 1,
        black_n - black_owners
    )

black_confidence_table = pd.DataFrame({
    "Observations": [black_n],

    "Observed Stockholders": [black_owners],

    "Observed Ownership (%)": [
        black_owners / black_n * 100
        if black_n > 0 else np.nan
    ],

    "Exact 95% Upper Bound (%)": [
        black_upper_bound * 100
    ]
})

print("\n" + "=" * 90)
print("EXACT CONFIDENCE BOUND: BLACK STOCK OWNERSHIP")
print("=" * 90)

print(
    black_confidence_table.round(4).to_string(
        index=False
    )
)

print(
    "\nNote: This exact binomial bound is unweighted"
    " and assumes independent observations."
)


# %% ANALYSIS 14C: PREPARE COUNTERFACTUAL SAMPLES

# Use the same predictors as the main model in Analysis 6.

race_predictors = [
    "log_income",
    "education",
    "age_group",
    "occupation_group",
    "south",
    "place_size",
    "owns_business"
]

race_model_variables = [
    "race",
    "own_stock",
    "weight",
    "cluster_id"
] + race_predictors

race_model_sample = df[
    race_model_variables
].dropna().copy()

race_model_sample = race_model_sample[
    (race_model_sample["weight"] > 0)
    & np.isfinite(race_model_sample["weight"])
    & np.isfinite(race_model_sample["log_income"])
].copy()

# White spending units: estimation sample

white_model_sample = race_model_sample[
    race_model_sample["race"] == "White"
].copy()

# Black spending units: counterfactual prediction sample

black_model_sample = race_model_sample[
    race_model_sample["race"] == "Black"
].copy()

print("\n" + "=" * 90)
print("COUNTERFACTUAL REGRESSION SAMPLES")
print("=" * 90)

print(
    "White estimation sample:",
    len(white_model_sample)
)

print(
    "Black prediction sample:",
    len(black_model_sample)
)

print(
    "Black observations excluded for missing data:",
    black_n - len(black_model_sample)
)


# %% ANALYSIS 14D: CHECK CATEGORICAL SUPPORT

# A counterfactual prediction requires categories that
# were represented in the White estimation sample.

race_categorical_variables = [
    "education",
    "age_group",
    "occupation_group",
    "place_size"
]

supported_categories = pd.Series(
    True,
    index=black_model_sample.index
)

for variable in race_categorical_variables:

    white_categories = set(
        white_model_sample[variable].unique()
    )

    black_categories = set(
        black_model_sample[variable].unique()
    )

    unsupported = (
        black_categories - white_categories
    )

    if unsupported:

        print(
            "\nUnsupported categories in",
            variable,
            ":",
            unsupported
        )

    supported_categories &= (
        black_model_sample[variable]
        .isin(white_categories)
    )

unsupported_count = int(
    (~supported_categories).sum()
)

black_model_sample = black_model_sample[
    supported_categories
].copy()

print(
    "\nBlack observations excluded for unsupported categories:",
    unsupported_count
)

print(
    "Final Black counterfactual sample:",
    len(black_model_sample)
)

if black_model_sample.empty:

    raise ValueError(
        "No valid Black counterfactual observations."
    )


# %% ANALYSIS 14E: ESTIMATE WHITE-ONLY WEIGHTED LOGIT

X_white = make_design(
    white_model_sample,
    race_predictors
)

y_white = white_model_sample["own_stock"]

w_white = white_model_sample["weight"]

clusters_white = white_model_sample["cluster_id"]

white_model, white_covariance, white_clusters = (
    weighted_logit_cluster(
        y_white,
        X_white,
        w_white,
        clusters_white
    )
)

white_beta = np.asarray(
    white_model.params
)

white_se = np.sqrt(
    np.maximum(
        np.diag(white_covariance),
        0
    )
)

white_z = np.divide(
    white_beta,
    white_se,
    out=np.full_like(white_beta, np.nan),
    where=white_se > 0
)

white_regression_table = pd.DataFrame({
    "Variable": X_white.columns,

    "Coefficient": white_beta,

    "Robust SE": white_se,

    "Z-statistic": white_z,

    "P-value": 2 * norm.sf(
        np.abs(white_z)
    ),

    "Odds Ratio": np.exp(white_beta),

    "OR 95% CI Lower": np.exp(
        white_beta - 1.96 * white_se
    ),

    "OR 95% CI Upper": np.exp(
        white_beta + 1.96 * white_se
    )
})

print("\n" + "=" * 110)
print("WEIGHTED LOGISTIC REGRESSION: WHITE SPENDING UNITS")
print("=" * 110)

print("Observations:", len(white_model_sample))
print("Sampling clusters:", white_clusters)

print(
    white_regression_table.round(4).to_string(
        index=False
    )
)


# %% ANALYSIS 14F: PREDICT BLACK STOCK OWNERSHIP

# Construct the Black design matrix using exactly
# the same columns and reference categories as the
# White estimation model.

X_black = pd.DataFrame(
    0.0,
    index=black_model_sample.index,
    columns=X_white.columns
)

for column in X_white.columns:

    if column == "const":

        X_black[column] = 1.0

    elif ": " in column:

        variable, category = column.split(
            ": ",
            1
        )

        X_black[column] = (
            black_model_sample[variable]
            .astype(str)
            .eq(category)
            .astype(float)
        )

    else:

        X_black[column] = (
            black_model_sample[column]
            .astype(float)
        )

# Apply coefficients estimated from White spending units
# to the characteristics of Black spending units.

black_model_sample["predicted_stock_probability"] = (
    expit(
        X_black.to_numpy() @ white_beta
    )
)

# Expected number of owners in the actual sample.
# Do not use population weights for this count.

expected_black_owners = (
    black_model_sample[
        "predicted_stock_probability"
    ].sum()
)

observed_black_owners = int(
    black_model_sample["own_stock"].sum()
)

# Unweighted expected sample ownership rate

expected_black_rate = (
    black_model_sample[
        "predicted_stock_probability"
    ].mean()
)

# Survey-weighted expected population ownership rate

weighted_expected_black_rate = np.average(
    black_model_sample[
        "predicted_stock_probability"
    ],
    weights=black_model_sample["weight"]
)

black_counterfactual_table = pd.DataFrame({
    "Prediction Sample": [
        len(black_model_sample)
    ],

    "Observed Stockholders": [
        observed_black_owners
    ],

    "Expected Stockholders": [
        expected_black_owners
    ],

    "Observed Ownership (%)": [
        observed_black_owners
        / len(black_model_sample)
        * 100
    ],

    "Predicted Sample Ownership (%)": [
        expected_black_rate * 100
    ],

    "Predicted Weighted Ownership (%)": [
        weighted_expected_black_rate * 100
    ]
})

print("\n" + "=" * 110)
print("COUNTERFACTUAL PREDICTION: BLACK STOCK OWNERSHIP")
print("=" * 110)

print(
    black_counterfactual_table.round(4).to_string(
        index=False
    )
)


# %% ANALYSIS 14G: POISSON PROBABILITY TEST

# H0: Black stock ownership follows the relationship
# estimated among White spending units.
#
# H1: Black stock ownership is lower than predicted.
#
# Under the Poisson approximation:
# P(X = 0) = exp(-expected number of owners)

poisson_p_value = poisson.cdf(
    observed_black_owners,
    mu=expected_black_owners
)

# Exact probability of zero under independent Bernoulli
# outcomes with individual predicted probabilities.
#
# This avoids the Poisson approximation but still
# treats fitted probabilities as fixed.

black_probabilities = np.clip(
    black_model_sample[
        "predicted_stock_probability"
    ].to_numpy(),
    0,
    1 - 1e-12
)

if observed_black_owners == 0:

    exact_zero_probability = np.exp(
        np.log1p(
            -black_probabilities
        ).sum()
    )

else:

    exact_zero_probability = np.nan

race_hypothesis_table = pd.DataFrame({
    "Observed Stockholders": [
        observed_black_owners
    ],

    "Expected Stockholders": [
        expected_black_owners
    ],

    "Poisson P-value": [
        poisson_p_value
    ],

    "Exact Independent P(Zero)": [
        exact_zero_probability
    ],

    "Decision": [
        "Reject H0"
        if poisson_p_value < 0.05
        else "Fail to reject H0"
    ]
})

print("\n" + "=" * 110)
print("HYPOTHESIS TEST: RACIAL STOCK OWNERSHIP GAP")
print("=" * 110)

print(
    race_hypothesis_table.round(6).to_string(
        index=False
    )
)

print(
    "\nObserved Black stockholders:",
    observed_black_owners
)

print(
    "Expected Black stockholders:",
    round(expected_black_owners, 4)
)

print(
    "Poisson lower-tail probability:",
    round(poisson_p_value, 8)
)

if observed_black_owners == 0:

    print(
        "Exact independent probability of zero owners:",
        round(exact_zero_probability, 8)
    )

if poisson_p_value < 0.05:

    print(
        "\nObserved Black stock ownership is significantly "
        "lower than the model predicts under the "
        "Poisson approximation."
    )

else:

    print(
        "\nThe observed ownership count is not "
        "statistically distinguishable from the "
        "counterfactual prediction under the "
        "Poisson approximation."
    )

print(
    "\nThese tests treat fitted probabilities as fixed "
    "and do not account for dependence among spending units."
)

print(
    "The counterfactual comparison does not establish "
    "a causal effect of racial discrimination."
)


# %% ANALYSIS 14H: UNCERTAINTY IN EXPECTED STOCKHOLDER COUNT

# Use the delta method to estimate uncertainty
# in the expected number of Black stockholders
# arising from estimation of the White-only model.

X_black_array = X_black.to_numpy(
    dtype=float
)

black_prediction_gradient = (
    X_black_array.T
    @ (
        black_probabilities
        * (1 - black_probabilities)
    )
)

expected_count_variance = float(
    black_prediction_gradient.T
    @ white_covariance
    @ black_prediction_gradient
)

expected_count_se = np.sqrt(
    max(expected_count_variance, 0)
)

expected_count_lower = max(
    0,
    expected_black_owners
    - 1.96 * expected_count_se
)

expected_count_upper = min(
    len(black_model_sample),
    expected_black_owners
    + 1.96 * expected_count_se
)

expected_count_table = pd.DataFrame({
    "Observed Stockholders": [
        observed_black_owners
    ],

    "Expected Stockholders": [
        expected_black_owners
    ],

    "Robust SE": [
        expected_count_se
    ],

    "95% CI Lower": [
        expected_count_lower
    ],

    "95% CI Upper": [
        expected_count_upper
    ]
})

print("\n" + "=" * 110)
print("UNCERTAINTY IN EXPECTED BLACK STOCKHOLDER COUNT")
print("=" * 110)

print(
    expected_count_table.round(4).to_string(
        index=False
    )
)

print(
    "\nThe confidence interval describes uncertainty "
    "in the estimated expected count."
)

print(
    "It is not a prediction interval for the actual "
    "number of stockholders."
)


# ============================================================
# ANALYSIS 15: REGIONAL DIFFERENCES IN STOCK OWNERSHIP
# ============================================================

# %% ANALYSIS 15A: DESCRIPTIVE REGIONAL OWNERSHIP RATES

region_sample = df[
    [
        "south",
        "own_stock",
        "weight",
        "cluster_id"
    ]
].dropna().copy()

region_sample = region_sample[
    region_sample["weight"] > 0
].copy()

region_results = []

for region_code, region_name in [
    (0, "Non-South"),
    (1, "South")
]:

    group = region_sample[
        region_sample["south"] == region_code
    ].copy()

    if group.empty:

        continue

    n = len(group)

    owners = int(
        group["own_stock"].sum()
    )

    weighted_rate = np.average(
        group["own_stock"],
        weights=group["weight"]
    )

    # Cluster-robust standard error

    group["weighted_residual"] = (
        group["weight"]
        * (
            group["own_stock"]
            - weighted_rate
        )
    )

    cluster_scores = group.groupby(
        "cluster_id"
    )["weighted_residual"].sum()

    G = len(cluster_scores)

    if G > 1:

        variance = (
            G / (G - 1)
            * np.sum(cluster_scores ** 2)
            / group["weight"].sum() ** 2
        )

        se = np.sqrt(variance)

    else:

        se = np.nan

    lower = (
        max(0, weighted_rate - 1.96 * se)
        if np.isfinite(se)
        else np.nan
    )

    upper = (
        min(1, weighted_rate + 1.96 * se)
        if np.isfinite(se)
        else np.nan
    )

    region_results.append({
        "Region": region_name,
        "Observations": n,
        "Stockholders": owners,
        "Weighted Ownership (%)": weighted_rate * 100,
        "Robust SE (%)": se * 100,
        "95% CI Lower": lower * 100,
        "95% CI Upper": upper * 100
    })

region_ownership_table = pd.DataFrame(
    region_results
)

print("\n" + "=" * 100)
print("ANALYSIS 15: STOCK OWNERSHIP BY REGION")
print("=" * 100)

print(
    region_ownership_table.round(4).to_string(
        index=False
    )
)


# %% ANALYSIS 15B: PREPARE COMMON REGRESSION SAMPLE

# Use identical observations for both regional models.
# This ensures that changes in the South coefficient
# are not caused by changes in sample composition.

region_predictors = [
    "log_income",
    "education",
    "age_group",
    "occupation_group",
    "south",
    "place_size",
    "owns_business"
]

region_model_variables = [
    "own_stock",
    "liquid_assets",
    "weight",
    "cluster_id"
] + region_predictors

region_model_sample = df[
    region_model_variables
].dropna().copy()

region_model_sample = region_model_sample[
    (region_model_sample["weight"] > 0)
    & np.isfinite(region_model_sample["weight"])
    & (region_model_sample["liquid_assets"] >= 0)
    & np.isfinite(region_model_sample["liquid_assets"])
    & np.isfinite(region_model_sample["log_income"])
].reset_index(drop=True)

# Log transformation accommodates zero liquid assets.

region_model_sample["log_liquid_assets"] = np.log1p(
    region_model_sample["liquid_assets"]
)

print("\n" + "=" * 100)
print("COMMON REGIONAL REGRESSION SAMPLE")
print("=" * 100)

print(
    "Observations:",
    len(region_model_sample)
)

print(
    "Excluded observations:",
    len(df) - len(region_model_sample)
)

print(
    "Sampling clusters:",
    region_model_sample["cluster_id"].nunique()
)

print(
    "Southern spending units:",
    int(
        (region_model_sample["south"] == 1).sum()
    )
)

print(
    "Non-Southern spending units:",
    int(
        (region_model_sample["south"] == 0).sum()
    )
)

print(
    "Stockholders:",
    int(region_model_sample["own_stock"].sum())
)


# %% ANALYSIS 15C: MODEL 1 - WITHOUT LIQUID ASSETS

X_region_base = make_design(
    region_model_sample,
    region_predictors
)

y_region = region_model_sample["own_stock"]

w_region = region_model_sample["weight"]

clusters_region = region_model_sample["cluster_id"]

region_base_model, region_base_cov, region_base_G = (
    weighted_logit_cluster(
        y_region,
        X_region_base,
        w_region,
        clusters_region
    )
)


# %% ANALYSIS 15D: MODEL 2 - ADD LIQUID ASSETS

region_wealth_predictors = (
    region_predictors
    + ["log_liquid_assets"]
)

X_region_wealth = make_design(
    region_model_sample,
    region_wealth_predictors
)

region_wealth_model, region_wealth_cov, region_wealth_G = (
    weighted_logit_cluster(
        y_region,
        X_region_wealth,
        w_region,
        clusters_region
    )
)


# %% ANALYSIS 15E: FULL REGRESSION TABLES

def region_regression_results(
    model,
    covariance,
    X
):

    coefficients = np.asarray(
        model.params
    )

    standard_errors = np.sqrt(
        np.maximum(
            np.diag(covariance),
            0
        )
    )

    z_statistics = np.divide(
        coefficients,
        standard_errors,
        out=np.full_like(coefficients, np.nan),
        where=standard_errors > 0
    )

    p_values = 2 * norm.sf(
        np.abs(z_statistics)
    )

    return pd.DataFrame({
        "Variable": X.columns,

        "Coefficient": coefficients,

        "Robust SE": standard_errors,

        "Z-statistic": z_statistics,

        "P-value": p_values,

        "Odds Ratio": np.exp(
            coefficients
        ),

        "OR 95% CI Lower": np.exp(
            coefficients - 1.96 * standard_errors
        ),

        "OR 95% CI Upper": np.exp(
            coefficients + 1.96 * standard_errors
        )
    })


region_base_table = region_regression_results(
    region_base_model,
    region_base_cov,
    X_region_base
)

region_wealth_table = region_regression_results(
    region_wealth_model,
    region_wealth_cov,
    X_region_wealth
)

print("\n" + "=" * 110)
print("REGIONAL MODEL 1: WITHOUT LIQUID ASSETS")
print("=" * 110)

print(
    region_base_table.round(4).to_string(
        index=False
    )
)

print("\n" + "=" * 110)
print("REGIONAL MODEL 2: WITH LIQUID ASSETS")
print("=" * 110)

print(
    region_wealth_table.round(4).to_string(
        index=False
    )
)


# %% ANALYSIS 15F: TEST SOUTH COEFFICIENT

# H0: South coefficient >= 0
# H1: South coefficient < 0

region_model_results = []

for model_name, model, covariance, design in [

    (
        "Model 1: Without liquid assets",
        region_base_model,
        region_base_cov,
        X_region_base
    ),

    (
        "Model 2: With liquid assets",
        region_wealth_model,
        region_wealth_cov,
        X_region_wealth
    )

]:

    position = design.columns.get_loc(
        "south"
    )

    coefficient = np.asarray(
        model.params
    )[position]

    se = np.sqrt(
        max(
            covariance[position, position],
            0
        )
    )

    z = (
        coefficient / se
        if se > 0
        else np.nan
    )

    # One-sided test for negative association

    p_one = norm.cdf(z)

    # Two-sided test for nonzero association

    p_two = 2 * norm.sf(
        abs(z)
    )

    region_model_results.append({
        "Model": model_name,

        "South Coefficient": coefficient,

        "Robust SE": se,

        "Z-statistic": z,

        "One-sided P-value": p_one,

        "Two-sided P-value": p_two,

        "Odds Ratio": np.exp(
            coefficient
        ),

        "OR 95% CI Lower": np.exp(
            coefficient - 1.96 * se
        ),

        "OR 95% CI Upper": np.exp(
            coefficient + 1.96 * se
        ),

        "Observations": len(region_model_sample),

        "Decision": (
            "Not estimated"
            if not np.isfinite(p_one)
            else "Reject H0"
            if p_one < 0.05
            else "Fail to reject H0"
        )
    })

region_hypothesis_table = pd.DataFrame(
    region_model_results
)

print("\n" + "=" * 110)
print("HYPOTHESIS TEST: SOUTHERN STOCK OWNERSHIP")
print("=" * 110)

print(
    region_hypothesis_table.round(4).to_string(
        index=False
    )
)


# %% ANALYSIS 15G: CHANGE IN SOUTH COEFFICIENT

south_beta_base = region_hypothesis_table.loc[
    0,
    "South Coefficient"
]

south_beta_wealth = region_hypothesis_table.loc[
    1,
    "South Coefficient"
]

if abs(south_beta_base) > 1e-10:

    coefficient_attenuation = (
        1
        - abs(south_beta_wealth)
        / abs(south_beta_base)
    ) * 100

else:

    coefficient_attenuation = np.nan

print("\n" + "=" * 90)
print("CHANGE IN SOUTH COEFFICIENT")
print("=" * 90)

print(
    "Without liquid assets:",
    round(south_beta_base, 4)
)

print(
    "With liquid assets:",
    round(south_beta_wealth, 4)
)

print(
    "Reduction in coefficient magnitude (%):",
    round(coefficient_attenuation, 4)
)

if south_beta_base * south_beta_wealth < 0:

    print(
        "The coefficient changes sign."
        " Do not interpret this as simple attenuation."
    )

elif not np.isfinite(coefficient_attenuation):

    print(
        "Coefficient attenuation could not be calculated."
    )

elif coefficient_attenuation > 0:

    print(
        "The South coefficient becomes smaller in magnitude"
        " after controlling for liquid assets."
    )

else:

    print(
        "The South coefficient does not shrink"
        " after controlling for liquid assets."
    )


# %% ANALYSIS 15H: AVERAGE MARGINAL EFFECTS OF SOUTH

# Logit coefficients can change scale when additional
# predictors are introduced. Compare marginal effects
# on the probability scale as well.

def south_probability_effect(
    beta,
    X,
    weights
):

    X_non_south = X.copy()

    X_south = X.copy()

    X_non_south["south"] = 0.0

    X_south["south"] = 1.0

    p_non_south = expit(
        X_non_south.to_numpy() @ beta
    )

    p_south = expit(
        X_south.to_numpy() @ beta
    )

    return np.average(
        p_south - p_non_south,
        weights=weights
    )


region_ame_results = []

for model_name, model, covariance, design in [

    (
        "Without liquid assets",
        region_base_model,
        region_base_cov,
        X_region_base
    ),

    (
        "With liquid assets",
        region_wealth_model,
        region_wealth_cov,
        X_region_wealth
    )

]:

    coefficients = np.asarray(
        model.params
    )

    def region_effect_function(
        beta,
        X=design
    ):

        return south_probability_effect(
            beta,
            X,
            w_region
        )

    ame = region_effect_function(
        coefficients
    )

    # Reuse delta-method function from Analysis 10

    ame_se = asset_effect_delta(
        region_effect_function,
        coefficients,
        covariance
    )

    z = (
        ame / ame_se
        if ame_se > 0
        else np.nan
    )

    region_ame_results.append({
        "Model": model_name,

        "South Effect (pp)": ame * 100,

        "Robust SE (pp)": ame_se * 100,

        "95% CI Lower": (
            ame - 1.96 * ame_se
        ) * 100,

        "95% CI Upper": (
            ame + 1.96 * ame_se
        ) * 100,

        "One-sided P-value": norm.cdf(z),

        "Two-sided P-value": 2 * norm.sf(
            abs(z)
        )
    })

region_ame_table = pd.DataFrame(
    region_ame_results
)

print("\n" + "=" * 100)
print("AVERAGE MARGINAL EFFECT OF SOUTHERN RESIDENCE")
print("=" * 100)

print(
    region_ame_table.round(4).to_string(
        index=False
    )
)

# Change in marginal effect magnitude

south_ame_base = region_ame_table.loc[
    0,
    "South Effect (pp)"
]

south_ame_wealth = region_ame_table.loc[
    1,
    "South Effect (pp)"
]

if abs(south_ame_base) > 1e-10:

    ame_attenuation = (
        1
        - abs(south_ame_wealth)
        / abs(south_ame_base)
    ) * 100

else:

    ame_attenuation = np.nan

print(
    "\nReduction in marginal effect magnitude (%):",
    round(ame_attenuation, 4)
)

if south_ame_base * south_ame_wealth < 0:

    print(
        "The marginal effect changes sign. "
        "Do not interpret this as simple attenuation."
    )

elif not np.isfinite(ame_attenuation):

    print(
        "Marginal effect attenuation could not be calculated."
    )

elif ame_attenuation > 0:

    print(
        "The regional ownership gap becomes smaller "
        "after controlling for liquid assets."
    )

else:

    print(
        "The regional ownership gap does not shrink "
        "after controlling for liquid assets."
    )

print(
    "\nAttenuation is descriptive and does not establish "
    "a causal mediation effect."
)


# %% ANALYSIS 15I: TEST LIQUID ASSETS COEFFICIENT

liquid_assets_result = region_wealth_table[
    region_wealth_table["Variable"]
    == "log_liquid_assets"
].copy()

print("\n" + "=" * 100)
print("LIQUID ASSETS AND STOCK OWNERSHIP")
print("=" * 100)

print(
    liquid_assets_result.round(4).to_string(
        index=False
    )
)


# %% ANALYSIS 15J: COMPARE REGIONAL LIQUID ASSETS

regional_wealth_results = []

for region_code, region_name in [

    (0, "Non-South"),

    (1, "South")

]:

    group = region_model_sample[
        region_model_sample["south"]
        == region_code
    ].copy()

    if group.empty:

        continue

    # Weighted mean liquid assets

    mean_liquid = np.average(
        group["liquid_assets"],
        weights=group["weight"]
    )

    # Weighted percentage with zero liquid assets

    zero_liquid_rate = np.average(
        (group["liquid_assets"] == 0).astype(float),
        weights=group["weight"]
    )

    # Weighted median liquid assets

    ordered_group = group.sort_values(
        "liquid_assets"
    )

    cumulative_weight = (
        ordered_group["weight"].cumsum()
        / ordered_group["weight"].sum()
    )

    median_liquid = ordered_group.loc[
        cumulative_weight >= 0.5,
        "liquid_assets"
    ].iloc[0]

    regional_wealth_results.append({
        "Region": region_name,

        "Observations": len(group),

        "Weighted Mean Liquid Assets ($)": mean_liquid,

        "Weighted Median Liquid Assets ($)": median_liquid,

        "Zero Liquid Assets (%)": zero_liquid_rate * 100
    })

regional_wealth_table = pd.DataFrame(
    regional_wealth_results
)

print("\n" + "=" * 100)
print("REGIONAL DIFFERENCES IN LIQUID ASSETS")
print("=" * 100)

print(
    regional_wealth_table.round(4).to_string(
        index=False
    )
)


# %% ANALYSIS 15L: ADJUSTED REGIONAL OWNERSHIP RATES

# Calculate adjusted stock ownership probabilities
# for Southern and non-Southern spending units,
# with and without liquid asset controls.

region_probability_results = []

for model_name, model, covariance, design in [

    (
        "Without liquid assets",
        region_base_model,
        region_base_cov,
        X_region_base
    ),

    (
        "With liquid assets",
        region_wealth_model,
        region_wealth_cov,
        X_region_wealth
    )

]:

    coefficients = np.asarray(
        model.params
    )

    for region_code, region_name in [

        (0, "Non-South"),

        (1, "South")

    ]:

        counterfactual_X = design.copy()

        counterfactual_X["south"] = float(
            region_code
        )

        def regional_probability(
            beta,
            X=counterfactual_X
        ):

            return np.average(
                expit(X.to_numpy() @ beta),
                weights=w_region
            )

        probability = regional_probability(
            coefficients
        )

        probability_se = asset_effect_delta(
            regional_probability,
            coefficients,
            covariance
        )

        region_probability_results.append({
            "Model": model_name,

            "Region": region_name,

            "Predicted Ownership (%)": probability * 100,

            "Robust SE (%)": probability_se * 100,

            "95% CI Lower": max(
                0,
                (
                    probability
                    - 1.96 * probability_se
                ) * 100
            ),

            "95% CI Upper": min(
                100,
                (
                    probability
                    + 1.96 * probability_se
                ) * 100
            )
        })

region_probability_table = pd.DataFrame(
    region_probability_results
)

print("\n" + "=" * 100)
print("ADJUSTED REGIONAL STOCK OWNERSHIP PROBABILITIES")
print("=" * 100)

print(
    region_probability_table.round(4).to_string(
        index=False
    )
)


# ============================================================
# END OF PART 5
# ============================================================

print("\n" + "=" * 100)
print("ANALYSES 14-15 COMPLETED")
print("ALL STATISTICAL ANALYSES COMPLETED")
print("=" * 100)

# ============================================================
# PART 6: FINAL PAPER FIGURES AND TABLE 1
# ============================================================

# Close any previously opened figures

plt.close("all")

# ============================================================
# FIGURE FORMATTING
# ============================================================

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.titlesize": 15,
    "axes.titleweight": "bold",
    "axes.labelsize": 11,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.axisbelow": True,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "legend.fontsize": 10,
    "legend.frameon": False,
    "figure.dpi": 150,
    "savefig.dpi": 300,
    "figure.facecolor": "white",
    "axes.facecolor": "white"
})

STOCK_COLOR = "#B66A36"
BLUE = "#54758A"
GRAY = "#909090"
LIGHT_GRAY = "#D9D9D9"
DARK_BLUE = "#304D63"
GREEN = "#78917C"
PURPLE = "#91849E"

paper_figures = []


# ============================================================
# HELPER FUNCTION: WEIGHTED OWNERSHIP RATES
# ============================================================

def paper_weighted_rate(data, variable):

    sample = data[
        [variable, "weight", "cluster_id"]
    ].dropna().copy()

    sample = sample[
        (sample["weight"] > 0)
        & sample[variable].isin([0, 1])
    ]

    n = len(sample)

    if n == 0:

        return np.nan, np.nan, np.nan, 0

    rate = np.average(
        sample[variable],
        weights=sample["weight"]
    )

    sample["weighted_residual"] = (
        sample["weight"]
        * (sample[variable] - rate)
    )

    cluster_scores = sample.groupby(
        "cluster_id"
    )["weighted_residual"].sum()

    G = len(cluster_scores)

    # Avoid reporting misleading zero-width confidence
    # intervals for groups with no owners or all owners.

    if G > 1 and 0 < rate < 1:

        variance = (
            G / (G - 1)
            * np.sum(cluster_scores ** 2)
            / sample["weight"].sum() ** 2
        )

        se = np.sqrt(variance)

        lower = max(
            0,
            rate - 1.96 * se
        )

        upper = min(
            1,
            rate + 1.96 * se
        )

    else:

        lower = np.nan
        upper = np.nan

    return (
        rate * 100,
        lower * 100,
        upper * 100,
        n
    )


# ============================================================
# FIGURE 1
# WEIGHTED ASSET OWNERSHIP RATES
# ============================================================

# Retain statistical results from Analysis 1

figure1_data = ownership_table.copy()

figure1_data = figure1_data.sort_values(
    "Ownership (%)",
    ascending=False
).reset_index(drop=True)

# Color palette consistent with Figure 2

stock_color = "#B66A36"
secondary_stock_color = "#D3A17E"
other_color = "#A0ABB4"
text_color = "#333333"

figure1_colors = []

for asset in figure1_data["Asset"]:

    if asset.lower() == "any stock":

        figure1_colors.append(stock_color)

    elif "stock" in asset.lower():

        figure1_colors.append(secondary_stock_color)

    else:

        figure1_colors.append(other_color)


# Create figure

fig1, ax = plt.subplots(figsize=(10, 5.8))

positions = np.arange(len(figure1_data))

ax.barh(
    positions,
    figure1_data["Ownership (%)"],
    color=figure1_colors,
    height=0.62,
    edgecolor="none",
    zorder=3
)


# ============================================================
# CONFIDENCE INTERVALS
# ============================================================

lower_errors = np.maximum(
    figure1_data["Ownership (%)"]
    - figure1_data["95% CI Lower"],
    0
)

upper_errors = np.maximum(
    figure1_data["95% CI Upper"]
    - figure1_data["Ownership (%)"],
    0
)

ax.errorbar(
    figure1_data["Ownership (%)"],
    positions,
    xerr=[
        lower_errors,
        upper_errors
    ],
    fmt="none",
    ecolor="#555555",
    elinewidth=1,
    capsize=3,
    zorder=4
)


# ============================================================
# DIRECT PERCENTAGE LABELS
# ============================================================

for i, row in figure1_data.iterrows():

    rate = row["Ownership (%)"]

    upper = row["95% CI Upper"]

    asset = row["Asset"]

    is_stock = "stock" in asset.lower()

    label_color = (
        stock_color
        if is_stock
        else text_color
    )

    label_position = (
        max(rate, upper) + 1.2
        if np.isfinite(upper)
        else rate + 1.2
    )

    ax.text(
        label_position,
        i,
        f"{rate:.1f}%",
        va="center",
        ha="left",
        fontsize=11,
        color=label_color,
        fontweight=(
            "bold"
            if asset.lower() == "any stock"
            else "normal"
        )
    )


# ============================================================
# AXIS FORMATTING
# ============================================================

ax.set_yticks(positions)

ax.set_yticklabels(
    figure1_data["Asset"],
    fontsize=11
)

ax.invert_yaxis()

# Highlight stock category labels

for label in ax.get_yticklabels():

    if "stock" in label.get_text().lower():

        label.set_color(stock_color)

    if label.get_text().lower() == "any stock":

        label.set_fontweight("bold")


ax.set_xlim(0, 100)

ax.set_xticks(range(0, 101, 20))

ax.set_xticklabels([
    f"{value}%"
    for value in range(0, 101, 20)
])

ax.set_xlabel(
    "Share of spending units owning asset",
    fontsize=10,
    labelpad=12,
    color="#555555"
)

# Light gridlines

ax.grid(
    axis="x",
    color="#DDDDDD",
    linewidth=0.7,
    alpha=0.7,
    zorder=0
)

# Remove unnecessary borders

for spine in [
    "top",
    "right",
    "left",
    "bottom"
]:

    ax.spines[spine].set_visible(False)

ax.tick_params(
    axis="both",
    length=0,
    pad=8,
    colors=text_color
)

# Restore emphasis after setting tick colors

for label in ax.get_yticklabels():

    if "stock" in label.get_text().lower():

        label.set_color(stock_color)


# ============================================================
# TITLE AND SUBTITLE
# ============================================================

fig1.text(
    0.05,
    0.96,
    "Fewer than one in ten spending units\n"
    "owned stock in 1950",
    fontsize=17,
    fontweight="bold",
    ha="left",
    va="top"
)

fig1.text(
    0.05,
    0.84,
    "Survey-weighted ownership rates with 95% confidence intervals",
    fontsize=10,
    color="#666666",
    ha="left"
)


# ============================================================
# SOURCE AND NOTES
# ============================================================

fig1.text(
    0.05,
    0.055,
    "Note: Asset ownership categories are not mutually exclusive.",
    fontsize=8,
    color="#777777"
)

fig1.text(
    0.05,
    0.025,
    "Source: 1950 Survey of Consumer Finances, ICPSR 3612.",
    fontsize=8,
    color="#777777"
)


# Adjust spacing

fig1.subplots_adjust(
    left=0.23,
    right=0.96,
    top=0.79,
    bottom=0.18
)

paper_figures.append(fig1)


# ============================================================
# PRINT STATISTICAL RESULTS
# ============================================================

print("\n" + "=" * 100)
print("FIGURE 1: FINANCIAL ASSET OWNERSHIP")
print("=" * 100)

print(
    figure1_data[
        [
            "Asset",
            "Ownership (%)",
            "95% CI Lower",
            "95% CI Upper",
            "Observations"
        ]
    ].round(3).to_string(index=False)
)
# ============================================================
# FIGURE 2
# ASSET OWNERSHIP BY INCOME DECILE
# ============================================================

# Compare stocks with the four safer financial assets
# examined throughout the paper.

figure2_assets = {
    "Stock": "own_stock",
    "War bonds": "has_war_bonds",
    "Savings accounts": "has_savings_account",
    "Checking accounts": "has_checking_account",
    "Life insurance": "has_life_insurance"
}

# Use weighted income deciles created during data cleaning.

figure2_sample = df[
    ["income_decile", "weight"]
    + list(figure2_assets.values())
].copy()

figure2_sample = figure2_sample.dropna(
    subset=["income_decile", "weight"]
)

figure2_sample = figure2_sample[
    figure2_sample["weight"] > 0
].copy()

figure2_sample["income_decile"] = (
    figure2_sample["income_decile"].astype(int)
)

figure2_results = []

for decile in range(1, 11):

    subset = figure2_sample[
        figure2_sample["income_decile"] == decile
    ]

    for asset, variable in figure2_assets.items():

        valid = subset.dropna(
            subset=[variable]
        )

        if len(valid) == 0:

            rate = np.nan

        else:

            rate = np.average(
                valid[variable],
                weights=valid["weight"]
            ) * 100

        figure2_results.append({
            "Income Decile": decile,
            "Asset": asset,
            "Ownership (%)": rate,
            "Observations": len(valid)
        })

figure2_data = pd.DataFrame(
    figure2_results
)


fig2, ax = plt.subplots(figsize=(10, 5.5))

# Color palette

stock_color = "#B66A36"
safe_color = "#929CA5"
text_color = "#333333"

# Highlight the middle 60% of the income distribution

ax.axvspan(
    2.5, 8.5,
    color="#DCE2E7",
    alpha=0.35,
    zorder=0
)

# Line styles for safer assets

safe_styles = {
    "War bonds": "--",
    "Savings accounts": "-",
    "Checking accounts": "-.",
    "Life insurance": ":"
}

# Shorter endpoint labels

endpoint_labels = {
    "War bonds": "War bonds",
    "Savings accounts": "Savings accounts",
    "Checking accounts": "Checking accounts",
    "Life insurance": "Life insurance"
}

# Plot safer assets in muted gray

for asset in safe_styles:

    subset = figure2_data[
        figure2_data["Asset"] == asset
    ].sort_values("Income Decile")

    ax.plot(
        subset["Income Decile"],
        subset["Ownership (%)"],
        color=safe_color,
        linestyle=safe_styles[asset],
        linewidth=1.8,
        alpha=0.9,
        zorder=2
    )

    last_value = subset["Ownership (%)"].iloc[-1]

    ax.text(
        10.18,
        last_value,
        endpoint_labels[asset],
        color="#626D76",
        fontsize=10,
        va="center"
    )

# Plot stock ownership prominently

stock_data = figure2_data[
    figure2_data["Asset"] == "Stock"
].sort_values("Income Decile")

ax.plot(
    stock_data["Income Decile"],
    stock_data["Ownership (%)"],
    color=stock_color,
    linewidth=3,
    marker="o",
    markersize=5,
    zorder=5
)

ax.text(
    10.18,
    stock_data["Ownership (%)"].iloc[-1],
    "Stocks",
    color=stock_color,
    fontsize=11,
    fontweight="bold",
    va="center"
)

# Label middle-income region

ax.text(
    5.5,
    104,
    "Middle 60% of income distribution",
    ha="center",
    va="bottom",
    fontsize=10,
    color="#626D76"
)

# Axis formatting

ax.set_xlim(0.8, 10.1)
ax.set_ylim(0, 100)

ax.set_xticks(range(1, 11))

ax.set_xticklabels([
    "1\nLowest",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
    "10\nHighest"
])

ax.set_yticks(range(0, 101, 20))

ax.set_yticklabels([
    f"{value}%"
    for value in range(0, 101, 20)
])

ax.set_xlabel(
    "Income decile",
    labelpad=12,
    fontsize=11
)

ax.set_ylabel(
    "Asset ownership rate",
    fontsize=11
)

# Minimal gridlines

ax.grid(
    axis="y",
    color="#DDDDDD",
    linewidth=0.7,
    alpha=0.8
)

ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
ax.spines["left"].set_visible(False)

ax.spines["bottom"].set_color("#AAAAAA")

ax.tick_params(
    axis="both",
    length=0,
    pad=7,
    colors=text_color
)

# TITLE

fig2.text(
    0.05,
    0.96,
    "Stock ownership remained uncommon among\n"
    "middle-income Americans",
    fontsize=17,
    fontweight="bold",
    ha="left",
    va="top"
)

# SUBTITLE

fig2.text(
    0.05,
    0.84,
    "Survey-weighted asset ownership by 1949 income decile",
    fontsize=10,
    color="#666666",
    ha="left"
)

# SOURCE

fig2.text(
    0.05,
    0.025,
    "Source: 1950 Survey of Consumer Finances, ICPSR 3612.",
    fontsize=8,
    color="#777777"
)
# Leave space on the right for direct labels

fig2.subplots_adjust(
    left=0.10,
    right=0.79,
    top=0.73,
    bottom=0.17
)

figure2_pivot = figure2_data.pivot(
    index="Income Decile",
    columns="Asset",
    values="Ownership (%)"
)

print("\n" + "=" * 100)
print("FIGURE 2: ASSET OWNERSHIP BY INCOME DECILE")
print("=" * 100)

print(
    figure2_pivot.round(3).to_string()
)


# ============================================================
# FIGURE 3: STOCK OWNERSHIP BY EDUCATION AND INCOME
# ============================================================

# DATA PREPARATION

figure3_sample = df[
    [
        "income_bracket",
        "education",
        "own_stock",
        "weight",
        "cluster_id"
    ]
].dropna().copy()

figure3_sample = figure3_sample[
    figure3_sample["weight"] > 0
].copy()

income_band_map = {
    "Negative": "Under $2,000",
    "0-999": "Under $2,000",
    "1,000-1,999": "Under $2,000",
    "2,000-2,999": "$2,000-3,999",
    "3,000-3,999": "$2,000-3,999",
    "4,000-4,999": "$4,000-7,499",
    "5,000-7,499": "$4,000-7,499",
    "7,500-9,999": "$7,500+",
    "10,000+": "$7,500+"
}

figure3_sample["Income Band"] = (
    figure3_sample["income_bracket"]
    .map(income_band_map)
)

figure3_sample["Education Group"] = (
    figure3_sample["education"].replace({
        "None": "Below high school",
        "Grammar school": "Below high school"
    })
)

income_band_order = [
    "Under $2,000",
    "$2,000-3,999",
    "$4,000-7,499",
    "$7,500+"
]

education_order = [
    "Below high school",
    "High school",
    "College"
]

figure3_results = []

for income_band in income_band_order:

    for education_group in education_order:

        subset = figure3_sample[
            (
                figure3_sample["Income Band"]
                == income_band
            )
            & (
                figure3_sample["Education Group"]
                == education_group
            )
        ]

        rate, lower, upper, n = paper_weighted_rate(
            subset,
            "own_stock"
        )

        figure3_results.append({
            "Income Band": income_band,
            "Education": education_group,
            "Ownership (%)": rate,
            "95% CI Lower": lower,
            "95% CI Upper": upper,
            "Observations": n
        })

figure3_data = pd.DataFrame(figure3_results)


# ============================================================
# GRAPH FORMATTING
# ============================================================

education_colors = {
    "Below high school": "#BFC6CC",
    "High school": "#8596A3",
    "College": "#B66A36"
}

fig3, axes = plt.subplots(
    2,
    2,
    figsize=(11, 6.8),
    sharex=True
)

axes = axes.flatten()

# Use the same horizontal scale across all panels

maximum_height = np.nanmax([
    figure3_data["Ownership (%)"].max(),
    figure3_data["95% CI Upper"].max()
])

upper_limit = min(
    110,
    max(
        20,
        np.ceil((maximum_height + 10) / 10) * 10
    )
)


# ============================================================
# CREATE FOUR INCOME PANELS
# ============================================================

for ax, income_band in zip(
    axes,
    income_band_order
):

    subset = figure3_data[
        figure3_data["Income Band"] == income_band
    ].set_index(
        "Education"
    ).reindex(
        education_order
    ).reset_index()

    positions = np.arange(len(subset))

    colors = [
        education_colors[group]
        for group in subset["Education"]
    ]

    ax.barh(
        positions,
        subset["Ownership (%)"],
        color=colors,
        height=0.55,
        edgecolor="none",
        zorder=3
    )

    # Add confidence intervals and percentage labels

    for i, row in subset.iterrows():

        rate = row["Ownership (%)"]
        lower = row["95% CI Lower"]
        upper = row["95% CI Upper"]
        n = row["Observations"]

        if not np.isfinite(rate):
            continue

        if np.isfinite(lower) and np.isfinite(upper):

            ax.errorbar(
                rate,
                i,
                xerr=[
                    [max(0, rate - lower)],
                    [max(0, upper - rate)]
                ],
                fmt="none",
                ecolor="#555555",
                elinewidth=1,
                capsize=3,
                zorder=4
            )

        # Place percentage label after confidence interval

        label_position = (
            max(rate, upper) + 1.2
            if np.isfinite(upper)
            else rate + 1.2
        )

        is_college = (
            row["Education"] == "College"
        )

        label = f"{rate:.1f}%"

        if 0 < n < 20:
            label += "*"

        ax.text(
            label_position,
            i,
            label,
            va="center",
            ha="left",
            fontsize=10,
            color=(
                "#B66A36"
                if is_college
                else "#444444"
            ),
            fontweight=(
                "bold"
                if is_college
                else "normal"
            )
        )

    # Education labels

    ax.set_yticks(positions)

    ax.set_yticklabels(
        education_order,
        fontsize=10
    )

    ax.invert_yaxis()

    # Panel title

    ax.set_title(
        income_band,
        loc="left",
        fontsize=12,
        fontweight="bold",
        pad=10
    )

    # Consistent horizontal scale

    ax.set_xlim(0, upper_limit)

    ticks = np.arange(
        0,
        min(upper_limit, 100) + 1,
        20
    )

    ax.set_xticks(ticks)

    ax.set_xticklabels([
        f"{int(value)}%"
        for value in ticks
    ])

    ax.grid(
        axis="x",
        color="#DDDDDD",
        linewidth=0.7,
        alpha=0.7,
        zorder=0
    )

    # Remove unnecessary borders

    for spine in [
        "top",
        "right",
        "left",
        "bottom"
    ]:

        ax.spines[spine].set_visible(False)

    ax.tick_params(
        axis="both",
        length=0,
        pad=7,
        colors="#444444",
        labelbottom=True
    )

    # Highlight college education label

    for label in ax.get_yticklabels():

        if label.get_text() == "College":

            label.set_color("#B66A36")
            label.set_fontweight("bold")


# ============================================================
# TITLE AND SUBTITLE
# ============================================================

fig3.text(
    0.05,
    0.96,
    "College-educated spending units were more likely\n"
    "to own stock at every income level",
    fontsize=17,
    fontweight="bold",
    ha="left",
    va="top"
)

fig3.text(
    0.05,
    0.85,
    "Survey-weighted stock ownership by education "
    "and 1949 annual income",
    fontsize=10,
    color="#666666",
    ha="left"
)


# ============================================================
# SOURCE AND NOTES
# ============================================================

fig3.text(
    0.05,
    0.075,
    "Error bars represent 95% confidence intervals "
    "where estimable.",
    fontsize=8,
    color="#777777"
)

fig3.text(
    0.05,
    0.05,
    "* Fewer than 20 observations. "
    "Income is measured in nominal 1949 dollars.",
    fontsize=8,
    color="#777777"
)

fig3.text(
    0.05,
    0.025,
    "Source: 1950 Survey of Consumer Finances, ICPSR 3612.",
    fontsize=8,
    color="#777777"
)

fig3.subplots_adjust(
    left=0.17,
    right=0.96,
    top=0.76,
    bottom=0.15,
    wspace=0.55,
    hspace=0.65
)

paper_figures.append(fig3)


# ============================================================
# PRINT STATISTICAL RESULTS
# ============================================================

print("\n" + "=" * 100)
print("FIGURE 3: STOCK OWNERSHIP BY EDUCATION AND INCOME")
print("=" * 100)

print(
    figure3_data.round(3).to_string(index=False)
)

print("\nSMALL COMPARISON GROUPS")

print(
    figure3_data[
        figure3_data["Observations"] < 20
    ].to_string(index=False)
)
# ============================================================
# TABLE 1
# MAIN LOGISTIC REGRESSION: AVERAGE MARGINAL EFFECTS
# ============================================================

# Select the principal variables from Analysis 6.
# The complete regression and AME tables remain available
# for the appendix.

table1_variables = {
    "log_income": "Log annual income",
    "education: College": "College education",
    "education: Grammar school": "Grammar school",
    "education: None": "No formal education",
    "owns_business": "Business ownership",
    "south": "Southern residence"
}

table1 = ame_table[
    ame_table["Variable"].isin(
        table1_variables.keys()
    )
].copy()

# Arrange variables in the desired order.

table1 = table1.set_index(
    "Variable"
).reindex(
    list(table1_variables.keys())
).reset_index()

table1 = table1.dropna(
    subset=["AME (pp)"]
)

table1["Variable"] = table1[
    "Variable"
].map(
    table1_variables
)

# Significance stars based on two-sided p-values.

table1["Stars"] = np.select(
    [
        table1["P-value"] < 0.01,
        table1["P-value"] < 0.05,
        table1["P-value"] < 0.10
    ],
    [
        "***",
        "**",
        "*"
    ],
    default=""
)

table1["Marginal Effect (pp)"] = [

    f"{effect:.2f}{stars}"

    for effect, stars in zip(
        table1["AME (pp)"],
        table1["Stars"]
    )
]

table1["Standard Error"] = (
    table1["Robust SE (pp)"]
    .map(lambda value: f"{value:.2f}")
)

table1["95% Confidence Interval"] = [

    f"[{lower:.2f}, {upper:.2f}]"

    for lower, upper in zip(
        table1["95% CI Lower"],
        table1["95% CI Upper"]
    )
]

table1["Formatted P-value"] = [

    "<0.001"
    if value < 0.001
    else f"{value:.3f}"

    for value in table1["P-value"]
]

table1_final = table1[
    [
        "Variable",
        "Marginal Effect (pp)",
        "Standard Error",
        "95% Confidence Interval",
        "Formatted P-value"
    ]
].rename(
    columns={
        "Formatted P-value": "P-value"
    }
)

print("\n" + "=" * 120)
print("TABLE 1. SOCIOECONOMIC PREDICTORS OF STOCK OWNERSHIP, 1950")
print("=" * 120)

print(
    table1_final.to_string(index=False)
)

print("\nModel information:")

print(
    "Observations:",
    len(main_sample)
)

print(
    "Sampling clusters:",
    main_clusters
)

print(
    "Survey weights: Yes"
)

print(
    "Cluster-robust standard errors: Yes"
)

print(
    "Age controls: Yes"
)

print(
    "Occupation controls: Yes"
)

print(
    "Place-size controls: Yes"
)

print(
    "Education reference category: High school"
)

print(
    "Dependent variable: Any stock ownership"
)

print(
    "\nNotes: Average marginal effects are reported "
    "in percentage points."
)

print(
    "The income effect represents a one-unit increase "
    "in log income."
)

print(
    "*** p < 0.01, ** p < 0.05, * p < 0.10"
)

print(
    "Source: 1950 Survey of Consumer Finances, ICPSR 3612."
)


# ============================================================
# FIGURE 4: COLLEGE EDUCATION AND FINANCIAL PARTICIPATION
# ============================================================

figure4_data = asset_ame_table.copy()

figure4_data = figure4_data.dropna(
    subset=[
        "College Effect (pp)",
        "95% CI Lower",
        "95% CI Upper"
    ]
)

figure4_data = figure4_data.sort_values(
    "College Effect (pp)",
    ascending=False
).reset_index(drop=True)

figure4_data["Asset"] = figure4_data["Asset"].replace({
    "Stock": "Stocks",
    "Checking account": "Checking accounts",
    "Savings account": "Savings accounts"
})

# Uniform color palette

estimate_color = "#54758A"
text_color = "#333333"

fig4, ax = plt.subplots(figsize=(10, 5.5))

positions = np.arange(len(figure4_data))

# ============================================================
# ZERO REFERENCE LINE
# ============================================================

ax.axvline(
    0,
    color="#888888",
    linestyle="--",
    linewidth=1.2,
    zorder=1
)

ax.text(
    0,
    1.025,
    "No difference",
    transform=ax.get_xaxis_transform(),
    ha="center",
    va="bottom",
    fontsize=9,
    color="#777777"
)

# ============================================================
# ESTIMATES AND CONFIDENCE INTERVALS
# ============================================================

for i, row in figure4_data.iterrows():

    effect = row["College Effect (pp)"]
    lower = row["95% CI Lower"]
    upper = row["95% CI Upper"]

    ax.errorbar(
        effect,
        i,
        xerr=[
            [max(0, effect - lower)],
            [max(0, upper - effect)]
        ],
        fmt="o",
        color=estimate_color,
        ecolor=estimate_color,
        markersize=7,
        elinewidth=2,
        capsize=4,
        zorder=4
    )

    # Numerical labels

    ax.text(
        max(effect, upper) + 0.8,
        i,
        f"{effect:+.1f} pp",
        va="center",
        ha="left",
        fontsize=11,
        color=text_color,
        fontweight="normal"
    )

# ============================================================
# AXIS FORMATTING
# ============================================================

ax.set_yticks(positions)

ax.set_yticklabels(
    figure4_data["Asset"],
    fontsize=11,
    fontweight="normal",
    color=text_color
)

ax.invert_yaxis()

minimum_effect = min(
    0,
    figure4_data["95% CI Lower"].min()
)

maximum_effect = max(
    0,
    figure4_data["95% CI Upper"].max()
)

ax.set_xlim(
    minimum_effect - 2,
    maximum_effect + 7
)

from matplotlib.ticker import MultipleLocator
from matplotlib.ticker import FuncFormatter

ax.xaxis.set_major_locator(
    MultipleLocator(10)
)

ax.xaxis.set_major_formatter(
    FuncFormatter(
        lambda value, position:
        "0" if value == 0 else f"{value:+.0f}"
    )
)

ax.set_xlabel(
    "Difference in ownership probability (percentage points)",
    fontsize=10,
    labelpad=12,
    color="#555555"
)

ax.grid(
    axis="x",
    color="#DDDDDD",
    linewidth=0.7,
    alpha=0.7,
    zorder=0
)

# Remove unnecessary borders

for spine in ["top", "right", "left", "bottom"]:

    ax.spines[spine].set_visible(False)

ax.tick_params(
    axis="both",
    length=0,
    pad=8,
    colors=text_color
)

# Uniform formatting for every asset name

for label in ax.get_yticklabels():

    label.set_color(text_color)
    label.set_fontweight("normal")

# ============================================================
# TITLE AND SUBTITLE
# ============================================================

fig4.text(
    0.05,
    0.96,
    "College education was associated with\n"
    "broader financial participation",
    fontsize=17,
    fontweight="bold",
    ha="left",
    va="top"
)

fig4.text(
    0.05,
    0.83,
    "College versus non-college education, adjusting for income",
    fontsize=10,
    color="#666666",
    ha="left"
)

# ============================================================
# EXPLANATORY NOTES AND SOURCE
# ============================================================

fig4.text(
    0.05,
    0.085,
    "Positive estimates indicate higher ownership "
    "probabilities among college-educated spending units.",
    fontsize=8,
    color="#777777"
)

fig4.text(
    0.05,
    0.055,
    "Dots show estimated differences; "
    "horizontal lines show 95% confidence intervals.",
    fontsize=8,
    color="#777777"
)

fig4.text(
    0.05,
    0.025,
    "Source: 1950 Survey of Consumer Finances, ICPSR 3612.",
    fontsize=8,
    color="#777777"
)

fig4.subplots_adjust(
    left=0.23,
    right=0.96,
    top=0.73,
    bottom=0.22
)

paper_figures.append(fig4)

# ============================================================
# PRINT STATISTICAL RESULTS
# ============================================================

print("\n" + "=" * 100)
print("FIGURE 4: COLLEGE EDUCATION AND FINANCIAL PARTICIPATION")
print("=" * 100)

print(
    figure4_data.round(3).to_string(index=False)
)
# ============================================================
# FIGURE 5: RACIAL DISPARITIES IN STOCK OWNERSHIP
# ============================================================

# Retain statistical results from Analysis 14

figure5_observed = observed_black_owners
figure5_expected = expected_black_owners
figure5_n = len(black_model_sample)

figure5_observed_rate = (
    figure5_observed / figure5_n * 100
)

figure5_expected_rate = (
    figure5_expected / figure5_n * 100
)

# Color palette

observed_color = "#909090"
expected_color = "#54758A"
text_color = "#333333"

# Create figure

fig5, ax = plt.subplots(figsize=(10, 5.5))

# ============================================================
# HORIZONTAL COMPARISON
# ============================================================

# Observed count

ax.barh(
    1,
    figure5_observed,
    height=0.42,
    color=observed_color,
    edgecolor="none",
    zorder=3
)

# Expected count

ax.barh(
    0,
    figure5_expected,
    height=0.42,
    color=expected_color,
    edgecolor="none",
    zorder=3
)

# Make zero observed stockholders visible

if figure5_observed == 0:

    ax.scatter(
        0,
        1,
        color=observed_color,
        s=65,
        zorder=5,
        clip_on=False
    )

# ============================================================
# CONFIDENCE INTERVAL
# ============================================================

ax.errorbar(
    figure5_expected,
    0,
    xerr=[
        [
            max(
                0,
                figure5_expected
                - expected_count_lower
            )
        ],
        [
            max(
                0,
                expected_count_upper
                - figure5_expected
            )
        ]
    ],
    fmt="none",
    ecolor="#444444",
    elinewidth=1.5,
    capsize=4,
    zorder=4
)

# ============================================================
# DIRECT NUMERICAL LABELS
# ============================================================

ax.text(
    figure5_observed + 0.15,
    1,
    f"{figure5_observed:.0f}",
    va="center",
    ha="left",
    fontsize=15,
    fontweight="bold",
    color=text_color
)

ax.text(
    expected_count_upper + 0.15,
    0,
    f"{figure5_expected:.2f}",
    va="center",
    ha="left",
    fontsize=15,
    fontweight="bold",
    color=expected_color
)

# ============================================================
# AXIS FORMATTING
# ============================================================

ax.set_yticks([1, 0])

ax.set_yticklabels([
    "Actual stockholders",
    "Expected under the\nWhite-sample model"
])

maximum_count = max(
    figure5_observed,
    expected_count_upper,
    1
)

upper_limit = max(
    2,
    np.ceil((maximum_count + 1.5) / 2) * 2
)

ax.set_xlim(0, upper_limit)

ax.set_ylim(-0.55, 1.55)

ax.set_xticks(
    np.arange(0, upper_limit + 1, 2)
)

ax.set_xlabel(
    "Number of Black stockholders",
    fontsize=11,
    labelpad=10,
    color="#555555"
)

ax.grid(
    axis="x",
    color="#DDDDDD",
    linewidth=0.7,
    alpha=0.7,
    zorder=0
)

# Remove unnecessary borders

for spine in [
    "top",
    "right",
    "left",
    "bottom"
]:

    ax.spines[spine].set_visible(False)

ax.tick_params(
    axis="both",
    length=0,
    pad=8,
    colors=text_color
)

# ============================================================
# TITLE AND SUBTITLE
# ============================================================

fig5.text(
    0.05,
    0.96,
    "Black stock ownership fell below\n"
    "model-based expectations in 1950",
    fontsize=17,
    fontweight="bold",
    ha="left",
    va="top"
)

fig5.text(
    0.05,
    0.84,
    f"Observed and expected stockholders among "
    f"{figure5_n} Black spending units",
    fontsize=10,
    color="#666666",
    ha="left"
)

# ============================================================
# SUMMARY STATISTICS
# ============================================================

fig5.text(
    0.27,
    0.255,
    f"{figure5_observed_rate:.1f}%",
    fontsize=19,
    fontweight="bold",
    color=text_color
)

fig5.text(
    0.27,
    0.215,
    "Observed ownership rate",
    fontsize=10,
    color="#666666"
)

fig5.text(
    0.65,
    0.255,
    f"{figure5_expected_rate:.2f}%",
    fontsize=19,
    fontweight="bold",
    color=expected_color
)

fig5.text(
    0.65,
    0.215,
    "Predicted ownership rate",
    fontsize=10,
    color="#666666"
)

# ============================================================
# EXPLANATORY NOTES AND SOURCE
# ============================================================

fig5.text(
    0.05,
    0.115,
    "Expected ownership applies the model fitted to White "
    "spending units to Black spending units' characteristics.",
    fontsize=8,
    color="#777777"
)

fig5.text(
    0.05,
    0.085,
    "Error bar shows the 95% confidence interval "
    "for the expected count, not a prediction interval.",
    fontsize=8,
    color="#777777"
)

fig5.text(
    0.05,
    0.055,
    "Estimates account for income, education, age, "
    "occupation, geography, and business ownership.",
    fontsize=8,
    color="#777777"
)

fig5.text(
    0.05,
    0.025,
    "Source: 1950 Survey of Consumer Finances, ICPSR 3612.",
    fontsize=8,
    color="#777777"
)

# Adjust spacing

fig5.subplots_adjust(
    left=0.27,
    right=0.95,
    top=0.76,
    bottom=0.39
)

paper_figures.append(fig5)

# ============================================================
# PRINT STATISTICAL RESULTS
# ============================================================

print("\n" + "=" * 100)
print("FIGURE 5: RACIAL DISPARITIES IN STOCK OWNERSHIP")
print("=" * 100)

print(
    black_counterfactual_table.round(4).to_string(
        index=False
    )
)

print(
    expected_count_table.round(4).to_string(
        index=False
    )
)

print(
    "\nObserved ownership rate:",
    round(figure5_observed_rate, 3),
    "%"
)

print(
    "Predicted ownership rate:",
    round(figure5_expected_rate, 3),
    "%"
)

print(
    "Poisson P-value:",
    poisson_p_value
)

print(
    "Exact independent probability of zero:",
    exact_zero_probability
)

# ============================================================
# FINAL RESEARCH OUTPUTS
# ============================================================

paper_figures = [fig1, fig2, fig3, fig4, fig5]

print("\n" + "=" * 100)
print("FINAL RESEARCH OUTPUTS")
print("=" * 100)

print("Figure 1: Weighted asset ownership rates")
print("Figure 2: Asset ownership by income decile")
print("Figure 3: Stock ownership by education and income")
print("Table 1: Main regression marginal effects")
print("Figure 4: College education effects across assets")
print("Figure 5: Observed and expected Black stockholders")

print(
    "\nTotal paper figures generated:",
    len(paper_figures)
)

assert len(paper_figures) == 5

print("\nAll statistical analyses completed.")
print("All five paper figures generated.")
print("Table 1 generated.")

print(
    "\nComplete statistical results saved to:",
    output_path
)

# ============================================================
# CLOSE CONSOLE RECORDER
# ============================================================

sys.stdout.flush()

sys.stdout = original_stdout

results_file.close()


# ============================================================
# DISPLAY FINAL FIVE FIGURES
# ============================================================

plt.show()

# ============================================================
# END OF COMPLETE RESEARCH SCRIPT
# ============================================================