#!/usr/bin/env python3
"""Run idempotent dataset seed against configured DATABASE_URL."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.db import session_scope
from backend.app.seed import seed_catalogue


def main() -> None:
    with session_scope() as db:
        summary = seed_catalogue(db)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
