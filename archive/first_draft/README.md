# First draft (archived)

The team's first draft, kept unchanged for the record. Nothing in the main project uses these files.

The first draft evaluated policies on one 70/30 split (seed 42) with a $5 contact cost. The final analysis (`prospect_selection.py` in the project root) replaces that with repeated cross-fitting and a contact cap. Its single-split check with seed 42 reproduces this draft's numbers exactly. `PROJECT_GUIDE.html` in the project root explains why one split is not enough.

To rerun the draft from the project root: `uv run python archive/first_draft/prospect_selection.py --data data/hillstrom.csv`. It writes into `archive/first_draft/outputs/`. Its slide builder (`archive/first_draft/slides/build_slides.py`) was written for the old folder layout and is kept only as a record.
