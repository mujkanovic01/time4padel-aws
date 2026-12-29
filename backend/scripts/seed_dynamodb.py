#!/usr/bin/env python3
"""Command-line entry for seed_core. Needs the DYNAMODB_*_TABLE environment variables."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from seed_core import run_seed_dynamodb


def main() -> None:
    try:
        run_seed_dynamodb(upload_venue_heroes=True)
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
