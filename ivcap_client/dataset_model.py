#
# Copyright (c) 2023-2026 Commonwealth Scientific and Industrial Research Organisation (CSIRO). All rights reserved.
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file. See the AUTHORS file for names of contributors.
#
from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime
from logging import Logger
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .schema import with_schema

ENTRY_LABEL_PATTERN = re.compile(r"^[a-zA-Z][a-zA-Z0-9._:-]*$")


class OriginalSource(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _accept_legacy_extract_method(cls, value: Any):
        if (
            isinstance(value, dict)
            and "download_mathod" not in value
            and "extract_method" in value
        ):
            value = dict(value)
            value["download_mathod"] = value.pop("extract_method")
        return value

    source: str = Field(
        ...,
        description="Name of the upstream source system or provider, for example 'NCBI Datasets'.",
    )
    url: str = Field(
        ...,
        description="URL or equivalent locator for the upstream source from which this entry was obtained.",
    )
    download_mathod: str | None = Field(
        None,
        description="Optional note describing how the entry was downloaded or materialized from the upstream source.",
    )
    model_config = ConfigDict(extra="allow")


class DatasetEntry(BaseModel):
    label: str = Field(
        ...,
        description=(
            "Stable label for this dataset entry within the enclosing dataset list. This is a "
            "machine-friendly key intended for references, cross-links, and programmatic lookup. It must "
            "match the pattern [a-zA-Z][a-zA-Z0-9._:-]*."
        ),
        pattern=r"^[a-zA-Z][a-zA-Z0-9._:-]*$",
    )
    title: str | None = Field(
        None,
        description=(
            "Optional human-readable title for this dataset entry. Use this when the label is too "
            "technical, abbreviated, or file-oriented to display directly to users."
        ),
    )
    artifact_urn: str | None = Field(
        None,
        description=(
            "URN of an artifact containing the dataset entry content itself. Use this when the entry "
            "directly names a retrievable data object such as a file, archive, table, image, model, or "
            "document. If the artifact points to an archive such as a tar or gzip-based package, a "
            "fragment after '#' identifies the path of the member inside that archive, for example "
            "'urn:ivcap:artifact:<uuid>#path/inside/archive/file.txt'. Exactly one of artifact_urn or "
            "aspect_urn must be provided."
        ),
    )
    aspect_urn: str | None = Field(
        None,
        description=(
            "URN of an aspect containing or describing the dataset entry content. Use this when the entry "
            "refers to structured metadata or to content that should be resolved via an aspect rather than "
            "via a direct artifact reference. Exactly one of artifact_urn or aspect_urn must be provided."
        ),
    )
    content_type: str | None = Field(
        None,
        description=(
            "Media type of the entry content after decoding any transport or storage encoding. For "
            "example 'application/json', 'text/csv', 'chemical/seq-na-fasta', or 'text/markdown'. "
            "This tells a caller what the content fundamentally is."
        ),
    )
    content_encoding: str | None = Field(
        None,
        description=(
            "Optional content encoding applied to the stored bytes, for example 'gzip'. Leave this "
            "unset when the content is stored directly without an additional encoding layer."
        ),
    )
    dataset_path: str | None = Field(
        None,
        description=(
            "Optional path to this file relative to the root of the mounted dataset, for example "
            "'reference/genome.fna.gz'. Leave unset when the entry is not exposed as a mounted file."
        ),
    )
    original_source: OriginalSource | None = Field(
        None,
        description=(
            "Optional structured description of the original source this entry was copied from. "
            "When present it must include both the upstream source name and a URL or equivalent locator, "
            "with an optional extract method."
        ),
    )
    copied_at: datetime | None = Field(
        None,
        description=(
            "Optional timestamp recording when this entry was copied from its original source. This "
            "should normally be an ISO 8601 date-time with timezone information so consumers can reason "
            "about freshness and provenance."
        ),
    )
    role: str | None = Field(
        None,
        description=(
            "Semantic purpose of this entry within the dataset. Examples include "
            "'primary-data', 'metadata', 'documentation', 'index', 'annotation', 'thumbnail', "
            "'derived-data', or 'report'. This is intentionally domain-neutral so the same model "
            "works across many dataset types."
        ),
    )
    type: str | None = Field(
        None,
        description=(
            "Optional producer-defined classification for the dataset entry. Unlike 'content_type', "
            "which describes the underlying media type, and 'role', which describes purpose, 'type' can carry "
            "application- or workflow-specific labels such as 'member-index', 'summary-table', or "
            "'quality-report'."
        ),
    )
    description: str | None = Field(
        None,
        description=(
            "Optional free-text explanation of what this specific entry contains and why it is "
            "included in the dataset."
        ),
    )
    size_bytes: int | None = Field(
        None,
        ge=0,
        description=(
            "Optional entry size in bytes. Include this when known so callers can estimate transfer "
            "cost, display size information, or apply file-size filters before downloading."
        ),
    )
    checksum: str | None = Field(
        None,
        description=(
            "Optional checksum string for integrity verification, for example an MD5, SHA-256, or a "
            "prefixed value such as 'sha256:<hex>'."
        ),
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description=(
            "Optional arbitrary structured metadata for this one dataset entry. Use this for extra "
            "properties that are useful to your workflow but do not belong in the core portable fields, "
            "for example table schema hints, organism names, coordinate system details, or provenance."
        ),
    )

    @model_validator(mode="before")
    @classmethod
    def _accept_legacy_keys(cls, value: Any):
        if not isinstance(value, dict):
            return value
        value = dict(value)
        if "content_type" not in value and "mime_type" in value:
            mime = value.pop("mime_type")
            if mime == "application/gzip":
                value.setdefault("content_encoding", "gzip")
            else:
                value.setdefault("content_type", mime)
        if "original_source" not in value and "copied_from" in value:
            value["original_source"] = value.pop("copied_from")
        if "original_source" in value and isinstance(value["original_source"], str):
            value["original_source"] = {
                "source": "legacy-copied-from",
                "url": value["original_source"],
            }
        if "artifact_urn" not in value and "path" in value:
            legacy_path = str(value.pop("path"))
            if legacy_path.startswith(("urn:", "file://")):
                value["artifact_urn"] = (
                    legacy_path
                    if legacy_path.startswith("urn:")
                    else f"urn:{legacy_path}"
                )
        if "label" not in value and "id" in value:
            value["label"] = value.pop("id")
        if "label" not in value and "name" in value:
            legacy_name = str(value.pop("name"))
            if "title" not in value:
                value["title"] = legacy_name
            sanitized = re.sub(r"[^a-zA-Z0-9-]+", "-", legacy_name)
            sanitized = re.sub(r"-+", "-", sanitized).strip("-")
            if not sanitized or not sanitized[0].isalpha():
                sanitized = f"entry-{sanitized}" if sanitized else "entry"
            value["label"] = sanitized
        return value

    @model_validator(mode="after")
    def _check_constraints(self):
        if not ENTRY_LABEL_PATTERN.match(self.label):
            raise ValueError("label must match [a-zA-Z][a-zA-Z0-9._:-]*")
        if bool(self.artifact_urn) == bool(self.aspect_urn):
            raise ValueError("provide exactly one of artifact_urn or aspect_urn")
        return self

    model_config = ConfigDict(
        json_schema_extra={
            "oneOf": [
                {
                    "required": ["artifact_urn"],
                    "properties": {"artifact_urn": {"type": "string"}},
                },
                {
                    "required": ["aspect_urn"],
                    "properties": {"aspect_urn": {"type": "string"}},
                },
            ]
        }
    )


@runtime_checkable
class DatasetEntryDownloader(Protocol):
    def download(
        self,
        entry: DatasetEntry,
        logging: Logger | None = None,
        progress: Callable[[int, int | None], None] | None = None,
    ) -> list[DatasetEntry]:
        """Return the replacement entry followed by any derived entries."""


@with_schema("urn:ivcap:schema:dataset.1", aspect_refs=False)
class DatasetAspect(BaseModel):
    label: str | None = Field(
        None,
        description=(
            "Stable label for the dataset entry collection. When provided, it must match the pattern "
            "[a-zA-Z][a-zA-Z0-9._:-]*, just like entry labels."
        ),
        pattern=r"^[a-zA-Z][a-zA-Z0-9._:-]*$",
    )
    title: str | None = Field(
        None,
        description=(
            "Optional human-readable title for the dataset entry collection. Use this for UI display, "
            "reports, or logs when the constrained label is too technical or not descriptive enough."
        ),
    )
    description: str | None = Field(
        None,
        description=(
            "Optional longer explanation of what dataset these entries belong to, how they are related, "
            "or how a consumer should interpret the list."
        ),
    )
    entries: list[DatasetEntry] = Field(
        default_factory=list,
        description=(
            "The files or logical objects that make up the dataset. Each entry describes one dataset "
            "member and its purpose. The list may contain primary data, metadata, documentation, "
            "indexes, derived outputs, or any other supporting files."
        ),
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description=(
            "Optional arbitrary structured metadata that applies to the dataset collection as a "
            "whole rather than to one file. Examples include dataset version, source accession, project "
            "identifier, domain-specific summary fields, or workflow provenance."
        ),
    )

    @model_validator(mode="before")
    @classmethod
    def _accept_legacy_artifacts_key(cls, value: Any):
        if isinstance(value, dict) and "entries" not in value and "artifacts" in value:
            value = dict(value)
            value["entries"] = value.pop("artifacts")
        return value

    @model_validator(mode="after")
    def _check_label_pattern(self):
        if self.label is not None and not ENTRY_LABEL_PATTERN.match(self.label):
            raise ValueError("label must match [a-zA-Z][a-zA-Z0-9._:-]*")
        return self
