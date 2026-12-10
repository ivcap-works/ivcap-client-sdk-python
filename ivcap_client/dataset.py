#
# Copyright (c) 2023-2026 Commonwealth Scientific and Industrial Research Organisation (CSIRO). All rights reserved.
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file. See the AUTHORS file for names of contributors.
#
from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import re
import shutil
import tarfile
import tempfile
import zipfile
from collections import defaultdict
from collections.abc import Callable
from logging import Logger, getLogger
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from .artifact import Artifact, DataUrlArtifact, LocalFileArtifact
from .aspect import Aspect
from .dataset_cache import ScratchCache, resolve_cache_root
from .dataset_model import DatasetAspect, DatasetEntry, DatasetEntryDownloader

ArtifactLike = Artifact | LocalFileArtifact | DataUrlArtifact
logger = getLogger("ivcap-client-dataset")
DOWNLOAD_CHUNK = 1 << 20
RETRIABLE_ARCHIVE_ERRORS = (zipfile.BadZipFile, tarfile.ReadError)


def _human_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    size = n / 1024
    for unit in ("KB", "MB"):
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


class DefaultDatasetEntryDownloader(DatasetEntryDownloader):
    def __init__(self, ivcap: Any, *, cache_dir: str | Path | None = None) -> None:
        self.ivcap = ivcap
        self.cache_dir = cache_dir

    @staticmethod
    def _sanitize_filename(label: str) -> str:
        return re.sub(r"[^A-Za-z0-9._-]+", "_", label).strip("._") or "dataset-entry"

    @staticmethod
    def _suffix_for_url(url: str) -> str:
        return "".join(Path(urlparse(url).path).suffixes)

    @staticmethod
    def _infer_media(
        url: str, local_path: Path, headers: Any
    ) -> tuple[str | None, str | None]:
        content_type = None
        content_encoding = None
        if headers is not None:
            content_type = headers.get_content_type()
            content_encoding = headers.get("Content-Encoding")
        guessed_type, guessed_encoding = mimetypes.guess_type(local_path.name)
        if content_type in {None, "application/octet-stream"}:
            content_type = guessed_type or content_type
        if content_encoding is None:
            content_encoding = guessed_encoding
        return content_type, content_encoding

    def _resolve_cache_dir(self) -> Path | None:
        cache_dir = self.cache_dir or os.environ.get("CACHE_DIR")
        if not cache_dir:
            return None
        path = Path(cache_dir).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @staticmethod
    def _entry_cache_key(entry: DatasetEntry, downloader_name: str) -> str:
        payload = {
            "downloader": downloader_name,
            "label": entry.label,
            "title": entry.title,
            "role": entry.role,
            "type": entry.type,
            "original_source": entry.original_source.model_dump(exclude_none=True)
            if entry.original_source
            else None,
            "metadata": entry.metadata,
        }
        digest = hashlib.sha256(
            json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        return digest[:16]

    def _entry_manifest_path(self, cache_dir: Path, entry: DatasetEntry) -> Path:
        downloader_name = self._cache_identity()
        return (
            cache_dir
            / f"{self._sanitize_filename(entry.label)}.{self._entry_cache_key(entry, downloader_name)}.entry.json"
        )

    def _cache_identity(self) -> str:
        return f"{type(self).__module__}:{type(self).__qualname__}"

    def _load_cached_entries(
        self, cache_dir: Path | None, entry: DatasetEntry, logging: Logger
    ) -> list[DatasetEntry] | None:
        if cache_dir is None:
            return None
        manifest = self._entry_manifest_path(cache_dir, entry)
        if not manifest.is_file():
            return None
        data = json.loads(manifest.read_text())
        cached = [DatasetEntry.model_validate(item) for item in data]
        if not cached or any(
            not (item.artifact_urn or item.aspect_urn) for item in cached
        ):
            return None
        logging.info(
            "reusing %d cached processed entries for label=%s manifest=%s",
            len(cached),
            entry.label,
            manifest,
        )
        return cached

    def _store_cached_entries(
        self,
        cache_dir: Path | None,
        entry: DatasetEntry,
        replacements: list[DatasetEntry],
        logging: Logger,
    ) -> None:
        if cache_dir is None:
            return
        manifest = self._entry_manifest_path(cache_dir, entry)
        data = [
            item.model_dump(by_alias=True, exclude_none=True, mode="json")
            for item in replacements
        ]
        temp = manifest.with_name(f"{manifest.name}.tmp")
        temp.write_text(json.dumps(data, indent=2) + "\n")
        temp.replace(manifest)
        logging.info(
            "stored %d processed entries for label=%s manifest=%s",
            len(replacements),
            entry.label,
            manifest,
        )

    def _prepare_download(
        self, entry: DatasetEntry, logging: Logger
    ) -> tuple[str, Path | None, str, str]:
        if entry.original_source is None:
            raise ValueError(f"dataset entry {entry.label!r} has no original_source")
        url = entry.original_source.url
        suffix = self._suffix_for_url(url)
        artifact_name = f"{entry.label}{suffix}"
        filename = f"{self._sanitize_filename(entry.label)}{suffix}"
        cache_dir = self._resolve_cache_dir()
        logging.info(
            "preparing download for dataset entry label=%s url=%s cache_dir=%s artifact_name=%s",
            entry.label,
            url,
            cache_dir,
            artifact_name,
        )
        return url, cache_dir, artifact_name, filename

    @staticmethod
    def _probe_expected_size(url: str, logging: Logger) -> int | None:
        parsed = urlparse(url)
        if parsed.scheme == "file":
            try:
                return Path(parsed.path).stat().st_size
            except OSError as exc:
                logging.warning(
                    "could not stat local source for size probe url=%s: %s", url, exc
                )
                return None
        if parsed.scheme not in {"http", "https"}:
            return None
        if (
            parsed.netloc == "api.ncbi.nlm.nih.gov"
            and "/datasets/" in parsed.path
            and parsed.path.endswith("/download")
        ):
            logging.info(
                "skipping HEAD size probe for NCBI datasets download url=%s", url
            )
            return None
        try:
            req = Request(url, method="HEAD")
            with urlopen(req) as response:
                total = response.headers.get("Content-Length")
                return int(total) if total is not None else None
        except Exception as exc:
            logging.info("HEAD size probe failed for url=%s: %s", url, exc)
            return None

    def _download_to_workspace(
        self,
        entry: DatasetEntry,
        url: str,
        filename: str,
        cache_dir: Path | None,
        logging: Logger,
        progress: Callable[[int, int | None], None] | None = None,
        expected_size: int | None = None,
    ) -> tuple[Path, Path, Any, bool, bool]:
        if cache_dir is not None:
            workspace = cache_dir
            local_path = workspace / filename
            local_path.parent.mkdir(parents=True, exist_ok=True)
            cleanup = False
        else:
            workspace = Path(tempfile.mkdtemp(prefix="ivcap-client-download."))
            local_path = workspace / filename
            cleanup = True

        headers = None
        reused_existing = local_path.exists()
        if (
            local_path.exists()
            and expected_size is not None
            and local_path.stat().st_size != expected_size
        ):
            logging.warning(
                "cached download size mismatch for label=%s path=%s cached=%s expected=%s; restarting download",
                entry.label,
                local_path,
                _human_bytes(local_path.stat().st_size),
                _human_bytes(expected_size),
            )
            local_path.unlink()
            reused_existing = False
        if not local_path.exists():
            logging.info(
                "downloading dataset entry label=%s to %s", entry.label, local_path
            )
            with urlopen(url) as response, local_path.open("wb") as fd:
                headers = response.headers
                total = response.headers.get("Content-Length")
                total_bytes = int(total) if total is not None else expected_size
                downloaded = 0
                while True:
                    chunk = response.read(DOWNLOAD_CHUNK)
                    if not chunk:
                        break
                    fd.write(chunk)
                    downloaded += len(chunk)
                    if progress is not None:
                        progress(downloaded, total_bytes)
            logging.info(
                "download complete for label=%s bytes=%s content_type=%s content_encoding=%s",
                entry.label,
                _human_bytes(local_path.stat().st_size),
                headers.get_content_type() if headers is not None else None,
                headers.get("Content-Encoding") if headers is not None else None,
            )
        else:
            logging.info(
                "reusing cached download for label=%s path=%s", entry.label, local_path
            )
        return workspace, local_path, headers, cleanup, reused_existing

    def _select_upload_path(
        self,
        entry: DatasetEntry,
        downloaded_path: Path,
        workspace: Path,
        logging: Logger,
    ) -> Path:
        return downloaded_path

    def _artifact_name(
        self, entry: DatasetEntry, upload_path: Path, logging: Logger
    ) -> str:
        return f"{entry.label}{''.join(upload_path.suffixes)}"

    def _rewrite_entry(
        self,
        entry: DatasetEntry,
        artifact: Any,
        upload_path: Path,
        headers: Any,
        logging: Logger,
    ) -> DatasetEntry:
        content_type, content_encoding = self._infer_media(
            entry.original_source.url if entry.original_source else str(upload_path),
            upload_path,
            headers,
        )
        replacement = entry.model_copy(
            update={
                "artifact_urn": artifact.id,
                "aspect_urn": None,
                "size_bytes": upload_path.stat().st_size,
                "content_type": content_type,
                "content_encoding": content_encoding,
            }
        )
        logging.info(
            "dataset entry label=%s replaced with artifact_urn=%s size_bytes=%s content_type=%s content_encoding=%s",
            entry.label,
            replacement.artifact_urn,
            _human_bytes(replacement.size_bytes or 0),
            replacement.content_type,
            replacement.content_encoding,
        )
        return replacement

    def _derived_entries(
        self,
        entry: DatasetEntry,
        downloaded_path: Path,
        upload_path: Path,
        workspace: Path,
        replacement: DatasetEntry,
        logging: Logger,
    ) -> list[DatasetEntry]:
        """Return additional entries produced alongside the primary uploaded entry."""
        return []

    def _publish_entry(
        self, entry: DatasetEntry, upload_path: Path, headers: Any, logging: Logger
    ) -> DatasetEntry:
        artifact_name = self._artifact_name(entry, upload_path, logging)
        content_type, content_encoding = self._infer_media(
            entry.original_source.url if entry.original_source else str(upload_path),
            upload_path,
            headers,
        )
        logging.info(
            "uploading dataset entry label=%s as artifact name=%s size=%s content_type=%s content_encoding=%s",
            entry.label,
            artifact_name,
            _human_bytes(upload_path.stat().st_size),
            content_type,
            content_encoding,
        )
        artifact = self.ivcap.upload_artifact(
            name=artifact_name, file_path=str(upload_path)
        )
        return self._rewrite_entry(entry, artifact, upload_path, headers, logging)

    def download(
        self,
        entry: DatasetEntry,
        logging: Logger | None = None,
        progress: Callable[[int, int | None], None] | None = None,
    ) -> list[DatasetEntry]:
        """Return the primary entry followed by any derived entries."""
        logging = logging or logger
        url, cache_dir, _, filename = self._prepare_download(entry, logging)
        cached_entries = self._load_cached_entries(cache_dir, entry, logging)
        if cached_entries is not None:
            return cached_entries
        expected_size = self._probe_expected_size(url, logging)
        workspace, downloaded_path, headers, cleanup, reused_existing = (
            self._download_to_workspace(
                entry, url, filename, cache_dir, logging, progress, expected_size
            )
        )
        try:
            try:
                upload_path = self._select_upload_path(
                    entry, downloaded_path, workspace, logging
                )
            except RETRIABLE_ARCHIVE_ERRORS:
                if cache_dir is None or not reused_existing:
                    raise
                logging.warning(
                    "cached archive for label=%s at %s appears invalid; deleting and retrying download",
                    entry.label,
                    downloaded_path,
                )
                downloaded_path.unlink(missing_ok=True)
                workspace, downloaded_path, headers, cleanup, reused_existing = (
                    self._download_to_workspace(
                        entry,
                        url,
                        filename,
                        cache_dir,
                        logging,
                        progress,
                        expected_size,
                    )
                )
                upload_path = self._select_upload_path(
                    entry, downloaded_path, workspace, logging
                )
            replacement = self._publish_entry(entry, upload_path, headers, logging)
            derived = self._derived_entries(
                entry, downloaded_path, upload_path, workspace, replacement, logging
            )
            replacements = [replacement, *derived]
            self._store_cached_entries(cache_dir, entry, replacements, logging)
            return replacements
        finally:
            if cleanup:
                shutil.rmtree(workspace, ignore_errors=True)


class DatasetCollection:
    """Convenience wrapper around a :class:`DatasetAspect` for client-side dataset access."""

    def __init__(
        self,
        dataset: DatasetAspect,
        ivcap: Any,
        *,
        scratch_dir: str | Path | None = None,
    ) -> None:
        self.dataset = dataset
        self.ivcap = ivcap
        self._entries_by_label = {entry.label: entry for entry in dataset.entries}
        self._dataset_dir = self._resolve_dataset_dir(os.environ.get("DATASET_DIR"))
        self._scratch_dir = self._resolve_scratch_dir(scratch_dir)
        self._cache = (
            ScratchCache(self._scratch_dir) if self._scratch_dir is not None else None
        )
        logger.info(
            "dataset collection initialised label=%s entries=%d dataset_dir=%s scratch_dir=%s",
            dataset.label,
            len(dataset.entries),
            self._dataset_dir,
            self._scratch_dir,
        )

    @staticmethod
    def _resolve_dataset_dir(dataset_dir: str | Path | None) -> Path | None:
        if dataset_dir in (None, ""):
            return None
        path = Path(dataset_dir).resolve()
        return path if path.is_dir() else None

    @staticmethod
    def _resolve_scratch_dir(scratch_dir: str | Path | None) -> Path | None:
        return resolve_cache_root(scratch_dir)

    @property
    def dataset_dir(self) -> Path | None:
        return self._dataset_dir

    @property
    def scratch_dir(self) -> Path | None:
        return self._scratch_dir

    def list_entries(self) -> list[DatasetEntry]:
        return list(self.dataset.entries)

    def list_labels(self) -> list[str]:
        return [entry.label for entry in self.dataset.entries]

    def get_entry(self, label: str) -> DatasetEntry:
        try:
            return self._entries_by_label[label]
        except KeyError as exc:
            raise KeyError(f"unknown dataset entry label: {label}") from exc

    def list_by_type(self, type_name: str) -> list[DatasetEntry]:
        return [entry for entry in self.dataset.entries if entry.type == type_name]

    def list_by_role(self, role_name: str) -> list[DatasetEntry]:
        return [entry for entry in self.dataset.entries if entry.role == role_name]

    def list_variants(self, key: str) -> list[DatasetEntry]:
        """Return all variants matching a label, role, or type.

        Preference is:
        1. exact label match
        2. role match
        3. type match
        """
        if key in self._entries_by_label:
            base = self._entries_by_label[key]
            if base.role:
                siblings = [e for e in self.dataset.entries if e.role == base.role]
                if len(siblings) > 1:
                    return siblings
            if base.type:
                siblings = [e for e in self.dataset.entries if e.type == base.type]
                if len(siblings) > 1:
                    return siblings
            return [base]

        by_role = self.list_by_role(key)
        if by_role:
            return by_role

        return self.list_by_type(key)

    def grouped_variants(self) -> dict[str, list[DatasetEntry]]:
        grouped: dict[str, list[DatasetEntry]] = defaultdict(list)
        for entry in self.dataset.entries:
            key = entry.role or entry.type or entry.label
            grouped[key].append(entry)
        return dict(grouped)

    def get_aspect(self, label: str) -> Aspect:
        entry = self.get_entry(label)
        if not entry.aspect_urn:
            raise ValueError(f"dataset entry {label!r} does not reference an aspect")
        return self.ivcap.get_aspect(entry.aspect_urn)

    def get_artifact(self, label: str) -> ArtifactLike:
        entry = self.get_entry(label)
        if not entry.artifact_urn:
            raise ValueError(f"dataset entry {label!r} does not reference an artifact")
        urn, _member = self._split_artifact_urn(entry.artifact_urn)
        if urn.startswith("urn:file://"):
            path = Path(urn[len("urn:file://") :])
            if path.is_dir():
                raise ValueError(
                    f"dataset entry {label!r} points at a local directory artifact; use materialize() to resolve a member"
                )
        return self.ivcap.get_artifact(urn)

    def materialize(self, label: str) -> Path:
        """Return a local path for the entry, using scratch cache when available.

        Supports whole-artifact materialization and tar-archive member extraction.
        """
        entry = self.get_entry(label)
        logger.info(
            "materializing dataset entry label=%s dataset_path=%s artifact_urn=%s aspect_urn=%s",
            entry.label,
            entry.dataset_path,
            entry.artifact_urn,
            entry.aspect_urn,
        )
        mounted_path = self._materialize_dataset_path(entry)
        if mounted_path is not None:
            logger.info(
                "using mounted dataset file for label=%s path=%s",
                entry.label,
                mounted_path,
            )
            return mounted_path
        if not entry.artifact_urn:
            raise ValueError(
                f"dataset entry {label!r} does not reference an artifact and cannot be materialized"
            )
        urn, member = self._split_artifact_urn(entry.artifact_urn)

        if urn.startswith("urn:file://"):
            base_path = Path(urn[len("urn:file://") :])
            if base_path.is_dir():
                if not member:
                    raise ValueError(
                        f"dataset entry {label!r} points at a local directory artifact and requires a '#member' fragment"
                    )
                member_path = base_path / member
                if not member_path.is_file():
                    raise FileNotFoundError(
                        f"member {member!r} not found under local directory artifact {base_path}"
                    )
                logger.info(
                    "using local directory artifact member for label=%s member=%s path=%s",
                    entry.label,
                    member,
                    member_path,
                )
                return member_path

        artifact = self._resolve_artifact(entry, urn)
        if self._scratch_dir is None:
            if member:
                if isinstance(artifact, LocalFileArtifact):
                    base = Path(artifact.as_local_file())
                    if base.is_dir():
                        member_path = base / member
                        if not member_path.is_file():
                            raise FileNotFoundError(
                                f"member {member!r} not found under local directory artifact {base}"
                            )
                        logger.info(
                            "using local directory artifact member without scratch for label=%s member=%s path=%s",
                            entry.label,
                            member,
                            member_path,
                        )
                        return member_path
                raise NotImplementedError(
                    "archive-member materialization requires a scratch cache directory unless the artifact is a local directory"
                )
            path = Path(artifact.as_local_file())
            logger.info(
                "materialized artifact without scratch for label=%s path=%s",
                entry.label,
                path,
            )
            return path

        assert self._cache is not None
        if member:
            return self._materialize_archive_member(entry, artifact, member)
        return self._materialize_whole_artifact(entry, artifact)

    def _materialize_whole_artifact(
        self, entry: DatasetEntry, artifact: ArtifactLike
    ) -> Path:
        assert self._cache is not None
        handle = self._cache.entry(
            "artifact", entry.label, self._entry_filename(entry, artifact)
        )
        if self._cache.exists(handle):
            self._cache.touch(
                handle, label=entry.label, artifact_urn=entry.artifact_urn
            )
            logger.info(
                "scratch cache hit for artifact label=%s path=%s",
                entry.label,
                handle.payload_path,
            )
            return handle.payload_path

        source = Path(artifact.as_local_file())
        if isinstance(artifact, LocalFileArtifact):
            logger.info(
                "copying local artifact into scratch cache for label=%s source=%s target=%s",
                entry.label,
                source,
                handle.payload_path,
            )
            return self._cache.store_file(
                handle,
                source,
                label=entry.label,
                artifact_urn=entry.artifact_urn,
                content_type=entry.content_type,
                content_encoding=entry.content_encoding,
            )

        logger.info(
            "downloading artifact into scratch cache for label=%s urn=%s target=%s",
            entry.label,
            entry.artifact_urn,
            handle.payload_path,
        )
        artifact.as_local_file(handle.payload_path, reuse_if_exists=True)
        self._cache.touch(
            handle,
            label=entry.label,
            artifact_urn=entry.artifact_urn,
            content_type=entry.content_type,
            content_encoding=entry.content_encoding,
        )
        return handle.payload_path

    def _resolve_artifact(self, entry: DatasetEntry, urn: str) -> ArtifactLike:
        try:
            return self.ivcap.get_artifact(urn)
        except ValueError as exc:
            if urn.startswith("urn:file://"):
                parsed = Path(urn.removeprefix("urn:file://").split("#", 1)[0])
                raise ValueError(
                    f"dataset entry {entry.label!r} exists, but after checking any mounted dataset_path and scratch cache, "
                    f"its referenced local artifact path {parsed!s} does not exist"
                ) from exc
            raise

    def _materialize_archive_member(
        self,
        entry: DatasetEntry,
        artifact: ArtifactLike,
        member: str,
    ) -> Path:
        assert self._cache is not None
        member_name = Path(member).name or entry.label
        handle = self._cache.entry("member", entry.label, member_name)
        if self._cache.exists(handle):
            self._cache.touch(
                handle,
                label=entry.label,
                artifact_urn=entry.artifact_urn,
                member=member,
            )
            logger.info(
                "scratch cache hit for archive member label=%s member=%s path=%s",
                entry.label,
                member,
                handle.payload_path,
            )
            return handle.payload_path

        archive_path = self._materialize_whole_artifact(entry, artifact)
        if archive_path.is_dir():
            member_path = archive_path / member
            if not member_path.is_file():
                raise FileNotFoundError(
                    f"member {member!r} not found under local directory artifact {archive_path}"
                )
            logger.info(
                "using member from local directory artifact label=%s member=%s path=%s",
                entry.label,
                member,
                member_path,
            )
            return member_path
        if not self._is_tar_artifact(artifact):
            raise NotImplementedError(
                "archive-member materialization is currently implemented for tar-based archives only"
            )
        logger.info(
            "extracting archive member into scratch cache label=%s member=%s archive=%s target=%s",
            entry.label,
            member,
            archive_path,
            handle.payload_path,
        )
        return self._cache.extract_tar_member(
            handle,
            archive_path,
            member,
            label=entry.label,
            artifact_urn=entry.artifact_urn,
            content_type=entry.content_type,
            content_encoding=entry.content_encoding,
        )

    def _materialize_dataset_path(self, entry: DatasetEntry) -> Path | None:
        if self._dataset_dir is None or not entry.dataset_path:
            return None
        candidate = (self._dataset_dir / entry.dataset_path).resolve()
        if not candidate.is_relative_to(self._dataset_dir):
            logger.warning(
                "ignoring dataset_path outside DATASET_DIR for label=%s dataset_dir=%s dataset_path=%s resolved=%s",
                entry.label,
                self._dataset_dir,
                entry.dataset_path,
                candidate,
            )
            return None
        if candidate.is_file():
            return candidate
        logger.info(
            "dataset_path not present under DATASET_DIR for label=%s dataset_dir=%s dataset_path=%s",
            entry.label,
            self._dataset_dir,
            entry.dataset_path,
        )
        return None

    @staticmethod
    def _is_tar_artifact(artifact: ArtifactLike) -> bool:
        return bool(getattr(artifact, "is_tar_file", False))

    @staticmethod
    def _entry_filename(entry: DatasetEntry, artifact: ArtifactLike) -> str:
        name = getattr(artifact, "name", None)
        if name:
            return Path(name).name
        if entry.artifact_urn:
            parsed = urlparse(entry.artifact_urn.removeprefix("urn:"))
            candidate = Path(parsed.path).name
            if candidate:
                return candidate
        if entry.title:
            return Path(entry.title).name
        return entry.label

    @staticmethod
    def _split_artifact_urn(artifact_urn: str) -> tuple[str, str | None]:
        if "#" not in artifact_urn:
            return artifact_urn, None
        urn, member = artifact_urn.split("#", 1)
        return urn, member or None


__all__ = ["ArtifactLike", "DefaultDatasetEntryDownloader", "DatasetCollection"]
