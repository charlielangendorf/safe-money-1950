# Safe Money: who owned stock in 1950?

An interactive site about the 1950 Survey of Consumer Finances, read from the survey's original punchcard records.

**Live site: https://charlielangendorf.github.io/safe-money-1950/**

In early 1950, 9.2% of American households owned any stock. The site shows where everyone else kept their savings, who the stockholders were, and how likely a household like yours would have been to own stock.

## What is here

| Path | Contents |
|---|---|
| `docs/` | The website. Plain HTML, CSS and JavaScript, with no build step. |
| `docs/data/` | Aggregated tables and model results that the charts read. |
| `docs/papers/` | The history paper and the technical paper. |
| `analysis/Final.py` | The analysis behind the papers. |
| `analysis/scf1950_parse.py` | The punchcard parser, checked against ICPSR's printed tables. |
| `analysis/build_data.py` | Rebuilds `docs/data/` and stops if any reference value from the papers fails to match. |
| `analysis/check_no_microdata.py` | Checks that nothing at household level is about to be published. |
| `tools/stamp.mjs` | Run after any change to the site. It keeps browsers from mixing old and new files. |
| `tests/` | Checks the calculator against Python, and the numbers in the page text against the data. |

## The survey data is not here

ICPSR's terms of use do not allow redistributing it. Groups of fewer than 10 surveyed households are withheld from the site, and the punchcard on the page is made up.

## Rebuild the numbers

1. Download [ICPSR study 3612](https://doi.org/10.3886/ICPSR03612.v1) and put the card-image data file in `analysis/raw/`. That folder is gitignored.
2. A few dollar amounts were too large for their punchcard columns. The codebook lists them by interview number on pages 191 and 192. Enter them in `analysis/raw/overflow_values.json`, with the amounts for each interview number:

   ```json
   {
     "house_value": { "<interview number>": 0 },
     "liquid_assets": { "<interview number>": 0 },
     "family_liquid_assets": { "<interview number>": 0 }
   }
   ```

3. Run:

   ```
   python3 -m venv .venv
   .venv/bin/pip install -r analysis/requirements.txt
   .venv/bin/python analysis/build_data.py
   .venv/bin/python analysis/check_no_microdata.py
   node tools/stamp.mjs
   node --test tests/site.test.mjs
   ```

`Final.py` looks for the data file in your Downloads folder and also needs matplotlib.

To view the site locally, run `python3 -m http.server 8750 --directory docs` and open http://localhost:8750.

## Data citation

Economic Behavior Program, Survey Research Center, University of Michigan. *Survey of Consumer Finances, 1950.* Inter-university Consortium for Political and Social Research [distributor], 1992-02-16. https://doi.org/10.3886/ICPSR03612.v1

## AI use

The website, including its code, charts and draft text, was built with Claude, an AI model made by Anthropic, from the papers and analysis in this repository.
