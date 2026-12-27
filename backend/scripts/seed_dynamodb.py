#!/usr/bin/env python3
"""
Load mock JSON into DynamoDB tables (for first deploy or local DynamoDB).

Expects (see compute stack) environment variables, e.g.:
  DYNAMODB_PROFILES_TABLE, DYNAMODB_FRIENDS_TABLE, DYNAMODB_RANKS_TABLE,
  DYNAMODB_VENUES_TABLE, DYNAMODB_RESERVATIONS_TABLE, DYNAMODB_PUBLIC_MATCHES_TABLE,
  DYNAMODB_SLOT_BLOCKS_TABLE

  T4P_MEDIA_BUCKET (optional; uploads venue hero images from mock_data/venue_heroes/ or URLs)
"""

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
