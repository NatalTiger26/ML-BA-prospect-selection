"""One-command run: analysis, slides, presenter notes, number check, then PROJECT_GUIDE.html.

    uv run python run_all.py            # full run (about 2 to 4 minutes on a laptop)
    uv run python run_all.py --quick    # fewer repeats and bootstrap draws, for a smoke test

Extra flags (for example --q 0.2 or --skip-tier2) are passed to prospect_selection_v2.py.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(args: list[str]) -> None:
    print(f"\n>>> {' '.join(args)}", flush=True)
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def main() -> None:
    extra = sys.argv[1:]
    run(["prospect_selection_v2.py", *extra])
    run(["slides/build_slides_v2.py"])
    run(["verify_numbers.py"])
    run(["make_guide.py"])


if __name__ == "__main__":
    main()
