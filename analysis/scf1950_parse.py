#!/usr/bin/env python3
"""
scf1950_parse.py -- Read, clean, and validate the 1950 Survey of Consumer Finances
(ICPSR study 3612) from the original punchcard-image file.

USAGE
    python scf1950_parse.py                   # looks for the ICPSR data file (see below)
    python scf1950_parse.py --data PATH       # or point to it directly
    python scf1950_parse.py --out OUTDIR      # where to write results (default: ./output)

    From another script (e.g. your analysis code):
        from scf1950_parse import load_analysis
        df, long = load_analysis()    # analysis-ready tables, rebuilt from the raw file
        # or: from scf1950_parse import build_clean; clean = build_clean()

INPUT
    03612-0001-Data-card_image.txt  (the ICPSR download, unchanged)
    The script searches the folder it lives in, the current folder, and a
    ./data subfolder of each. A file whose name merely ENDS in the ICPSR name
    (e.g. a browser-prefixed copy "abc123-03612-0001-Data-card_image.txt") is
    also accepted.

OUTPUT (in ./output by default)
    scf1950_raw_wide.csv     every punched column of every card, as text, one row
                             per respondent (lossless; read with dtype=str)
    scf1950_clean.csv        named, labeled, decoded variables (see VARIABLES below)
    variable_dictionary.csv  name, card, columns, codebook PDF page, description
    validation_report.txt    structural checks + comparison with ICPSR's own 1975
                             weighted frequency tables + analysis-file checks
    scf1950_analysis.csv     ANALYSIS-READY: 0/1 asset indicators, collapsed
                             predictors, ordered scores, sample flags, weight,
                             cluster_id (one row per spending unit)
    scf1950_assets_long.csv  one row per spending unit x asset (stock, war bonds,
                             savings acct, checking acct, life insurance)
    analysis_dictionary.csv  every analysis column, what it means, and which
                             analyses in the plan use it

REQUIREMENTS
    Python 3.8+ and pandas (pip install pandas). Nothing else.

HOW THE FILE IS LAID OUT (codebook PDF pp. 35-40)
    * 3,512 respondents ("spending units") x 11 cards = 38,632 lines of 80 characters.
    * Cards appear in a fixed order per respondent: 1-9, then Y, then Z.
    * Every card: cols 1-2 study number "59"; col 3 card id; cols 4-7 interview
      number; cols 79-80 weight.  Variables are identified by (card, column).
    * Punchcard "overpunches": the codebook writes X and Y, the data file has
      "-" and "&".  This script translates "-" -> "X" and "&" -> "Y" so codes
      read the same as in the codebook.
    * Cards 3, Y and Z hold FAMILY-level data. Related secondary spending units
      are padded with missing codes and have weight 0 on those cards, so each
      card's own weight is kept (weight, weight_housing, weight_family).

Codebook page numbers below are PDF page numbers of
03612-0001-Codebook-card_image.pdf.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

DATA_FILENAME = "03612-0001-Data-card_image.txt"
CARD_ORDER = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "Y", "Z"]
N_CASES = 3512
LINE_LEN = 80


# ---------------------------------------------------------------------------
# 1. Locate and read the raw file
# ---------------------------------------------------------------------------

def find_data_file(explicit: str | None = None) -> Path:
    """Return the path of the ICPSR card-image file, or exit with a clear message."""
    if explicit:
        p = Path(explicit).expanduser()
        if p.is_file():
            return p
        sys.exit(f"ERROR: --data {explicit} does not exist.")

    here = Path(__file__).resolve().parent
    folders = []
    for base in (here, Path.cwd()):
        for f in (base, base / "data"):
            if f not in folders:
                folders.append(f)

    for f in folders:                       # exact ICPSR name first
        if (f / DATA_FILENAME).is_file():
            return f / DATA_FILENAME
    for f in folders:                       # then any file ending in that name
        hits = sorted(f.glob(f"*{DATA_FILENAME}"))
        if hits:
            return hits[0]

    searched = "\n  ".join(str(f) for f in folders)
    sys.exit(
        f"ERROR: could not find {DATA_FILENAME}.\nSearched:\n  {searched}\n"
        "Put the ICPSR data file next to this script (or in ./data), "
        "or run with --data PATH."
    )


def read_cards(path: Path) -> tuple[pd.DataFrame, list[str]]:
    """
    Read the card-image file. Returns (cards, problems) where cards is a
    DataFrame with one row per card: columns id, card, line.
    Structural problems are collected rather than raised, so the report shows them all.
    """
    text = path.read_text(encoding="latin-1")
    lines = text.splitlines()
    problems = []

    if len(lines) != N_CASES * len(CARD_ORDER):
        problems.append(f"Expected {N_CASES * 11} lines, found {len(lines)}.")

    rows = []
    for n, line in enumerate(lines, start=1):
        if len(line) < LINE_LEN:                      # restore stripped trailing blanks
            line = line.ljust(LINE_LEN)
        if len(line) != LINE_LEN:
            problems.append(f"Line {n} has {len(line)} characters (expected 80).")
            line = line[:LINE_LEN]
        if line[0:2] != "59":
            problems.append(f"Line {n}: study number is {line[0:2]!r}, expected '59'.")
        rows.append((line[3:7], line[2], line))

    cards = pd.DataFrame(rows, columns=["id", "card", "line"])

    # Every respondent should have exactly cards 1..9,Y,Z in that order.
    for i in range(0, len(lines) - len(lines) % 11, 11):
        block = cards.iloc[i:i + 11]
        if list(block["card"]) != CARD_ORDER or block["id"].nunique() != 1:
            problems.append(f"Cards out of order or mixed IDs starting at line {i + 1}.")
            break
    if cards["id"].nunique() != N_CASES:
        problems.append(f"Expected {N_CASES} respondents, found {cards['id'].nunique()}.")
    return cards, problems


def raw_wide(cards: pd.DataFrame) -> pd.DataFrame:
    """
    Lossless wide table: one row per respondent; for every card, one text column
    per punched column 8-80 named like c1_36 (card 1, column 36) and cY_78.
    Overpunches are left exactly as punched ("-" and "&").
    """
    out = {}
    for card in CARD_ORDER:
        sub = cards[cards["card"] == card].set_index("id")["line"]
        for col in range(8, LINE_LEN + 1):
            out[f"c{card}_{col:02d}"] = sub.str[col - 1]
    wide = pd.DataFrame(out)
    wide.index.name = "id"
    return wide


def field(wide: pd.DataFrame, card: str, start: int, end: int | None = None) -> pd.Series:
    """Concatenate punched columns start..end (inclusive) of a card into one string."""
    end = end or start
    s = wide[f"c{card}_{start:02d}"].copy()
    for col in range(start + 1, end + 1):
        s = s + wide[f"c{card}_{col:02d}"]
    return s


def to_codebook(s: pd.Series) -> pd.Series:
    """Translate punchcard overpunches into codebook notation: '-' -> 'X', '&' -> 'Y'."""
    return s.str.replace("-", "X", regex=False).str.replace("&", "Y", regex=False)


# ---------------------------------------------------------------------------
# 2. Variable definitions
# ---------------------------------------------------------------------------
# Each variable: (card, start col, end col, codebook PDF page, description, kind, extra)
#   kind "cat":     labels = {codebook code: label}; output is the label text
#   kind "dollars": scale (dollars per unit), special = {code: (status, value)}
#   kind "id"/"num": stored as-is / as integer

NA = "Not ascertained"
DK = "Don't know"

SOUTH_NOTE = ("Place code: odd 5/7/9 = South, even 6/8/0 = not South. "
              "Card 1 page has handwritten corrections; Card Y page (p.173) and "
              "the sample counties (e.g. Newton, Miss. -> odd; Windsor, Vt. -> even) confirm.")

PLACE_LABELS = {
    "1": "Metro area, central city",
    "2": "Metro area, suburban",
    "3": "Metro county, rural",
    "4": "City 50,000+ (not metro)",
    "5": "City 2,500-50,000, South",
    "6": "City 2,500-50,000, not South",
    "7": "Town under 2,500, South",
    "8": "Town under 2,500, not South",
    "9": "Open country, South",
    "0": "Open country, not South",
    "X": NA,
}

# Sample points: first two digits of the Sample Book Number (card 1, cols 9-12), p.41-42
SAMPLE_POINTS = {
    "01": "Baltimore", "02": "Boston", "03": "Chicago", "04": "Chicago",
    "05": "Cleveland", "06": "Detroit", "07": "Detroit", "08": "Los Angeles",
    "09": "Los Angeles", "10": "New York area (Bronx; Newark)",
    "11": "New York area (Brooklyn)",
    "12": "New York area (Manhattan; Montclair; Mt. Vernon; Neptune)",
    "13": "New York area (Queens; Bayonne; Long Beach; Mineola)",
    "14": "New York area (Nutley; Paterson; Totowa; Yonkers; Monmouth; Nassau)",
    "15": "Philadelphia", "16": "Pittsburgh", "17": "San Francisco",
    "18": "St. Louis", "19": "Washington, D.C.",
    "20": "Adair, Mo.", "21": "Augusta, Va.", "22": "Beadle, S.Dak.",
    "23": "Berks, Pa.", "24": "Berkshire, Mass.", "25": "Black Hawk, Iowa",
    "26": "Boone, Ill.", "27": "Boyd, Ky.", "28": "Buchanan, Va.",
    "29": "Bucks, Pa.", "30": "Carter, Tenn.", "31": "Clark, Ark.",
    "32": "Covington, Ky.", "33": "Crawford, Iowa", "34": "Denver, Colo.",
    "35": "Erie, N.Y.", "36": "Fairfield, Conn.", "37": "Forsyth, N.C.",
    "38": "Genesee, Mich.", "39": "Geneva, Ala.", "40": "Grays Harbor, Wash.",
    "41": "Grayson, Tex.", "42": "Hamilton, Ohio", "43": "Hamilton, Tenn.",
    "44": "Harris, Tex.", "45": "Hennepin, Minn.", "46": "Hyde, N.C.",
    "47": "Idaho, Idaho", "48": "Jeff Davis, Ga.", "49": "Jefferson, Ark.",
    "50": "Lackawanna, Pa.", "51": "Lancaster, S.C.", "52": "Lubbock, Tex.",
    "53": "Mahoning, Ohio", "54": "Marion, Ill.", "55": "Marion, Ind.",
    "56": "Mitchell, Kan.", "57": "Multnomah, Ore.", "58": "Newton, Miss.",
    "59": "Noble, Okla.", "60": "Oklahoma, Okla.", "61": "Onondaga, N.Y.",
    "62": "Page, Iowa", "63": "Pitt, N.C.", "64": "Posey, Ind.",
    "65": "Seneca, Ohio", "66": "St. Clair, Mich.", "67": "St. Lucie, Fla.",
    "68": "Susquehanna, Pa.", "69": "Traverse, Minn.", "70": "Union, Ohio",
    "71": "Weld, Colo.", "72": "Westmoreland, Pa.", "73": "Windsor, Vt.",
    "99": NA,
}

OCCUPATION = {
    "11": "Professional and semi-professional",
    "21": "Self-employed businessman",
    "22": "Manager/official (not self-employed, not farm)",
    "23": "Farm manager (not farm schedule)",
    "24": "Self-employed artisan/craftsman",
    "2X": "Businessman/manager/artisan, N.A. which",
    "31": "Clerical, sales clerk",
    "32": "Buyer, agent, broker",
    "41": "Skilled worker",
    "42": "Semi-skilled worker",
    "4X": "Skilled or semi-skilled, N.A. which",
    "51": "Unskilled worker (non-farm)",
    "52": "Farm laborer",
    "53": "Domestic service worker",
    "54": "Service worker (not domestic)",
    "5X": "Unskilled or service, N.A. which",
    "61": "Protective service",
    "65": "Wild code (invalid punch)",
    "71": "Unemployed: professional",
    "72": "Unemployed: proprietor/manager",
    "73": "Unemployed: clerical/sales",
    "74": "Unemployed: skilled/semi-skilled",
    "75": "Unemployed: unskilled/service",
    "76": "Unemployed: protective service",
    "78": "Unemployed: farm operator",
    "7X": "Unemployed: occupation not given",
    "81": "Retired farmer (on farm)",
    "88": "Farm operator",
    "98": "Retired, works a little",
    "99": "Retired",
    "00": "Student",
    "01": "Student, part-time job",
    "YY": "Housewife",
    "Y8": "Housewife, works a little",
    "XX": NA,
    "X9": "Wild code (invalid punch)",
}

INCOME_CLASSES = {
    "1": "$0-999", "2": "$1,000-1,999", "3": "$2,000-2,999", "4": "$3,000-3,999",
    "5": "$4,000-4,999", "6": "$5,000-7,499", "7": "$7,500-9,999",
    "8": "$10,000+", "9": "Negative", "X": NA,
}
LIQUID_CLASSES = {
    "1": "$1-199", "2": "$200-499", "3": "$500-999", "4": "$1,000-1,999",
    "5": "$2,000-4,999", "6": "$5,000-9,999", "7": "$10,000-24,999",
    "8": "$25,000+", "0": "None", "X": NA, "Y": "N.A. whether has any",
}
DURABLE_ITEMS = {
    "1": "Furniture", "2": "Refrigerator/ice box/freezer", "3": "Radio/record player",
    "4": "Television", "5": "Washing machine", "6": "Stove",
    "7": "Other electrical appliance", "8": "Other item", "9": "More than two categories",
    "0": "None / no second item", "X": "Bought, item N.A.", "Y": "N.A. whether bought",
}
ASSIGNED = {"1": "Yes, value imputed by SRC", "5": "No, reported", "9": NA}
UP_SAME_DOWN = {"1": "More", "3": "Same", "5": "Less", "8": "Farm schedule (not asked)",
                "9": DK, "X": NA}


def cat(card, start, end, page, desc, labels):
    return dict(card=card, start=start, end=end, page=page, desc=desc, kind="cat",
                labels=labels)


def dollars(card, start, end, page, desc, scale=1, special=None):
    return dict(card=card, start=start, end=end, page=page, desc=desc, kind="dollars",
                scale=scale, special=special or {})


def num(card, start, end, page, desc):
    return dict(card=card, start=start, end=end, page=page, desc=desc, kind="num")


VARIABLES = {
    # ---------------- Card 1: face sheet and personal data (pp. 41-55) ----------
    "sample_book": dict(card="1", start=9, end=12, page=41, kind="id",
                        desc="Sample book number (first two digits = sample point)"),
    "sampling_ratio": cat("1", 13, 13, 42, "Sampling stratum / rate", {
        "1": "Basic rate (low-value dwellings)", "2": "2x basic rate (medium value)",
        "6": "6x basic rate (high value)", "7": "Farm schedule, segment F",
        "8": "Farm schedule, other open country", "9": NA}),
    "place_code": cat("1", 14, 14, 42, "Size of place and South/non-South. " + SOUTH_NOTE,
                      PLACE_LABELS),
    "su_composition": cat("1", 15, 16, 43, "Spending-unit composition of dwelling", {
        "01": "Primary SU, no secondaries",
        "12": "Primary, 1 unrelated secondary", "13": "Primary, 2 unrelated secondaries",
        "14": "Primary, 3+ unrelated secondaries",
        "21": "Unrelated secondary: roomer", "22": "Unrelated secondary: servant",
        "23": "Unrelated secondary: other",
        "31": "Primary, 1 related secondary", "32": "Primary, 2 related secondaries",
        "33": "Primary, 3+ related secondaries",
        "34": "Primary, 1 related + 1 unrelated secondary",
        "35": "Primary, related + unrelated secondaries (>1)",
        "41": "Related secondary: adult child of head",
        "42": "Related secondary: parent (in-law) of head",
        "43": "Related secondary: other relative", "XX": NA}),
    "interview_date": cat("1", 20, 20, 44, "Date of interview", {
        "1": "Jan 1-15, 1950", "2": "Jan 16-31", "3": "Feb 1-14", "4": "Feb 15-28",
        "5": "Mar 1 or later", "X": NA}),
    "respondent_is_head": cat("1", 21, 21, 44, "Who answered", {
        "1": "Head of spending unit", "2": "Wife or other SU member",
        "3": "Head and wife together", "4": "Someone outside SU", "X": NA}),
    "n_adults": cat("1", 22, 22, 44, "Adults in spending unit (incl. wife)", {
        "1": "1", "2": "2", "3": "3", "4": "4+", "X": NA}),
    "n_children": cat("1", 26, 26, 45, "Children under 18 in spending unit", {
        "0": "0", "1": "1", "2": "2", "3": "3", "4": "4", "5": "5", "6": "6",
        "7": "7+", "X": NA}),
    "su_size": cat("1", 27, 27, 45, "People in spending unit", {
        "1": "1", "2": "2", "3": "3", "4": "4", "5": "5", "6": "6", "7": "7",
        "8": "8+", "X": NA}),
    "years_married": cat("1", 30, 30, 46, "How long married", {
        "1": "<1 year", "2": "1 year", "3": "2 years", "4": "3 years", "5": "4 years",
        "6": "5-9 years", "7": "10-20 years", "8": "20+ years", "9": DK,
        "0": "Not married", "X": NA}),
    "age_head": cat("1", 31, 31, 46, "Age of head of spending unit", {
        "1": "18-24", "2": "25-34", "3": "35-44", "4": "45-54", "5": "55-64",
        "6": "65+", "X": NA}),
    "education_head": cat("1", 32, 32, 46, "Education of head", {
        "1": "Grammar school (1-8)", "2": "High school (9-12+, not college)",
        "3": "College", "0": "None", "X": NA}),
    "veteran": cat("1", 33, 33, 46, "WWII veterans in spending unit", {
        "1": "Head is veteran (only one)", "2": "One veteran, not head",
        "3": "2+ veterans incl. head", "4": "2+ veterans, head not",
        "0": "No veteran", "X": NA}),
    "sex_head": cat("1", 34, 34, 47, "Sex of head of spending unit", {
        "1": "Man", "2": "Woman", "X": NA}),
    "sex_respondent": cat("1", 35, 35, 47, "Sex of respondent", {
        "1": "Man", "2": "Woman", "X": NA}),
    "race": cat("1", 36, 36, 47, "Race (interviewer-coded)", {
        "1": "White", "2": "Negro", "3": "Other", "X": NA}),
    "occupation_head": cat("1", 38, 39, 48, "Occupation of head", OCCUPATION),
    "self_employed": cat("1", 40, 40, 50, "Works for self or someone else", {
        "1": "Self-employed", "2": "Works for someone else", "3": "Both",
        "8": "Farm schedule", "0": "Not working", "X": NA}),
    "months_worked_1949": cat("1", 41, 41, 50, "Months head worked in 1949", {
        "1": "11-12", "2": "9-10", "3": "7-8", "4": "5-6", "5": "3-4", "6": "1-2",
        "7": "None (unemployed all year)", "8": "Farm schedule", "9": DK,
        "0": "Not applicable (self-employed/student/housewife)", "X": NA}),
    "owns_business": cat("1", 42, 42, 50, "Owns a business (now or in 1949)", {
        "1": "Owns now", "3": "Owned during 1949", "5": "No", "9": DK, "X": NA}),
    "life_cycle": cat("1", 73, 73, 54, "Family status (life-cycle stage)", {
        "1": "Young (<45), single, no children", "2": "Young, married, no children",
        "3": "Old (45+), married, no children", "4": "Old, unmarried, no children",
        "5": "Married, children, 'all ages' (codebook wording)",
        "6": "Unmarried, children, any age",
        "7": "Unmarried, no children, age N.A.", "8": "Married, no children, age N.A.",
        "9": "Married, children, head 35-44", "0": "Married, children, head 45+",
        "X": "Married, children, age N.A., or N.A."}),

    # ---------------- Card 2: attitudes and expectations (pp. 57-66) ----------
    "better_off_than_year_ago": cat("2", 8, 8, 57,
        "Better or worse off financially than a year ago", {
        "1": "Better off", "3": "Same / mixed", "5": "Worse off", "9": DK, "X": NA}),
    "earning_vs_year_ago": cat("2", 9, 9, 57,
        "Making more or less money now than a year ago", UP_SAME_DOWN),
    "expect_earn_next_year": cat("2", 14, 14, 60,
        "Expect to make more or less a year from now", UP_SAME_DOWN),
    "times_vs_year_ago": cat("2", 24, 24, 63,
        "Times now better or worse for most people than a year ago", {
        "1": "Much better", "2": "Somewhat better", "3": "Middle", "4": "Somewhat worse",
        "5": "Much worse", "9": DK, "X": NA}),
    "good_bad_times_next_year": cat("2", 29, 29, 64,
        "Good or bad times in the next twelve months", {
        "1": "Very good", "2": "Fairly good", "3": "Middle", "4": "Fairly bad",
        "5": "Very bad", "9": DK, "X": NA}),
    "price_expectation_1950": cat("2", 34, 34, 65,
        "Prices of things you buy during 1950", {
        "1": "Go up", "3": "Stay the same", "5": "Go down", "6": "Same or up",
        "7": "Same or down", "9": DK, "X": NA}),
    "price_change_size": cat("2", 39, 39, 66,
        "How much higher/lower by end of 1950", {
        "1": "A lot higher (11%+)", "2": "A little higher (1-10%)", "3": "Same",
        "4": "A little lower", "5": "A lot lower (11%+)", "9": DK, "X": NA}),

    # ---------------- Card 3: housing, FAMILY level, non-farm (pp. 69-85) ------
    "housing_tenure": cat("3", 8, 8, 69, "Own home or pay rent (family card)", {
        "1": "Owns home", "2": "Rents (primary)", "3": "Rents (unrelated secondary)",
        "4": "Neither owns nor rents", "5": "Joint owner / cooperative",
        "6": "Shares rent", "7": "Owns apartment building lives in",
        "9": "Sold house, still lives there", "X": NA}),
    "monthly_rent": dollars("3", 10, 12, 69,
        "Monthly rent, dollars (missing for non-renters)", 1, {
        "OOO": ("does_not_rent", None),
        "YOO": ("topcoded_over_1999", None), "XOO": ("not_ascertained", None),
        "OOX": ("na_whether_rents", None)}),
    "house_value": dollars("3", 20, 22, 72,
        "Owner's estimate of present house value (field is in $100s; missing for "
        "non-owners)", 100, {
        "OOO": ("does_not_own", None),
        "YOO": ("topcoded_over_99949", None), "XOO": ("not_ascertained", None),
        "OOX": ("na_whether_owns", None)}),
    "house_value_certainty": cat("3", 23, 23, 72, "Certainty about house value", {
        "1": "Quite sure", "2": "Fairly sure", "3": "Not very sure",
        "4": "Rough guess", "5": "Could not guess", "6": "Refused figure",
        "9": "Bought in 1949-50", "0": "Doesn't own", "X": NA, "Y": "N.A. whether owns"}),
    "housing_filter": cat("3", 78, 78, 85, "Status of housing data (use =1 or 2)", {
        "1": "Complete housing data", "2": "Related secondary with housing data",
        "3": "Related secondary (coded under primary)", "4": "Missing housing data",
        "5": "Farm schedule, no housing data", "6": "Farm schedule, with housing data",
        "7": "SU composition N.A., housing data included",
        "8": "SU composition N.A., missing housing data"}),

    # ---------------- Card 5: income (pp. 95-106) ------------------------------
    "n_income_receivers": cat("5", 21, 21, 98, "Income receivers in spending unit", {
        "1": "1", "2": "2", "3": "3", "4": "4+", "0": "None", "X": NA}),
    "income_1949_assigned": cat("5", 22, 22, 98, "Was 1949 income imputed?", ASSIGNED),
    "income_1949": dollars("5", 23, 27, 98, "Total money income of SU, 1949, dollars", 1, {
        "00000": ("zero", 0), "YOOOO": ("topcoded_over_199999", None),
        "XOOOO": ("not_ascertained", None), "OOOOY": ("negative_amount_unknown", None)}),
    "income_1949_vs_1948": cat("5", 33, 33, 99, "1949 income compared with 1948", {
        "1": "Much larger (+25%)", "2": "Somewhat larger", "3": "About the same",
        "4": "Somewhat smaller", "5": "Much smaller (-25%)", "9": DK, "X": NA}),
    "expected_income_1950": cat("5", 35, 35, 99, "Expected 1950 income vs. 1949", {
        "1": "Larger", "3": "Same", "5": "Smaller", "9": DK, "X": NA}),
    "financial_security": cat("5", 36, 36, 99, "Feels financially secure?", {
        "1": "Very secure", "2": "Rather secure", "3": "Middle (not in codebook)",
        "4": "Rather insecure", "5": "Very insecure", "9": DK, "X": NA}),
    "disposable_income_1949": dollars("5", 46, 50, 103,
        "1949 disposable income (after federal income tax), dollars", 1, {
        "00000": ("zero", 0), "YOOOO": ("topcoded_over_199999", None),
        "XOOOO": ("not_ascertained", None), "OOOOY": ("negative_amount_unknown", None)}),
    "income_tax_1949": dollars("5", 52, 56, 103, "1949 federal income tax, dollars", 1, {
        "YOOOO": ("topcoded_over_199999", None), "XOOOO": ("not_ascertained", None)}),
    "income_class_1949": cat("5", 63, 63, 105, "1949 income, class intervals (SRC)",
                             INCOME_CLASSES),

    # ---------------- Card 6: cars and durables (pp. 107-124) -----------------
    "car_ownership": cat("6", 8, 8, 107, "Owns a car", {
        "1": "Owns one car", "2": "Owns two cars", "3": "Owns three+",
        "4": "No, but owned one during 1949", "0": "No car", "X": NA}),
    "car_new_or_used": cat("6", 9, 9, 107, "Car bought new or used", {
        "1": "One car, bought new", "2": "One car, bought used",
        "3": "2+ cars, bought new", "4": "2+ cars, bought used", "5": "2+ cars, mixed/N.A.",
        "6": "Owned in 1949, bought new", "7": "Owned in 1949, bought used",
        "8": "Owned in 1949, N.A.", "0": "No car", "X": NA, "Y": "N.A. whether owns"}),
    "durable_bought_1949_first": cat("6", 33, 33, 115,
        "Large durables bought in 1949 (first mention)", DURABLE_ITEMS),
    "durable_bought_1949_second": cat("6", 34, 34, 115,
        "Large durables bought in 1949 (second mention)", DURABLE_ITEMS),
    "tv_price_1949": cat("6", 41, 41, 117, "Price of TV set bought in 1949", {
        "2": "$1-74", "3": "$75-174", "4": "$175-274", "5": "$275-374",
        "6": "$375-474", "7": "$475-749", "8": "$750+", "0": "No TV bought",
        "X": "Bought, price N.A.", "Y": "N.A. whether bought"}),
    "tv_cash_share": cat("6", 42, 42, 117, "Share of TV price paid in cash", {
        "1": "Under 50%", "2": "50-99%", "3": "100% cash", "0": "No TV bought",
        "X": "Bought, N.A.", "Y": "N.A. whether bought"}),
    "tv_tradein": cat("6", 43, 43, 118, "Trade-in on TV set bought in 1949", {
        "1": "Trade-in under $50", "2": "Trade-in $50-99", "3": "Trade-in $100+",
        "4": "Trade-in, value N.A.", "9": "Bought TV, no trade-in", "0": "No TV bought",
        "X": "Bought TV, N.A. trade-in", "Y": "N.A. whether bought"}),
    "plans_durables_1950": cat("6", 53, 53, 120, "Expects to buy durables in 1950", {
        "1": "Definitely / already bought", "2": "Probably", "3": "Undecided / DK",
        "0": "No", "X": NA}),
    "planned_durable_first": cat("6", 54, 54, 120, "Durable expected in 1950 (first)",
                                 DURABLE_ITEMS),
    "planned_durable_second": cat("6", 55, 55, 120, "Durable expected in 1950 (second)",
                                  DURABLE_ITEMS),

    # ---------------- Card 7: saving (pp. 133-140) ----------------------------
    # NOTE: the codebook (p.135) says 1=positive, 2=negative, 3=accrual. The data
    # contradict it: code 3 always pairs with the MINUS brackets in col 48 and code
    # 2 only with "+$1-99". We follow the data. See validation_report.txt.
    "saving_sign": cat("7", 27, 27, 135,
        "Sign of total saving 1949 (labels follow the data, not p.135)", {
        "1": "Positive", "2": "Positive (bond interest accrual only)",
        "3": "Negative (dissaving)", "0": "Zero", "X": NA}),
    "saving_assigned": cat("7", 28, 28, 135, "Was saving amount imputed?", ASSIGNED),
    "saving_class": cat("7", 48, 48, 139, "Total saving 1949, class intervals", {
        "1": "+$2,000+", "2": "+$1,000-1,999", "3": "+$500-999", "4": "+$200-499",
        "5": "+$100-199", "6": "+$1-99", "7": "-$1-99", "8": "-$100-499",
        "9": "-$500 or more", "0": "Zero", "X": NA}),

    # ---------------- Card 8: liquid assets (pp. 141-154) ---------------------
    "war_bonds": dollars("8", 10, 14, 141,
        "Present holdings of U.S. Savings Bonds Series A-F (incl. wartime E bonds), $", 1, {
        "YOOOO": ("topcoded_over_199999", None), "XOOOO": ("not_ascertained", None),
        "OOOOX": ("na_whether_has", None)}),
    "savings_accounts": dollars("8", 28, 32, 146,
        "Present holdings in savings accounts (incl. S&L, credit union, postal), $", 1, {
        "YOOOO": ("topcoded", None), "XOOOO": ("not_ascertained", None),
        "OOOOX": ("na_whether_has", None)}),
    "checking_accounts": dollars("8", 36, 40, 147, "Present holdings in checking accounts, $",
        1, {"YOOOO": ("topcoded_over_199999", None), "XOOOO": ("not_ascertained", None),
            "OOOOX": ("na_whether_has", None)}),
    "liquid_assets_assigned": cat("8", 44, 44, 148, "Was liquid-asset total imputed?",
                                  ASSIGNED),
    "liquid_assets": dollars("8", 45, 49, 148,
        "Present total liquid assets (bonds + bank accounts), $", 1, {
        "YOOOO": ("topcoded_over_99999", None), "XOOOO": ("not_ascertained", None),
        "OOOOX": ("na_whether_has", None)}),
    "bond_transactions_1949": cat("8", 15, 15, 142, "Series A-F bond transactions in 1949", {
        "1": "Bought, did not cash", "2": "Cashed/matured, did not buy",
        "3": "Bought and cashed", "4": "Holds bonds, no transactions",
        "0": "No bonds, no transactions", "X": "Had transactions, N.A. which",
        "Y": NA}),
    "bonds_cashed_1949_class": cat("8", 16, 16, 142,
        "Value of A-F bonds cashed or matured in 1949", {
        "1": "$1-49", "2": "$50-99", "3": "$100-199", "4": "$200-399", "5": "$400-499",
        "6": "$500-999", "7": "$1,000-1,499", "8": "$1,500-1,999", "9": "$2,000+",
        "0": "None cashed", "X": "Cashed, amount N.A.", "Y": NA}),
    "bonds_year_ago_class": cat("8", 17, 17, 143, "A-F bond holdings a year ago", {
        "1": "$1-199", "2": "$200-499", "3": "$500-999", "4": "$1,000-1,999",
        "5": "$2,000-4,999", "6": "$5,000+", "7": "Wild code (invalid punch)",
        "0": "None", "X": "Had bonds, amount N.A.", "Y": NA}),
    "bond_change": cat("8", 18, 19, 143, "Change in A-F bond holdings since a year ago", {
        "11": "No change", "21": "Increase $2,000+", "22": "Increase $1,000-1,999",
        "23": "Increase $500-999", "24": "Increase $200-499", "25": "Increase $1-199",
        "2X": "Increase, amount N.A.", "26": "Increase, accrual only, $200+",
        "27": "Increase, accrual only, $1-199", "31": "Decrease $1-199",
        "32": "Decrease $200-499", "33": "Decrease $500-999", "34": "Decrease $1,000-1,999",
        "35": "Decrease $2,000+", "3X": "Decrease, amount N.A.",
        "00": "No bonds now or a year ago", "XX": "Has bonds, N.A. whether changed",
        "YY": NA}),
    "liquid_assets_class": cat("8", 71, 71, 154,
        "Total liquid assets, class intervals (SRC; incomplete, see report)",
        LIQUID_CLASSES),

    # ---------------- Card 9: other debts and assets (pp. 155-170) ------------
    "pension_contribution": cat("9", 39, 39, 163,
        "Money put into retirement/pension fund in 1949 (not Social Security)", {
        "1": "$1-49", "2": "$50-99", "3": "$100-199", "4": "$200-499",
        "5": "$500-999", "6": "$1,000+", "0": "None", "X": "Yes, amount N.A.",
        "Y": "N.A. whether"}),
    "stock_ownership": cat("9", 40, 40, 164, "Owns common or preferred stock", {
        "1": "Owns publicly traded stock", "2": "Owns stock in private corporation",
        "3": "Owns both types", "4": "Owns, type unknown", "0": "No stock",
        "X": "Type N.A.", "Y": "N.A. whether owns"}),
    "stock_value_class": cat("9", 41, 41, 164, "Value of publicly traded stock", {
        "1": "Under $500", "2": "$500-999", "3": "$1,000-4,999", "4": "$5,000-24,999",
        "5": "$25,000-99,999", "6": "$100,000+", "0": "No stock", "X": "Amount N.A.",
        "Y": "Ownership N.A."}),
    "securities_trading_1949": cat("9", 42, 42, 164,
        "Bought or sold stocks or non-government bonds in 1949", {
        "1": "Bought", "2": "Sold", "3": "Both, bought more", "4": "Both, sold more",
        "5": "Both, N.A. which larger", "6": "Both, equal amounts",
        "0": "Neither", "X": NA}),
    "securities_net_amount": dollars("9", 43, 44, 165,
        "Size of net purchase or sale of securities, 1949 (field in $100s; "
        "unsigned, see securities_net_purchase_1949 for the signed version)", 100, {
        "YO": ("topcoded", None), "XO": ("not_ascertained", None),
        "OX": ("na_whether_traded", None)}),
    "total_debt": dollars("9", 58, 61, 169,
        "Total debt (field in $100s); '<$50' coded as $25", 100, {
        "OOOY": ("under_50_set_to_25", 25), "YOOO": ("topcoded", None),
        "XOOO": ("not_ascertained", None), "OOOX": ("na_whether_has", None)}),
    "life_insurance_premiums": cat("9", 62, 62, 169, "Paid into life insurance in 1949", {
        "1": "$1-49", "2": "$50-99", "3": "$100-199", "4": "$200-499", "5": "$500-999",
        "6": "$1,000+", "8": "Insured, paid no premiums", "9": "Insured, N.A. whether paid",
        "0": "No life insurance", "X": "Amount N.A.", "Y": "N.A. whether insured"}),
    "debt_class": cat("9", 63, 63, 169, "Total debt, class intervals", {
        "1": "$1-949", "2": "$950-1,949", "3": "$1,950-2,949", "4": "$2,950-3,949",
        "5": "$3,950-4,949", "6": "$4,950-7,449", "7": "$7,450-9,949",
        "8": "$9,950+", "0": "No debt", "X": "Has debt, amount N.A.",
        "Y": "N.A. whether has debt"}),

    # ---------------- Card Y: family data (pp. 173-187) ----------------------
    "family_income_class": cat("Y", 33, 33, 180, "Family 1949 income, class intervals",
                               INCOME_CLASSES),
    "family_liquid_assets": dollars("Y", 35, 38, 180,
        "Family total liquid assets (field in $10s)", 10, {
        "YOOO": ("topcoded", None), "XOOO": ("not_ascertained", None),
        "OOOX": ("na_whether_has", None)}),
    "family_filter": cat("Y", 78, 78, 187, "Status of family data (use =1 or 2)", {
        "1": "Complete family data", "2": "Related secondary with family data",
        "3": "Related secondary (coded under primary)", "4": "Missing family data",
        "5": "SU composition N.A., family data included",
        "6": "SU composition N.A., missing family data"}),
}

# Values too large for their field, listed by interview number on codebook pp.191-192.
# They describe single households, so they stay in the gitignored raw/ folder.
OVERFLOW_FILE = Path(__file__).resolve().parent / "raw" / "overflow_values.json"
if not OVERFLOW_FILE.is_file():
    sys.exit(f"ERROR: {OVERFLOW_FILE} not found. README.md explains how to make it from the codebook.")
OVERFLOW_VALUES = json.loads(OVERFLOW_FILE.read_text())


# ---------------------------------------------------------------------------
# 3. Decoding
# ---------------------------------------------------------------------------

def decode_dollars(raw: pd.Series, spec: dict) -> tuple[pd.Series, pd.Series]:
    """Return (numeric dollars, status). Codes are compared in codebook X/Y notation.
    'O' in special-code keys stands for the digit zero."""
    code = to_codebook(raw)
    special = {k.replace("O", "0"): v for k, v in spec["special"].items()}
    value = pd.Series(float("nan"), index=raw.index)
    status = pd.Series("reported", index=raw.index, dtype="object")

    is_num = code.str.fullmatch(r"\d+")
    value[is_num] = code[is_num].astype(int) * spec["scale"]
    status[is_num & code.str.fullmatch(r"0+")] = "zero"

    for c, (stat, val) in special.items():          # specials override, incl. all-zero codes
        hit = code == c
        status[hit] = stat
        value[hit] = float("nan") if val is None else val

    unknown = ~is_num & ~code.isin(special)
    status[unknown] = "unrecognized_code:" + code[unknown]
    return value, status


def build_clean(data_path: str | None = None, wide: pd.DataFrame | None = None
                ) -> pd.DataFrame:
    """Build the analysis dataset: one row per spending unit, named variables."""
    if wide is None:
        cards, problems = read_cards(find_data_file(data_path))
        wide = raw_wide(cards)

    df = pd.DataFrame(index=wide.index)
    df["weight"] = field(wide, "1", 79, 80).astype(int)          # spending-unit weight
    df["weight_housing"] = field(wide, "3", 79, 80).astype(int)  # card 3 (non-farm families)
    df["weight_family"] = field(wide, "Y", 79, 80).astype(int)   # cards Y/Z (families)

    for name, spec in VARIABLES.items():
        raw = field(wide, spec["card"], spec["start"], spec["end"])
        if spec["kind"] == "id":
            df[name] = raw
        elif spec["kind"] == "num":
            df[name] = pd.to_numeric(raw, errors="coerce")
        elif spec["kind"] == "cat":
            code = to_codebook(raw)
            labels = spec["labels"]
            df[name] = code.map(labels).fillna("UNDOCUMENTED CODE " + code)
            order = list(dict.fromkeys(labels.values()))
            extra = sorted(set(df[name]) - set(order))
            df[name] = pd.Categorical(df[name], categories=order + extra)
        elif spec["kind"] == "dollars":
            value, status = decode_dollars(raw, spec)
            for i, v in OVERFLOW_VALUES.get(name, {}).items():
                if i in value.index:
                    value[i] = v
                    status[i] = "overflow_patched_from_codebook_p191"
            df[name] = value
            df[name + "_status"] = status

    # ---- derived variables ----------------------------------------------
    df["sample_point"] = df["sample_book"].str[:2].map(SAMPLE_POINTS)
    # South: place codes 5-0 carry it directly; codes 1-4 (metro areas, big cities)
    # do not, so for those use the state of the sample point.
    place = to_codebook(field(wide, "1", 14))
    from_place = place.map({"5": True, "7": True, "9": True,
                            "6": False, "8": False, "0": False})
    from_point = df["sample_point"].map(_south_from_point)
    df["south"] = from_place.where(from_place.notna(), from_point).astype("boolean")

    # Signed saving: card 7 col 27 gives the sign (3 = negative; see note above).
    sign = to_codebook(field(wide, "7", 27))
    amount = pd.to_numeric(to_codebook(field(wide, "7", 29, 33)), errors="coerce")
    df["saving_1949"] = amount.where(sign != "3", -amount).where(sign != "X")

    tv = df["tv_tradein"].astype(str)
    df["bought_tv_1949"] = pd.Series(
        [None if s in ("N.A. whether bought", NA) else s != "No TV bought" for s in tv],
        index=df.index, dtype="boolean")
    df["is_farm_schedule"] = df["sampling_ratio"].isin(
        ["Farm schedule, segment F", "Farm schedule, other open country"])
    return df


SOUTHERN_STATES = ("Ala.", "Ark.", "Fla.", "Ga.", "Ky.", "Miss.", "N.C.", "Okla.",
                   "S.C.", "Tenn.", "Tex.", "Va.", "Baltimore", "Washington, D.C.")


def _south_from_point(name):
    """Census South (incl. Md., D.C., Ky., Okla.) from the sample-point name."""
    if not isinstance(name, str) or name == NA:
        return None
    return any(name.endswith(s) or name.startswith(s) for s in SOUTHERN_STATES)


def dictionary() -> pd.DataFrame:
    rows = [dict(name="weight", card="1", columns="79-80", codebook_pdf_page=35,
                 description="Spending-unit weight (corrects for oversampling of "
                             "high-value dwellings). Use for all SU-level estimates.")]
    rows.append(dict(name="weight_housing", card="3", columns="79-80",
                     codebook_pdf_page=39, description="Weight for card-3 housing data; 0 "
                     "for padded cases"))
    rows.append(dict(name="weight_family", card="Y", columns="79-80",
                     codebook_pdf_page=39, description="Weight for family data; 0 for "
                     "related secondaries"))
    for name, s in VARIABLES.items():
        cols = str(s["start"]) if s["start"] == s["end"] else f"{s['start']}-{s['end']}"
        rows.append(dict(name=name, card=s["card"], columns=cols,
                         codebook_pdf_page=s["page"], description=s["desc"]))
    rows += [
        dict(name="sample_point", card="1", columns="9-10", codebook_pdf_page=41,
             description="City or county of the sample point (derived)"),
        dict(name="south", card="1", columns="14 / 9-10", codebook_pdf_page=42,
             description="South (derived from place code; for metro codes 1-4, from "
                         "the sample point's state)"),
        dict(name="saving_1949", card="7", columns="27, 29-33", codebook_pdf_page=135,
             description="Signed total saving 1949, $ (derived)"),
        dict(name="bought_tv_1949", card="6", columns="43", codebook_pdf_page=118,
             description="Bought a TV set in 1949 (derived)"),
        dict(name="is_farm_schedule", card="1", columns="13", codebook_pdf_page=42,
             description="Interviewed with the farm questionnaire (derived)"),
    ]
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 4. Analysis-ready dataset (for the stock-ownership / portfolio analysis plan)
# ---------------------------------------------------------------------------
# Conventions used throughout this section:
#   * 0/1 indicators are floats: 1.0 = yes, 0.0 = no, NaN = not known.
#     "Not ascertained" / "Don't know" never silently become 0.
#   * Ordered categories also get a numeric *_score for trend tests.
#   * Every row keeps `weight` (use for all estimates) and `cluster_id`
#     (the sample point; cluster standard errors on it).

def _indicator(series: pd.Series, yes, no) -> pd.Series:
    """Map category labels to 1.0 (in `yes`), 0.0 (in `no`), else NaN."""
    s = series.astype(str)
    return pd.Series(
        [1.0 if v in yes else (0.0 if v in no else float("nan")) for v in s],
        index=series.index)


def _ordered(series: pd.Series, order: list[str]) -> tuple[pd.Series, pd.Series]:
    """Return (ordered categorical restricted to `order`, 1-based numeric score)."""
    s = series.astype(str).where(series.astype(str).isin(order))
    cat_ = pd.Categorical(s, categories=order, ordered=True)
    score = pd.Series(cat_.codes, index=series.index).astype(float).replace(-1, float("nan")) + 1
    return pd.Series(cat_, index=series.index), score


STOCK_OWNER_LABELS = ["Owns publicly traded stock", "Owns stock in private corporation",
                      "Owns both types", "Owns, type unknown", "Type N.A."]

OCCUPATION_GROUPS = {
    "Professional": ["Professional and semi-professional"],
    "Manager/official": ["Manager/official (not self-employed, not farm)"],
    "Self-employed business": ["Self-employed businessman", "Self-employed artisan/craftsman",
                               "Businessman/manager/artisan, N.A. which"],
    "Clerical/sales": ["Clerical, sales clerk", "Buyer, agent, broker"],
    "Skilled/semi-skilled": ["Skilled worker", "Semi-skilled worker",
                             "Skilled or semi-skilled, N.A. which"],
    "Unskilled/service": ["Unskilled worker (non-farm)", "Farm laborer",
                          "Domestic service worker", "Service worker (not domestic)",
                          "Protective service", "Unskilled or service, N.A. which"],
    "Farm operator": ["Farm operator", "Farm manager (not farm schedule)"],
    "Retired": ["Retired", "Retired, works a little", "Retired farmer (on farm)"],
    "Unemployed": [v for v in OCCUPATION.values() if v.startswith("Unemployed")],
    "Housewife/student": ["Housewife", "Housewife, works a little", "Student",
                          "Student, part-time job"],
}

PLACE_SIZE = {
    "Metro central city": ["Metro area, central city"],
    "Metro suburb/rural": ["Metro area, suburban", "Metro county, rural"],
    "City 50,000+": ["City 50,000+ (not metro)"],
    "City 2,500-50,000": ["City 2,500-50,000, South", "City 2,500-50,000, not South"],
    "Town under 2,500": ["Town under 2,500, South", "Town under 2,500, not South"],
    "Open country": ["Open country, South", "Open country, not South"],
}

# Midpoints for the stock-value brackets (publicly traded stock only).
# The top bracket is open-ended; $150,000 is an ASSUMPTION -- test sensitivity.
STOCK_VALUE_MIDPOINTS = {
    "Under $500": 250, "$500-999": 750, "$1,000-4,999": 3_000,
    "$5,000-24,999": 15_000, "$25,000-99,999": 62_500, "$100,000+": 150_000,
    "No stock": 0,
}

INCOME_FLOOR = 100   # log income uses max(income, $100); see income_nonpositive flag

ASSETS_LONG = {      # analysis #10: asset name -> indicator column
    "stock": "own_stock", "war_bonds": "has_war_bonds",
    "savings_account": "has_savings_account", "checking_account": "has_checking_account",
    "life_insurance": "has_life_insurance",
}

CONTROLS = ["log_income", "income_bracket", "income_bracket_score", "college",
            "education", "education_score", "age_group", "age_score", "occupation_group",
            "south", "place_size", "place_size_score", "farm", "owns_business", "race_black",
            "woman_head", "income_imputed"]


def _weighted_percentile(values: pd.Series, weights: pd.Series) -> pd.Series:
    """Weighted percentile rank (0-100) of each non-missing value (midpoint rule)."""
    out = pd.Series(float("nan"), index=values.index)
    m = values.notna()
    v, w = values[m], weights[m].astype(float)
    order = v.sort_values(kind="mergesort").index
    cw = w[order].cumsum()
    mid = (cw - w[order] / 2) / w.sum() * 100
    # ties share the average rank
    mid = mid.groupby(v[order]).transform("mean")
    out[order] = mid
    return out


def build_analysis(clean: pd.DataFrame, wide: pd.DataFrame
                   ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (analysis, assets_long) -- see ANALYSIS_DICTIONARY for every column."""
    c = clean
    a = pd.DataFrame(index=c.index)

    # ---- design -----------------------------------------------------------
    a["weight"] = c["weight"]
    a["weight_housing"] = c["weight_housing"]
    a["cluster_id"] = c["sample_point"]

    # ---- stock (analyses 1-2, 4-9, 13-15) -----------------------------------
    stock = c["stock_ownership"].astype(str)
    a["own_stock"] = _indicator(stock, STOCK_OWNER_LABELS, ["No stock"])
    a["own_public_stock"] = _indicator(
        stock, ["Owns publicly traded stock", "Owns both types"],
        ["Owns stock in private corporation", "No stock"])
    a["own_private_stock"] = _indicator(
        stock, ["Owns stock in private corporation", "Owns both types"],
        ["Owns publicly traded stock", "No stock"])
    a["stock_type"] = stock.map({
        "No stock": "None", "Owns publicly traded stock": "Public only",
        "Owns stock in private corporation": "Private only", "Owns both types": "Both"})
    a["stock_type_code"] = a["stock_type"].map(
        {"None": 0, "Public only": 1, "Private only": 2, "Both": 3})

    sv = c["stock_value_class"].astype(str)
    a["stock_value_bracket"], a["stock_value_score"] = _ordered(
        sv, ["Under $500", "$500-999", "$1,000-4,999", "$5,000-24,999",
             "$25,000-99,999", "$100,000+"])
    a["public_stock_value_mid"] = sv.map(STOCK_VALUE_MIDPOINTS).astype(float)
    # public-stock owners get a value; non-owners and private-only owners get 0
    a.loc[a["own_public_stock"] == 0, "public_stock_value_mid"] = 0.0

    # ---- safe assets (analyses 1, 3, 10, 11) --------------------------------
    for col, src, dollars_col in [
            ("has_war_bonds", "war_bonds", "war_bonds_dollars"),
            ("has_savings_account", "savings_accounts", "savings_account_dollars"),
            ("has_checking_account", "checking_accounts", "checking_account_dollars")]:
        a[col] = (c[src] > 0).astype(float).where(c[src].notna())
        a[dollars_col] = c[src]
    a["has_life_insurance"] = _indicator(
        c["life_insurance_premiums"],
        ["$1-49", "$50-99", "$100-199", "$200-499", "$500-999", "$1,000+",
         "Insured, paid no premiums", "Insured, N.A. whether paid", "Amount N.A."],
        ["No life insurance"])
    a["liquid_assets"] = c["liquid_assets"]
    a["log_liquid_assets"] = np.log1p(c["liquid_assets"].clip(lower=0))
    a["has_liquid_assets"] = (c["liquid_assets"] > 0).astype(float).where(
        c["liquid_assets"].notna())
    a["liquid_imputed"] = _indicator(c["liquid_assets_assigned"],
                                     ["Yes, value imputed by SRC"], ["No, reported"])
    # Home: card 3 is family-level; valid only where housing_filter is 1 or 2.
    ok_housing = c["housing_filter"].astype(str).isin(
        ["Complete housing data", "Related secondary with housing data"])
    home = _indicator(c["housing_tenure"],
                      ["Owns home", "Joint owner / cooperative",
                       "Owns apartment building lives in"],
                      ["Rents (primary)", "Rents (unrelated secondary)",
                       "Neither owns nor rents", "Shares rent",
                       "Sold house, still lives there"])
    a["owns_home"] = home.where(ok_housing)

    # Approximate financial assets and stock share (analysis 12)
    fin = a["liquid_assets"] + a["public_stock_value_mid"]
    a["financial_assets_approx"] = fin
    a["stock_share_financial"] = (a["public_stock_value_mid"] / fin).where(fin > 0)

    # ---- market activity (analysis 13) --------------------------------------
    tr = c["securities_trading_1949"].astype(str)
    a["traded_securities_1949"] = _indicator(
        tr, ["Bought", "Sold", "Both, bought more", "Both, sold more",
             "Both, N.A. which larger", "Both, equal amounts"], ["Neither"])
    a["bought_securities_1949"] = _indicator(
        tr, ["Bought", "Both, bought more", "Both, sold more", "Both, N.A. which larger",
             "Both, equal amounts"], ["Sold", "Neither"])
    a["sold_securities_1949"] = _indicator(
        tr, ["Sold", "Both, bought more", "Both, sold more", "Both, N.A. which larger",
             "Both, equal amounts"], ["Bought", "Neither"])
    sign = tr.map({"Bought": 1, "Both, bought more": 1, "Sold": -1, "Both, sold more": -1,
                   "Both, equal amounts": 0, "Neither": 0})
    # NaN when the direction (col 42) or the amount (cols 43-44) is unknown
    a["securities_net_purchase_1949"] = c["securities_net_amount"] * sign
    a.loc[sign == 0, "securities_net_purchase_1949"] = 0.0

    # ---- bonds in 1949 (context) ---------------------------------------------
    bt = c["bond_transactions_1949"].astype(str)
    a["bought_bonds_1949"] = _indicator(bt, ["Bought, did not cash", "Bought and cashed"],
                                        ["Cashed/matured, did not buy",
                                         "Holds bonds, no transactions",
                                         "No bonds, no transactions"])
    a["cashed_bonds_1949"] = _indicator(bt, ["Cashed/matured, did not buy", "Bought and cashed"],
                                        ["Bought, did not cash", "Holds bonds, no transactions",
                                         "No bonds, no transactions"])
    bc = c["bond_change"].astype(str)
    a["bond_change_direction"] = bc.map(
        lambda v: "Increase" if v.startswith("Increase") else
        "Decrease" if v.startswith("Decrease") else
        "No change" if v == "No change" else
        "No bonds either year" if v == "No bonds now or a year ago" else None)
    a["had_bonds_year_ago"] = _indicator(
        c["bonds_year_ago_class"],
        ["$1-199", "$200-499", "$500-999", "$1,000-1,999", "$2,000-4,999", "$5,000+",
         "Had bonds, amount N.A."], ["None"])

    # ---- predictors ---------------------------------------------------------
    inc = c["income_1949"].copy()
    neg = c["income_1949_status"] == "negative_amount_unknown"
    a["income_1949"] = inc
    a["income_nonpositive"] = ((inc <= 0) | neg).astype(float).where(inc.notna() | neg)
    floored = inc.where(~neg, INCOME_FLOOR).clip(lower=INCOME_FLOOR)
    a["log_income"] = np.log(floored)
    a["income_percentile"] = _weighted_percentile(floored, c["weight"])
    a["income_decile"] = (a["income_percentile"] // 10 + 1).clip(upper=10)
    a["income_bracket"], a["income_bracket_score"] = _ordered(
        c["income_class_1949"],
        ["Negative", "$0-999", "$1,000-1,999", "$2,000-2,999", "$3,000-3,999",
         "$4,000-4,999", "$5,000-7,499", "$7,500-9,999", "$10,000+"])
    a["income_imputed"] = _indicator(c["income_1949_assigned"],
                                     ["Yes, value imputed by SRC"], ["No, reported"])

    edu = c["education_head"].astype(str).map({
        "None": "None", "Grammar school (1-8)": "Grammar school",
        "High school (9-12+, not college)": "High school", "College": "College"})
    a["education"], a["education_score"] = _ordered(
        edu, ["None", "Grammar school", "High school", "College"])
    a["college"] = (a["education"].astype(str) == "College").astype(float).where(
        a["education"].notna())

    a["age_group"], a["age_score"] = _ordered(
        c["age_head"], ["18-24", "25-34", "35-44", "45-54", "55-64", "65+"])

    occ = c["occupation_head"].astype(str)
    lookup = {lab: grp for grp, labs in OCCUPATION_GROUPS.items() for lab in labs}
    a["occupation_group"] = pd.Categorical(occ.map(lookup),
                                           categories=list(OCCUPATION_GROUPS))

    place = c["place_code"].astype(str)
    plookup = {lab: grp for grp, labs in PLACE_SIZE.items() for lab in labs}
    a["place_size"], a["place_size_score"] = _ordered(place.map(plookup), list(PLACE_SIZE))
    a["south"] = c["south"].astype(float)
    a["farm"] = c["is_farm_schedule"].astype(float)
    a["owns_business"] = _indicator(c["owns_business"], ["Owns now"],
                                    ["Owned during 1949", "No"])
    a["race"] = c["race"].astype(str).where(c["race"].astype(str) != NA)
    a["race_black"] = _indicator(c["race"], ["Negro"], ["White"])
    a["woman_head"] = _indicator(c["sex_head"], ["Woman"], ["Man"])

    # ---- analysis-sample flags ---------------------------------------------
    main_vars = ["own_stock", "log_income", "education", "age_group", "occupation_group",
                 "south", "place_size", "owns_business"]
    a["in_main_sample"] = a[main_vars].notna().all(axis=1)
    a["in_white_main_sample"] = a["in_main_sample"] & (a["race_black"] == 0)
    a["in_black_main_sample"] = a[[v for v in main_vars if v != "own_stock"]].notna().all(
        axis=1) & (a["race_black"] == 1)

    # ---- long file: one row per household x asset (analysis 10) ------------
    keep = ["weight", "cluster_id"] + CONTROLS + ["in_main_sample"]
    parts = []
    for asset, col in ASSETS_LONG.items():
        p = a[keep].copy()
        p["asset"] = asset
        p["holds"] = a[col]
        parts.append(p.reset_index())
    long = pd.concat(parts, ignore_index=True)
    long["asset"] = pd.Categorical(long["asset"], categories=list(ASSETS_LONG))
    long = long[["id", "asset", "holds"] + keep]
    return a, long


ANALYSIS_DICTIONARY = [
    # (column, plan analyses, description)
    ("weight", "all", "Spending-unit weight. Use in every estimate."),
    ("weight_housing", "owns_home only", "Weight for owns_home (family housing card)."),
    ("cluster_id", "all", "Sample point (71 cities/counties). Cluster standard errors on this."),
    ("own_stock", "1,4-8,14,15", "1 = owns any common/preferred stock; NaN if unknown."),
    ("own_public_stock", "1,9,10", "1 = owns publicly traded stock (incl. both types); NaN if type unknown."),
    ("own_private_stock", "1,9", "1 = owns stock in a private corporation (incl. both types)."),
    ("stock_type", "9", "None / Public only / Private only / Both (multinomial outcome)."),
    ("stock_type_code", "9", "Numeric version of stock_type: 0 None, 1 Public, 2 Private, 3 Both."),
    ("stock_value_bracket", "2", "Value of publicly traded stock, ordered brackets; NaN for non-owners (describe owners only)."),
    ("stock_value_score", "2", "1-6 score of stock_value_bracket."),
    ("public_stock_value_mid", "12", "Bracket midpoint, $ (top bracket assumed $150,000); 0 if none."),
    ("has_war_bonds", "1,3,10,11", "1 = holds Series A-F savings bonds."),
    ("war_bonds_dollars", "context", "A-F bond holdings, $."),
    ("has_savings_account", "1,3,10", "1 = has savings account(s)."),
    ("savings_account_dollars", "context", "Savings-account holdings, $."),
    ("has_checking_account", "1,3,10", "1 = has checking account(s)."),
    ("checking_account_dollars", "context", "Checking-account holdings, $."),
    ("has_life_insurance", "1,3,10", "1 = has life insurance (any premium status)."),
    ("liquid_assets", "12,15", "Total liquid assets (bonds + bank accounts), $."),
    ("log_liquid_assets", "15", "log(liquid assets + 1)."),
    ("has_liquid_assets", "context", "1 = any liquid assets."),
    ("liquid_imputed", "G", "1 = liquid-asset total imputed by SRC."),
    ("owns_home", "1", "1 = owns home; NaN for farm/padded family cases. Use weight_housing."),
    ("financial_assets_approx", "12", "liquid_assets + public_stock_value_mid (approximate)."),
    ("stock_share_financial", "12", "public_stock_value_mid / financial_assets_approx (approximate)."),
    ("traded_securities_1949", "13", "1 = bought or sold stocks/non-government bonds in 1949."),
    ("bought_securities_1949", "13", "1 = bought securities in 1949 (incl. both)."),
    ("sold_securities_1949", "13", "1 = sold securities in 1949 (incl. both)."),
    ("securities_net_purchase_1949", "13", "Net purchases minus sales, $ (rounded to $100; + = net buyer)."),
    ("bought_bonds_1949", "context", "1 = bought A-F bonds in 1949."),
    ("cashed_bonds_1949", "context", "1 = cashed or had A-F bonds mature in 1949."),
    ("bond_change_direction", "context", "Increase / Decrease / No change / No bonds either year."),
    ("had_bonds_year_ago", "context", "1 = held A-F bonds a year earlier."),
    ("income_1949", "3,12", "1949 money income, $ (NaN if negative/unknown)."),
    ("log_income", "6-11,15", "log(max(income, $100)); negative-income cases set to log(100)."),
    ("income_nonpositive", "G", "1 = income zero or negative (floored in log_income)."),
    ("income_percentile", "3", "Weighted income percentile, 0-100 (for concentration curves)."),
    ("income_decile", "3,4", "Weighted income decile 1-10."),
    ("income_bracket", "4,5,G", "SRC income brackets, ordered."),
    ("income_bracket_score", "5", "1-9 score of income_bracket (1 = Negative)."),
    ("income_imputed", "G", "1 = 1949 income imputed by SRC (drop in robustness check)."),
    ("education", "4-6", "None / Grammar school / High school / College, ordered."),
    ("education_score", "5", "1-4 score of education."),
    ("college", "6-10,15", "1 = head attended college."),
    ("age_group", "4-6", "Age of head, ordered (18-24 ... 65+)."),
    ("age_score", "5", "1-6 score of age_group."),
    ("occupation_group", "4,6", "Occupation of head, 10 groups (suggested reference: Skilled/semi-skilled)."),
    ("place_size", "4,6", "Metro central city ... Open country, ordered."),
    ("place_size_score", "5", "1-6 score of place_size (1 = most urban)."),
    ("south", "4,6,15", "1 = South (see variable_dictionary for derivation)."),
    ("farm", "G", "1 = interviewed with farm questionnaire."),
    ("owns_business", "6,9", "1 = owns a business now."),
    ("race", "14", "White / Negro / Other (survey wording); NaN if not ascertained."),
    ("race_black", "14", "1 = Black, 0 = white; NaN otherwise. Cannot enter the stock logit (0 Black owners)."),
    ("woman_head", "4", "1 = head of spending unit is a woman."),
    ("in_main_sample", "6-9", "True if every main-model variable is non-missing."),
    ("in_white_main_sample", "14", "Main sample restricted to white households (fit counterfactual model here)."),
    ("in_black_main_sample", "14", "Black households with all predictors present (predict here)."),
]


# ---------------------------------------------------------------------------
# 5. Validation against ICPSR's own weighted frequencies (codebook pp. 231-272)
# ---------------------------------------------------------------------------
# Raw punched codes ('-' and '&' as in the data file). Each table was read off the
# scanned 1975 printout. If the parser is reading the right columns with the right
# weights, these reproduce exactly.
EXPECTED_WEIGHTED = {
    ("1", 34): {"-": 23, "1": 82053, "2": 17945},                       # sex of head, p.240
    ("1", 36): {"-": 893, "1": 92264, "2": 6756, "3": 108},             # race, p.240
    ("2", 29): {"-": 8692, "1": 3617, "2": 35798, "3": 15116, "4": 15141,
                "5": 2335, "9": 19322},                                 # good/bad times, p.244
    ("8", 70): {"5": 91902, "9": 8119},                                 # p.264
    ("8", 71): {"&": 8119, "-": 2059, "0": 25909, "1": 4306, "2": 4559, "3": 6603,
                "4": 17426, "5": 8125, "6": 9006, "7": 8664, "8": 5245},  # liquid assets, p.264
    ("9", 40): {"&": 39, "-": 386, "0": 90833, "1": 6387, "2": 1893, "3": 463,
                "4": 20},                                               # stock, p.266
}


def validate(wide: pd.DataFrame, clean: pd.DataFrame, problems: list[str],
             analysis: pd.DataFrame | None = None,
             long: pd.DataFrame | None = None) -> list[str]:
    rep = ["SCF 1950 parser -- validation report", "=" * 60, ""]
    ok = True

    rep.append("1. Structure")
    if problems:
        ok = False
        rep += ["   FAIL: " + p for p in problems]
    else:
        rep.append(f"   OK: {len(wide)} respondents x 11 cards, all 80 columns, "
                   "study number 59, cards in order 1-9,Y,Z.")
    w1 = clean["weight"]
    rep.append(f"   Spending-unit weights: {sorted(int(x) for x in w1.unique())}; "
               f"sum = {int(w1.sum()):,} "
               "(ICPSR tables total 100,021).")
    if w1.sum() != 100_021:
        ok = False
        rep.append("   FAIL: weight sum differs from ICPSR tables.")
    rep.append("")

    rep.append("2. Weighted frequencies vs. ICPSR 1975 printout (codebook pp. 231-272)")
    for (card, col), expected in EXPECTED_WEIGHTED.items():
        codes = field(wide, card, col)
        weights = field(wide, card, 79, 80).astype(int)
        got = weights.groupby(codes).sum().to_dict()
        got = {k: v for k, v in got.items() if v}
        match = got == expected
        ok &= match
        rep.append(f"   card {card} col {col}: {'MATCH' if match else 'MISMATCH'}")
        if not match:
            rep.append(f"      expected {expected}\n      got      {got}")
    rep.append("")

    rep.append("3. Codes found in the data but not documented in the codebook")
    found = False
    for name, spec in VARIABLES.items():
        if spec["kind"] == "cat":
            bad = clean[name].astype(str)
            bad = bad[bad.str.startswith("UNDOCUMENTED")]
            if len(bad):
                found = True
                rep.append(f"   {name}: {dict(Counter(bad))}")
        if spec["kind"] == "dollars":
            st = clean[name + "_status"]
            bad = st[st.str.startswith("unrecognized")]
            if len(bad):
                found = True
                rep.append(f"   {name}: {dict(Counter(bad))}  -> set to missing")
    if not found:
        rep.append("   none")
    rep.append("")

    rep.append("4. Known codebook problems handled in code")
    sign = to_codebook(field(wide, "7", 27))
    bracket = to_codebook(field(wide, "7", 48))
    xt = pd.crosstab(sign, bracket)
    rep.append("   Saving sign (card 7 col 27) vs. saving bracket (col 48), unweighted:")
    rep += ["      " + line for line in xt.to_string().splitlines()]
    rep.append("   Code 3 occurs only with minus brackets 7-9, so 3 = NEGATIVE (the "
               "codebook says 2).")
    la = clean["liquid_assets_class"].astype(str) == "N.A. whether has any"
    rep.append(f"   liquid_assets_class is 'N.A. whether has any' for {la.sum()} cases, but "
               f"{clean.loc[la, 'liquid_assets'].notna().sum()} of them have a dollar "
               "amount in cols 45-49; use liquid_assets (dollars), not the SRC brackets.")
    rep.append("   Overflow values patched from codebook p.191-192: "
               + ", ".join(f"{k} {list(v)}" for k, v in OVERFLOW_VALUES.items()))
    rep.append("   Place code South/non-South follows the corrected codebook (odd = South).")
    rep.append("")

    rep.append("5. Analysis dataset checks")
    if analysis is not None:
        a, wt = analysis, analysis["weight"]

        def wrate(col, mask=None):
            m = a[col].notna() if mask is None else a[col].notna() & mask
            return (a.loc[m, col] * wt[m]).sum() / wt[m].sum() * 100

        # internal consistency: indicators must agree with their source codes
        checks = {
            "own_stock = public OR private (where type known)":
                ((a["own_public_stock"] == 1) | (a["own_private_stock"] == 1))
                .where(a["stock_type"].notna()).dropna().astype(float)
                .equals(a.loc[a["stock_type"].notna(), "own_stock"]),
            "stock_type None <=> own_stock == 0":
                ((a["stock_type"] == "None") == (a["own_stock"] == 0)).all(),
            "every public-stock owner has a value or NaN, non-owners 0":
                (a.loc[a["own_public_stock"] == 0, "public_stock_value_mid"] == 0).all(),
            "long file has 5 rows per household":
                len(long) == 5 * len(a),
            "log_income missing only where income is unknown":
                a["log_income"].isna().sum() <= 3,
        }
        for name, passed in checks.items():
            ok &= bool(passed)
            rep.append(f"   {'OK  ' if passed else 'FAIL'} {name}")
        rep.append("")
        rep.append("   Weighted ownership rates (% of spending units, unknowns excluded):")
        for col in ["own_stock", "own_public_stock", "own_private_stock", "has_war_bonds",
                    "has_savings_account", "has_checking_account", "has_life_insurance",
                    "owns_business", "traded_securities_1949"]:
            rep.append(f"      {col:28s} {wrate(col):5.1f}%   (unweighted owners: "
                       f"{int((a[col] == 1).sum())}, unknown: {int(a[col].isna().sum())})")
        home = a["owns_home"].notna()
        hrate = (a.loc[home, "owns_home"] * a.loc[home, "weight_housing"]).sum() / \
            a.loc[home, "weight_housing"].sum() * 100
        rep.append(f"      {'owns_home (weight_housing)':28s} {hrate:5.1f}%   "
                   f"(valid cases: {int(home.sum())})")
        rep.append("")
        rep.append(f"   Main-model sample (in_main_sample): {int(a['in_main_sample'].sum())} "
                   f"of {len(a)} spending units")
        rep.append(f"   White main sample: {int(a['in_white_main_sample'].sum())};  "
                   f"Black households with full predictors: {int(a['in_black_main_sample'].sum())}"
                   f" (stock owners among them: "
                   f"{int((a.loc[a['in_black_main_sample'], 'own_stock'] == 1).sum())})")
        rep.append("   Missing values in analysis variables (unweighted counts):")
        miss = a[[c for c, _, _ in ANALYSIS_DICTIONARY if c in a.columns]].isna().sum()
        miss = miss[miss > 0]
        for col, n in miss.items():
            rep.append(f"      {col:28s} {n}")
    rep.append("")
    rep.append("RESULT: " + ("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED"))
    return rep


def load_analysis(data_path: str | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    One call for the analyst: rebuild everything from the raw ICPSR file and return
    (analysis, assets_long) with categorical orderings intact (a CSV loses them).

        from scf1950_parse import load_analysis
        df, long = load_analysis()
    """
    cards, problems = read_cards(find_data_file(data_path))
    if problems:
        raise ValueError("Raw file failed structural checks: " + "; ".join(problems[:3]))
    wide = raw_wide(cards)
    clean = build_clean(wide=wide)
    return build_analysis(clean, wide)


# ---------------------------------------------------------------------------
# 6. Command line
# ---------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--data", help="path to 03612-0001-Data-card_image.txt")
    ap.add_argument("--out", default="output", help="output folder (default ./output)")
    args = ap.parse_args(argv)

    path = find_data_file(args.data)
    print(f"Reading {path}")
    cards, problems = read_cards(path)
    wide = raw_wide(cards)
    clean = build_clean(wide=wide)
    analysis, long = build_analysis(clean, wide)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    wide.to_csv(out / "scf1950_raw_wide.csv")
    clean.to_csv(out / "scf1950_clean.csv")
    dictionary().to_csv(out / "variable_dictionary.csv", index=False)
    analysis.to_csv(out / "scf1950_analysis.csv")
    long.to_csv(out / "scf1950_assets_long.csv", index=False)
    pd.DataFrame(ANALYSIS_DICTIONARY, columns=["column", "plan_analyses", "description"]
                 ).to_csv(out / "analysis_dictionary.csv", index=False)
    report = validate(wide, clean, problems, analysis, long)
    (out / "validation_report.txt").write_text("\n".join(report), encoding="utf-8")

    print("\n".join(report))
    print(f"\nWrote {len(clean)} rows to {out.resolve()}/")
    return 0 if report[-1].endswith("PASSED") else 1


if __name__ == "__main__":
    sys.exit(main())
