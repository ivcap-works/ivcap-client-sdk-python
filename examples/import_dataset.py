#!/usr/bin/env python3
"""Resolve source-only dataset entries into local artifacts and print a valid aspect.

Run from the repository root: poetry run python examples/import_dataset.py examples/photo.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ivcap_client import (
    IVCAP,
    resolve_dataset,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path, help="Dataset import draft JSON")
    parser.add_argument(
        "--local-dir",
        type=Path,
        help="Artifact directory (default: <dataset directory>/ivcap-artifacts)",
    )
    args = parser.parse_args(argv)
    payload = json.loads(args.dataset.read_text())
    local_dir = args.local_dir or args.dataset.parent / "ivcap-artifacts"
    ivcap = IVCAP.local(base_dir=local_dir)
    dataset = resolve_dataset(payload, ivcap)
    print(dataset.model_dump_json(by_alias=True, exclude_none=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
