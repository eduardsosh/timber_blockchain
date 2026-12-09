#!/usr/bin/env python3
"""Run the full demo story (plots A–D -> E-1/E-2 plus negative cases) against the configured ledger.

    python scripts/demo_scenario.py                 # LEDGER from env/.env (default: chain)
    LEDGER=fake python scripts/demo_scenario.py     # in-memory, shows the story end to end

Logic lives in backend/app/demo_scenario.py; dev.py calls it after deploying contracts.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.demo_scenario import main  # noqa: E402

if __name__ == "__main__":
    main()
