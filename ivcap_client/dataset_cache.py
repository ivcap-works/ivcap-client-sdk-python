#
# Copyright (c) 2023-2026 Commonwealth Scientific and Industrial Research Organisation (CSIRO). All rights reserved.
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file. See the AUTHORS file for names of contributors.
#
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tarfile
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CacheHandle:
    key: str
    root: Path
    payload_path: Path
    meta_path: Path


def resolve_cache_root(root: str | Path | None = None) -> Path | None:
    """Resolve the current scratch/cache root.

    Precedence:
    1. explicit `root`
    2. `SCRATCH_DIR`
    3. `/scratch` when it exists
    """
    if root is not None:
        return Path(root)
    env = os.environ.get("SCRATCH_DIR")
    if env:
        return Path(env)
    p = Path("/scratch")
    return p if p.is_dir() else None


class ScratchCache:
    """Scratch-backed cache with simple best-effort eviction.

    Cache layout:

    - <scratch>/ivcap-client-cache/entries/<key>/payload
    - <scratch>/ivcap-client-cache/entries/<key>/meta.json

    Eviction policy:

    - best-effort LRU by `last_accessed_at`
    - triggered before writes when scratch usage is above a configured threshold
    - target usage reduced below a configured target ratio when possible
    """

    META_NAME = "meta.json"

    def __init__(
        self,
        root: str | Path,
        *,
        max_usage_ratio: float = 0.90,
        target_usage_ratio: float = 0.80,
    ) -> None:
        self.root = Path(root)
        self.entries_dir = self.root / "ivcap-client-cache" / "entries"
        self.max_usage_ratio = max_usage_ratio
        self.target_usage_ratio = target_usage_ratio

    def entry(self, namespace: str, label: str, filename: str) -> CacheHandle:
        digest = hashlib.sha256(f"{namespace}:{label}".encode()).hexdigest()[:16]
        key = f"{label}-{digest}"
        root = self.entries_dir / key
        payload = root / filename
        meta = root / self.META_NAME
        return CacheHandle(key=key, root=root, payload_path=payload, meta_path=meta)

    def ensure_capacity(self) -> None:
        usage = self._disk_usage()
        if usage is None:
            return
        total, used, _free = usage
        if total <= 0:
            return
        if used / total < self.max_usage_ratio:
            return
        self._evict_until_below_target(total)

    def exists(self, handle: CacheHandle) -> bool:
        return handle.payload_path.is_file()

    def touch(self, handle: CacheHandle, **updates) -> None:
        now = time.time()
        meta = self._read_meta(handle)
        meta.update(updates)
        meta["last_accessed_at"] = now
        if handle.payload_path.exists():
            meta["size_bytes"] = handle.payload_path.stat().st_size
        handle.root.mkdir(parents=True, exist_ok=True)
        handle.meta_path.write_text(json.dumps(meta, indent=2) + "\n")

    def store_file(self, handle: CacheHandle, source: Path, **meta) -> Path:
        self.ensure_capacity()
        handle.root.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, handle.payload_path)
        self.touch(handle, **meta)
        return handle.payload_path

    def extract_tar_member(
        self, handle: CacheHandle, tar_path: Path, member: str, **meta
    ) -> Path:
        # Do not evict the archive we are about to read from this same cache.
        if not tar_path.is_relative_to(self.entries_dir):
            self.ensure_capacity()
        handle.root.mkdir(parents=True, exist_ok=True)
        with tarfile.open(tar_path, mode="r:*") as tar:
            extracted = tar.extractfile(member)
            if extracted is None:
                raise FileNotFoundError(
                    f"member {member!r} not found in tar archive {tar_path}"
                )
            with handle.payload_path.open("wb") as out:
                shutil.copyfileobj(extracted, out)
        self.touch(handle, member=member, source_archive=str(tar_path), **meta)
        return handle.payload_path

    def _disk_usage(self) -> tuple[int, int, int] | None:
        parent = self.root if self.root.exists() else self.root.parent
        try:
            usage = shutil.disk_usage(parent)
        except FileNotFoundError:
            return None
        return usage.total, usage.used, usage.free

    def _evict_until_below_target(self, total: int) -> None:
        entries = sorted(self._all_entries(), key=lambda item: item[0])
        for _last_accessed, handle, _meta in entries:
            usage = self._disk_usage()
            if usage is None:
                return
            _total, used, _free = usage
            if used / total <= self.target_usage_ratio:
                return
            shutil.rmtree(handle.root, ignore_errors=True)

    def _all_entries(self) -> list[tuple[float, CacheHandle, dict]]:
        out: list[tuple[float, CacheHandle, dict]] = []
        if not self.entries_dir.is_dir():
            return out
        for root in self.entries_dir.iterdir():
            if not root.is_dir():
                continue
            meta_path = root / self.META_NAME
            payloads = [p for p in root.iterdir() if p.name != self.META_NAME]
            if not payloads:
                continue
            payload = payloads[0]
            handle = CacheHandle(
                key=root.name, root=root, payload_path=payload, meta_path=meta_path
            )
            meta = self._read_meta(handle)
            out.append((float(meta.get("last_accessed_at", 0.0)), handle, meta))
        return out

    @staticmethod
    def _read_meta(handle: CacheHandle) -> dict:
        if not handle.meta_path.is_file():
            return {}
        try:
            return json.loads(handle.meta_path.read_text())
        except json.JSONDecodeError:
            return {}
