"""Walk the aspect graph outwards from a list of starting entities.

For every aspect attached to an entity, the aspect content is scanned for
string values starting with ``http://`` or ``urn:``. Each hit is written as a
row of a common table::

    entity, schema#aspect_internal_path, target_entity, distance

Every ``urn:`` target becomes an entity in its own right and its aspects are
scanned in turn, with ``distance`` increasing by one per hop away from the
starting list. The walk stops at ``--max-distance``.

Run::

    cd examples/
    python walk_aspects.py urn:ivcap:artifact:<uuid> --max-distance 2 --output walk.csv
"""

from __future__ import annotations

import argparse
import csv
from collections import deque
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from _common import ivcap
from ivcap_client.exception import IvcapError

LINK_PREFIXES = ("http://", "urn:")
SKIP_KEYS = {"$schema"}  # schema references are type info, not data links
HEADER = ["entity", "schema#aspect_internal_path", "target_entity", "distance"]


def find_links(content: Any, path: str = "") -> Iterator[tuple[str, str]]:
    """Yield (aspect_internal_path, value) for every string starting with a link prefix."""
    if isinstance(content, dict):
        for key, value in content.items():
            if key not in SKIP_KEYS:
                yield from find_links(value, f"{path}.{key}" if path else key)
    elif isinstance(content, list):
        for i, value in enumerate(content):
            yield from find_links(value, f"{path}[{i}]")
    elif isinstance(content, str) and content.startswith(LINK_PREFIXES):
        yield path, content


def aspects_of(entity: str) -> list:
    """Aspects to scan for ``entity``. An aspect URN is itself the aspect to scan."""
    if entity.startswith("urn:ivcap:aspect:"):
        return [ivcap.get_aspect(entity)]
    return list(ivcap.list_aspects(entity=entity, include_content=True, limit=100))


def walk(start_entities: list[str], max_distance: int) -> list[list]:
    """Breadth-first walk over aspect links. Returns the table rows."""
    rows: list[list] = []
    seen_rows: set[tuple[str, str, str]] = set()
    distance_of: dict[str, int] = {e: 0 for e in start_entities}
    queue = deque(start_entities)

    while queue:
        entity = queue.popleft()
        distance = distance_of[entity]
        if distance >= max_distance:
            continue  # reached, but not expanded any further

        try:
            aspects = aspects_of(entity)
        except IvcapError as e:
            print(f"!! could not list aspects for {entity}: {e}")
            continue

        for aspect in aspects:
            for path, target in find_links(aspect.content):
                schema_path = f"{aspect.schema}#{path}"
                key = (entity, schema_path, target)
                if key in seen_rows:
                    continue
                seen_rows.add(key)
                rows.append([entity, schema_path, target, distance + 1])

                next_entity = target.split("#")[0].strip()  # drop "#path" suffix, keep the URN
                if next_entity.startswith("urn:") and next_entity not in distance_of:
                    distance_of[next_entity] = distance + 1
                    queue.append(next_entity)

    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Walk IVCAP aspect links from starting entities.")
    parser.add_argument("entities", nargs="+", help="starting entity URNs")
    parser.add_argument("--max-distance", type=int, default=2, help="how many hops to follow (default: 2)")
    parser.add_argument("--output", type=Path, default=Path("walk_aspects.csv"), help="CSV table to write")
    args = parser.parse_args()

    rows = walk(args.entities, args.max_distance)

    with args.output.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(HEADER)
        writer.writerows(rows)

    print(f"Wrote {len(rows)} row(s) to {args.output}")


if __name__ == "__main__":
    main()
