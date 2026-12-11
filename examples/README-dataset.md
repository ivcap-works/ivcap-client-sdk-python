# Dataset import example

For agent-assisted SDK usage see [AGENTS.md](../AGENTS.md); for the full user
workflow see the [dataset guide](../docs/docs/guides/datasets.md).

`photo.json` is an **import draft**, not yet a valid `DatasetAspect`: its image
has an `original_source` but no artifact URN. The SDK downloader fetches the
image and uploads it as a *local* IVCAP artifact; only then does the script
validate and print the completed dataset aspect.

From the SDK repository root (after `poetry install`):

```sh
poetry run python examples/import_dataset.py examples/photo.json > /tmp/photo-resolved.json
```

This command **downloads from `picsum.photos` and writes an artifact** under
`examples/ivcap_local/` by default. Use `--local-dir /tmp/photo-artifacts`
to put the artifact somewhere else; the emitted JSON goes to stdout. An
internet connection is required for the supplied image URL. You can instead
change `original_source.url` to a local `file:///absolute/path/image.jpg` URL.
The resolved JSON contains the canonical
`"$schema": "urn:ivcap:schema:dataset.1"` and an `artifact_urn` for the image.
No aspect is published to a remote deployment by this example.
To read a previously stored dataset aspect instead, call
`ivcap.get_dataset(aspect_urn)`; this validates the stored record without
downloading or uploading entries. A resolved JSON file is not an aspect URN.

To check the resolved JSON without downloading again:

```sh
poetry run python -c 'import json, sys; from ivcap_client import DatasetAspect; print(DatasetAspect.model_validate(json.load(open(sys.argv[1]))).label)' /tmp/photo-resolved.json
```

The input draft omits `$schema`. The SDK's `DatasetAspect` model supplies the
generic `urn:ivcap:schema:dataset.1` aspect schema URN in the resolved output;
it is not specific to photos. The Pydantic model validates the resolved data.

Applications can call `ivcap_client.resolve_dataset(payload, ivcap)` directly.
Pass `loaders=[DatasetLoader(matches=..., prepare_source=..., downloader=...)]`
for domain-specific sources (first matching loader wins); unmatched entries
use the default URL downloader. For example, the genomics importer registers
an NCBI loader to construct URLs from accessions and dispatch to its role
handlers. The SDK itself does not depend on genomics or service packages.