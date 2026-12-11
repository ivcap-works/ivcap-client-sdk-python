# Dataset aspects and loaders

A **dataset aspect** describes a group of entries using the generic schema URN
`urn:ivcap:schema:dataset.1`. An entry has a stable `label` and, once resolved,
**exactly one** of `artifact_urn` or `aspect_urn`. Optional fields include
`role`, `type`, `dataset_path`, `content_type`, `original_source`, and metadata.
`DatasetAspect`, `DatasetEntry`, `OriginalSource`, `DatasetCollection`, and the
loader APIs are provided by `ivcap-client` without `ivcap-service` or
`ivcap-genomics`.

For AI-assisted workflows, see the [Agent Guide](../agent.md), which includes
the same dataset APIs and the rest of the public client surface.

This is **not** the DataFabric [Collection](collections.md) feature:
`DatasetCollection` is a client-side wrapper around one dataset aspect, while
`Collection` manages membership aspects attached to a collection entity.

## Read a resolved dataset

If a dataset aspect is already stored, load it by its **aspect URN** (not the
entity URN) in either platform or local mode:

```python
from ivcap_client import IVCAP, DatasetCollection

ivcap = IVCAP()  # or IVCAP.local(base_dir="/tmp/my-ivcap-local")
dataset = ivcap.get_dataset("urn:ivcap:aspect:<uuid>")
collection = DatasetCollection(dataset, ivcap)
print(collection.list_labels())
```

`get_dataset` reads the aspect record, requires its schema to be
`urn:ivcap:schema:dataset.1`, and validates its content as a `DatasetAspect`.
It raises `ResourceNotFound` if the aspect is missing, `ValueError` for a
non-aspect URN or wrong record schema, and Pydantic `ValidationError` for
invalid content. It does **not** download, upload, or materialize entries;
`DatasetCollection.materialize(label)` is an explicit separate step. Loading
by entity URN is not supported because an entity can have multiple aspects.

For an in-memory resolved payload, validate it directly:

```python
from ivcap_client import DatasetAspect, DatasetCollection, IVCAP

ivcap = IVCAP.local(base_dir="/tmp/my-ivcap-local")
payload = {
    "$schema": "urn:ivcap:schema:dataset.1",
    "label": "my-files",
    "entries": [
        {"label": "readme", "artifact_urn": "urn:file:///tmp/readme.txt", "role": "documentation"}
    ],
}
dataset = DatasetAspect.model_validate(payload)
collection = DatasetCollection(dataset, ivcap, scratch_dir="/tmp/my-scratch")
print(collection.list_labels())
print(collection.list_by_role("documentation"))
path = collection.materialize("readme")  # the file must exist
```

Use `get_entry(label)`, `list_by_type(type_name)`, `list_variants(key)` (label,
then role, then type), or `grouped_variants()` to inspect entries.
`get_artifact(label)` and `get_aspect(label)` retrieve the corresponding
resource. `materialize(label)` returns a local `Path` for an artifact-backed
entry; it cannot materialize an aspect-only entry.

If `DATASET_DIR` names an existing directory and an entry has a `dataset_path`,
`materialize` prefers that mounted file. It ignores paths escaping the mount
and falls back to the artifact. For tar archive fragments such as
`artifact_urn="urn:ivcap:artifact:...#folder/member.txt"`, it extracts the
member into scratch; this currently supports tar archives, not arbitrary ZIP
members. A local directory artifact can also supply a `#member` directly.
The scratch root comes from `scratch_dir`, then `SCRATCH_DIR`, then an existing
`/scratch`; without scratch, archive-member extraction requires a local
directory artifact. `ScratchCache` uses best-effort disk-usage-based eviction.

## Resolve a source-only draft

A draft may omit `$schema` and contain entries with `original_source` but no
artifact/aspect URN. **It is not yet a valid `DatasetAspect`.** Pass it to
`resolve_dataset` to download and upload each source-only entry, then validate
the completed dataset:

```python
from pathlib import Path
from ivcap_client import IVCAP, resolve_dataset

source = Path("/tmp/photo.jpg")  # supply an existing file
ivcap = IVCAP.local(base_dir="/tmp/my-ivcap-local")
draft = {
    "label": "my-photo",
    "entries": [
        {"label": "image-1", "original_source": {"source": "local", "url": source.as_uri()}}
    ],
}
dataset = resolve_dataset(draft, ivcap)
print(dataset.model_dump(by_alias=True)["$schema"])
print(dataset.entries[0].artifact_urn)
```

The default `DefaultDatasetEntryDownloader` accepts `file://` and HTTP(S)
source URLs, reports optional byte progress, and uploads artifacts using the
provided client. `resolve_dataset` leaves already-referenced entries alone;
it validates all entries after resolving the draft. It can return additional
derived entries produced by a custom downloader. Resolution **has side
effects**: it can fetch remote bytes and create artifacts; it does not
automatically attach a dataset aspect to an entity. To publish one explicitly,
call `ivcap.add_aspect(entity=..., aspect=dataset.model_dump(by_alias=True))`.

`DefaultDatasetEntryDownloader(ivcap, cache_dir=...)` can cache downloaded
bytes and processed-entry manifests. Without an explicit `cache_dir`, it uses
`CACHE_DIR` if set; cached results are reused on later calls. This downloader
cache is distinct from the `SCRATCH_DIR` cache used by `DatasetCollection`.

## Register a source loader

Supply an ordered list of `DatasetLoader` instances for source-specific
handling. The **first** plugin whose `matches(raw_original_source)` returns
true wins; if none matches, the generic URL downloader is used.

```python
from ivcap_client import DatasetLoader, DefaultDatasetEntryDownloader, resolve_dataset

loader = DatasetLoader(
    matches=lambda raw: raw.get("source") == "example-files",
    prepare_source=lambda raw, role: {
        **raw,
        "url": f"file:///tmp/{raw['filename']}",
    },
    downloader=lambda ivcap: DefaultDatasetEntryDownloader(ivcap),
)
dataset = resolve_dataset(
    {"entries": [{
        "label": "example",
        "original_source": {"source": "example-files", "filename": "photo.jpg"},
    }]},
    ivcap,
    loaders=[loader],
    progress=lambda label, done, total: print(label, done, total),
)
```

`prepare_source` is optional; it runs before `OriginalSource` validation and
receives the raw source dictionary and the entry role. The downloader factory
receives the IVCAP client and returns an object with
`download(entry, logging=None, progress=None) -> list[DatasetEntry]`.
Pass `logging=<logging.Logger>` to `resolve_dataset` to forward a logger to
downloaders. A domain package can implement the loader without adding a
domain-specific dependency to `ivcap-client`: for instance, genomics supplies
an NCBI loader that expands accessions to URLs and uses NCBI role handlers.

For a ready-to-run local import, see the [photo dataset example](../examples/datasets.md).

## Schema validation

`DatasetAspect` uses `@with_schema("urn:ivcap:schema:dataset.1", aspect_refs=False)`.
The model supplies `$schema` when it is absent and rejects a different URN.
The `aspect_refs=False` option ensures that an entry's `aspect_urn` is kept
as a reference even when a Pydantic resolver context is supplied. See
[Schema-tagged models](schema-models.md) for the decorator and resolver API.