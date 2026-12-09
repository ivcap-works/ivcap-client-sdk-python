# Dataset import example

The SDK repository includes `examples/photo.json`, a source-only dataset
**draft**, and `examples/import_dataset.py`. The script calls
`ivcap_client.resolve_dataset` with a local IVCAP client and prints the
validated dataset aspect to stdout.

From the **SDK repository root**, with its Poetry environment installed:

```sh
poetry run python examples/import_dataset.py examples/photo.json \
  --local-dir /tmp/photo-artifacts > /tmp/photo-resolved.json
```

!!! warning "This command downloads data and creates a local artifact"
    The example URL points to `picsum.photos`. It requires network access and
    writes an image artifact under `/tmp/photo-artifacts`. Without `--local-dir`,
    it writes to `examples/ivcap-artifacts`. It does **not** publish an aspect
    to a remote IVCAP deployment.

To run with a local file instead, copy the draft JSON and replace
`original_source.url` with a `file:///absolute/path/photo.jpg` URI. The output
has the generic `"$schema": "urn:ivcap:schema:dataset.1"` and an
`artifact_urn` for the image; the input draft intentionally omits `$schema`.

For the reusable API, custom loaders, and materialization, see the
[dataset guide](../guides/datasets.md). The repository's
`examples/README-dataset.md` contains the CLI-specific instructions.