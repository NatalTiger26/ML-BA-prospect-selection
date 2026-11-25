# Prospect selection under a contact cap (Hillstrom email experiment)

A retailer may send a women's-merchandise email to at most 15.6% of its customers. Which customers should get it? We compare seven ways to choose them and test each one on a public randomised experiment. The primary goal is extra website visits caused by the email. The secondary goal is extra spend.

**Start here: open `PROJECT_GUIDE.html` in any browser.** It is the complete, final document: the question, data, method, every result, limits, the slides with speaker notes, likely questions with answers, and common points of confusion. You do not need to read anything else.

## Run it

[uv](https://docs.astral.sh/uv/) creates a project-local environment in `.venv/` from `pyproject.toml` and `uv.lock`. Nothing is installed globally. macOS, Linux and Windows use the same commands:

```
uv sync
uv run python run_all.py
```

`run_all.py` runs the analysis, builds the slides and presenter notes, checks that every number in them comes from `outputs/results.json`, and rebuilds `PROJECT_GUIDE.html`. It takes about 2 to 4 minutes. Every run is seeded, so the numbers are identical each time. For a smoke test use `uv run python run_all.py --quick` (do not present those numbers).

Single steps:

```
uv run python prospect_selection.py                 # analysis, writes outputs/
uv run python prospect_selection.py --help          # options, for example --q 0.2
uv run python prospect_selection.py --figures-only  # redraw all figures in seconds
uv run python slides/build_slides.py                # slides and PRESENTER_NOTES.md
uv run python verify_numbers.py                     # number and style check
uv run python make_guide.py                         # PROJECT_GUIDE.html
```

### Without uv (Python 3.12)

`requirements.txt` is exported from `uv.lock`, so versions match.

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

## Data

- Kevin Hillstrom, *MineThatData E-Mail Analytics and Data Mining Challenge* (2008). Public. Original URL: <http://www.minethatdata.com/Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv>
- `data/hillstrom.csv`: 64,000 rows, MD5 `ffe6755924525e9758ea1ada1cf8866f`. The script checks the MD5.
- One row is one customer. Customers were assigned at random to No E-Mail, Mens E-Mail or Womens E-Mail. Outcomes cover the two weeks after the email.

## Repository layout

| Path | What it is |
|---|---|
| `PROJECT_GUIDE.html` | The complete final document. Read this. |
| `prospect_selection.py` | The analysis. Writes everything in `outputs/`. |
| `slides/build_slides.py`, `slides/prospect_selection.pptx` | Slide builder and the deck (8 slides plus appendix, with speaker notes). |
| `PRESENTER_NOTES.md` | Talking points, speaker split and Q&A, generated with the deck. |
| `verify_numbers.py` | Checks every number in the deck and notes against `outputs/results.json`. |
| `run_all.py`, `make_guide.py` | One-command run, and the guide builder. |
| `outputs/` | `results.json` (every number), CSV tables, figures, `canonical_scores.csv` (one row per customer) and `variants_tried.md` (research log). |
| `archive/first_draft/` | The team's first draft, kept for the record. Not used by anything above. |
