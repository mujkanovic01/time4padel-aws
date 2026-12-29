"""Scheduled Lambda: keeps upcoming sample matches on the board."""

from scripts.seed_core import refresh_sample_matches


def handler(_event: object, _context: object) -> dict[str, int]:
    return {"added": refresh_sample_matches()}
