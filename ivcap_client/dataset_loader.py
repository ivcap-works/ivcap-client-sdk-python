#
# Copyright (c) 2023-2026 Commonwealth Scientific and Industrial Research Organisation (CSIRO). All rights reserved.
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file. See the AUTHORS file for names of contributors.
#
"""Resolve source-only dataset drafts using pluggable entry downloaders."""

from __future__ import annotations

import tarfile
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from logging import Logger
from typing import Any

from pydantic import ValidationError

from .dataset import DefaultDatasetEntryDownloader
from .dataset_model import (
    DatasetAspect,
    DatasetEntry,
    DatasetEntryDownloader,
    OriginalSource,
)


@dataclass(frozen=True)
class DatasetLoader:
    """A source-specific loader; first matching loader wins.

    ``prepare_source`` may fill in a URL or other source properties before
    ``OriginalSource`` validation. ``downloader`` builds a downloader for the
    supplied IVCAP client. Existing artifact/aspect entries bypass loaders.
    """

    matches: Callable[[Mapping[str, Any]], bool]
    downloader: Callable[[Any], DatasetEntryDownloader]
    prepare_source: Callable[[dict[str, Any], str | None], dict[str, Any]] | None = None


def resolve_dataset(
    payload: Mapping[str, Any],
    ivcap: Any,
    *,
    loaders: Sequence[DatasetLoader] = (),
    logging: Logger | None = None,
    progress: Callable[[str, int, int | None], None] | None = None,
) -> DatasetAspect:
    """Materialize unresolved source entries and validate a dataset aspect.

    Loader selection uses the *raw* ``original_source`` so a loader can supply
    its missing URL. When no loader matches, a generic URL downloader is used.
    An entry already referencing an artifact or aspect is not downloaded.
    ``progress`` receives (entry label, downloaded bytes, total bytes).
    """
    entries = payload.get("entries", payload.get("artifacts", []))
    if not isinstance(entries, list):
        return DatasetAspect.model_validate(dict(payload))
    resolved: list[dict[str, Any]] = []
    default = DefaultDatasetEntryDownloader(ivcap)
    for raw in entries:
        if not isinstance(raw, dict):
            raise ValueError("dataset entries must be JSON objects")
        candidate = dict(raw)
        if (
            candidate.get("artifact_urn")
            or candidate.get("aspect_urn")
            or candidate.get("original_source") is None
        ):
            resolved.append(candidate)
            continue
        source = candidate["original_source"]
        loader = next(
            (
                plugin
                for plugin in loaders
                if isinstance(source, dict) and plugin.matches(source)
            ),
            None,
        )
        label = candidate.get("label", candidate.get("id", candidate.get("name")))
        try:
            prepared = (
                loader.prepare_source(dict(source), candidate.get("role"))
                if loader is not None and loader.prepare_source is not None
                else source
            )
            candidate["original_source"] = OriginalSource.model_validate(prepared)
            # Validate draft fields without requiring a real artifact until upload.
            entry = DatasetEntry.model_validate(
                {**candidate, "aspect_urn": "urn:ivcap:aspect:pending-import"}
            ).model_copy(update={"aspect_urn": None})
            downloader = loader.downloader(ivcap) if loader is not None else default
            replacements = downloader.download(
                entry,
                logging=logging,
                progress=(lambda done, total: progress(entry.label, done, total))
                if progress
                else None,
            )
            resolved.extend(
                item.model_dump(by_alias=True, exclude_none=True, mode="json")
                for item in replacements
            )
        except (ValueError, OSError, zipfile.BadZipFile, tarfile.ReadError) as exc:
            raise ValueError(
                f"failed to resolve dataset entry {label!r} from original_source: {exc}"
            ) from exc
    return DatasetAspect.model_validate({**payload, "entries": resolved})
