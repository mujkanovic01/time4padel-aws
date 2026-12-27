"""Optional JSON file persistence for local mock repositories."""

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger("time4padel.persistence")


def read_json_file(path: Path) -> Any:  # noqa: ANN401
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def write_json_file(path: Path, data: Any) -> None:  # noqa: ANN401
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def persist_if_enabled(path: Path, data: Any, *, persisting: bool) -> None:  # noqa: ANN401
    if not persisting:
        return
    try:
        write_json_file(path, data)
    except OSError as e:
        logger.warning("json persist failed: %s", e, exc_info=True)


__all__ = ["persist_if_enabled", "read_json_file", "write_json_file"]
