#
# Copyright (c) 2023-2026 Commonwealth Scientific and Industrial Research Organisation (CSIRO). All rights reserved.
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file. See the AUTHORS file for names of contributors.
#
"""A client library for accessing IVCAP"""

# read version from installed package
try:  # Python < 3.10 (backport)
    from importlib_metadata import version
except ImportError:
    from importlib.metadata import version
try:
    __version__ = version("ivcap_client")
except Exception:
    __version__ = "???"  # should only happen when running the local examples

from .artifact import Artifact, DataUrlArtifact, LocalFileArtifact, TarMember
from .aspect import LocalAspect
from .aspect_ref import (
    ASPECT_RESOLVER_CONTEXT_KEY,
    ASPECT_URN,
    AspectUrn,
    make_aspect_resolver,
    resolve_aspect_refs,
    resolve_json_pointer,
    with_aspect_refs,
)
from .collection import Collection, CollectionItem
from .dataset import DatasetCollection, DefaultDatasetEntryDownloader
from .dataset_cache import CacheHandle, ScratchCache, resolve_cache_root
from .dataset_loader import DatasetLoader, resolve_dataset
from .dataset_model import (
    DatasetAspect,
    DatasetEntry,
    DatasetEntryDownloader,
    OriginalSource,
)
from .ivcap import IVCAP, URN, LocalIVCAP
from .job import Job, JobEvent, JobStatus
from .order import Order
from .schema import with_schema
from .secret import Secret
from .service import Service
# from .metadata import Metadata

# __all__ = (
#     "IVCAP",
# )
