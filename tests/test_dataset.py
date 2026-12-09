"""Offline tests for the client dataset models, cache, and downloader."""

import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
from pydantic import ValidationError

from ivcap_client import (
    IVCAP,
    DatasetAspect,
    DatasetCollection,
    DatasetEntry,
    DatasetLoader,
    DefaultDatasetEntryDownloader,
    OriginalSource,
    ScratchCache,
    resolve_dataset,
)
from ivcap_client.dataset_cache import resolve_cache_root


def test_photo_example_resolves_source_only_entry_offline(tmp_path):
    sdk_root = Path(__file__).resolve().parents[1]
    draft = json.loads((sdk_root / "examples" / "photo.json").read_text())
    assert "$schema" not in draft
    source = tmp_path / "photo.jpg"
    source.write_bytes(b"sample-image")
    draft["entries"][0]["original_source"]["url"] = source.as_uri()
    input_file = tmp_path / "photo.json"
    input_file.write_text(json.dumps(draft))
    result = subprocess.run(
        [
            sys.executable,
            str(sdk_root / "examples" / "import_dataset.py"),
            str(input_file),
            "--local-dir",
            str(tmp_path / "artifacts"),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    dataset = DatasetAspect.model_validate_json(result.stdout)
    assert dataset.schema_ == "urn:ivcap:schema:dataset.1"
    assert dataset.entries[0].artifact_urn is not None
    ivcap = IVCAP.local(base_dir=tmp_path / "artifacts")
    assert (
        Path(
            ivcap.get_artifact(dataset.entries[0].artifact_urn).as_local_file()
        ).read_bytes()
        == b"sample-image"
    )


def test_resolve_dataset_selects_plugin_and_preserves_existing_entries(tmp_path):
    source = tmp_path / "source.txt"
    source.write_text("plugin data")
    ivcap = IVCAP.local(base_dir=tmp_path / "ivcap")
    selected = []
    seen_progress = []

    class DerivedDownloader(DefaultDatasetEntryDownloader):
        def download(self, entry, logging=None, progress=None):
            selected.append(entry.original_source.url)
            primary = super().download(entry, logging=logging, progress=progress)[0]
            return [
                primary,
                primary.model_copy(update={"label": "derived", "role": "index"}),
            ]

    plugin = DatasetLoader(
        matches=lambda source: source.get("source") == "custom",
        prepare_source=lambda source, role: {**source, "url": source_path},
        downloader=lambda client: DerivedDownloader(client),
    )
    source_path = source.as_uri()
    existing = {"label": "existing", "artifact_urn": "urn:ivcap:artifact:existing"}
    payload = {
        "label": "test-set",
        "entries": [
            existing,
            {
                "label": "primary",
                "role": "data",
                "original_source": {"source": "custom"},
            },
        ],
    }
    dataset = resolve_dataset(
        payload,
        ivcap,
        loaders=[plugin],
        progress=lambda label, done, total: seen_progress.append((label, done, total)),
    )
    assert [entry.label for entry in dataset.entries] == [
        "existing",
        "primary",
        "derived",
    ]
    assert selected == [source.as_uri()]
    assert seen_progress == [("primary", len("plugin data"), len("plugin data"))]
    assert payload["entries"][1]["original_source"] == {"source": "custom"}
    assert dataset.entries[1].original_source.url == source.as_uri()


def test_resolve_dataset_falls_back_to_generic_downloader(tmp_path):
    source = tmp_path / "generic.txt"
    source.write_text("generic")
    ivcap = IVCAP.local(base_dir=tmp_path / "ivcap")
    payload = {
        "entries": [
            {
                "label": "generic",
                "original_source": {"source": "other", "url": source.as_uri()},
            }
        ]
    }
    dataset = resolve_dataset(
        payload,
        ivcap,
        loaders=[
            DatasetLoader(
                matches=lambda source: False,
                downloader=lambda client: pytest.fail("unmatched loader was selected"),
            )
        ],
    )
    assert dataset.entries[0].artifact_urn is not None
    assert dataset.entries[0].size_bytes == len("generic")


def test_resolve_dataset_uses_first_matching_loader(tmp_path):
    source = tmp_path / "custom.txt"
    source.write_text("first")
    ivcap = IVCAP.local(base_dir=tmp_path / "ivcap")
    first = DatasetLoader(
        matches=lambda raw: raw.get("source") == "custom",
        prepare_source=lambda raw, role: {**raw, "url": source.as_uri()},
        downloader=lambda client: DefaultDatasetEntryDownloader(client),
    )
    second = DatasetLoader(
        matches=lambda raw: True,
        downloader=lambda client: pytest.fail("second loader must not run"),
    )
    result = resolve_dataset(
        {"entries": [{"label": "custom", "original_source": {"source": "custom"}}]},
        ivcap,
        loaders=[first, second],
    )
    assert result.entries[0].size_bytes == 5


def test_resolve_dataset_rejects_invalid_entries_without_download(tmp_path):
    ivcap = IVCAP.local(base_dir=tmp_path / "ivcap")
    with pytest.raises(ValueError, match="dataset entries must be JSON objects"):
        resolve_dataset({"entries": ["invalid"]}, ivcap)
    with pytest.raises(ValidationError, match="exactly one"):
        resolve_dataset({"entries": [{"label": "missing-source"}]}, ivcap)
    with pytest.raises(ValueError, match="failed to resolve dataset entry 'bad'"):
        resolve_dataset(
            {"entries": [{"label": "bad", "original_source": {"source": "test"}}]},
            ivcap,
        )
    called = []
    plugin = DatasetLoader(
        matches=lambda source: True,
        downloader=lambda client: called.append(client),
    )
    with pytest.raises(
        ValueError, match="failed to resolve dataset entry 'invalid label'"
    ):
        resolve_dataset(
            {
                "entries": [
                    {
                        "label": "invalid label",
                        "original_source": {"source": "test", "url": "file:///missing"},
                    }
                ]
            },
            ivcap,
            loaders=[plugin],
        )
    assert called == []


def test_dataset_models_validate_and_preserve_legacy_source():
    dataset = DatasetAspect.model_validate(
        {
            "$schema": "urn:ivcap:schema:dataset.1",
            "label": "sample",
            "entries": [
                {
                    "label": "example",
                    "artifact_urn": "urn:ivcap:artifact:example",
                    "original_source": {
                        "source": "test",
                        "url": "file:///example.txt",
                        "extract_method": "copy",
                    },
                }
            ],
        }
    )
    assert dataset.entries[0].original_source == OriginalSource(
        source="test", url="file:///example.txt", download_mathod="copy"
    )
    assert (
        DatasetAspect.model_validate_json(dataset.model_dump_json(by_alias=True))
        == dataset
    )
    with pytest.raises(ValidationError, match="exactly one"):
        DatasetEntry(
            label="bad", artifact_urn="urn:artifact:one", aspect_urn="urn:aspect:two"
        )


def test_dataset_aspect_schema_decorator_preserves_validation_and_aliases():
    schema = "urn:ivcap:schema:dataset.1"
    empty = DatasetAspect()
    assert empty.schema_ == schema
    assert empty.model_dump()["$schema"] == schema
    assert json.loads(empty.model_dump_json())["$schema"] == schema
    assert DatasetAspect.model_validate({"schema_": schema}) == empty
    assert DatasetAspect.model_validate({"$schema": schema}) == empty
    assert DatasetAspect.model_validate({"artifacts": []}) == empty
    with pytest.raises(ValidationError, match="\\$schema must be"):
        DatasetAspect.model_validate({"$schema": "urn:wrong:schema"})
    with pytest.raises(ValidationError, match="\\$schema must be"):
        DatasetAspect.model_validate({"schema_": "urn:wrong:schema"})


def test_dataset_aspect_does_not_resolve_entry_aspect_urns():
    urn = "urn:ivcap:aspect:example#/member"
    dataset = DatasetAspect.model_validate(
        {"entries": [{"label": "external", "aspect_urn": urn}]},
        context={"resolve_aspect": lambda _: pytest.fail("must keep aspect URNs")},
    )
    assert dataset.entries[0].aspect_urn == urn


def test_downloader_uploads_local_source_and_reuses_manifest(tmp_path):
    source = tmp_path / "source.txt"
    source.write_text("local data\n")
    ivcap = IVCAP.local(base_dir=tmp_path / "ivcap")
    entry = DatasetEntry(
        label="source",
        aspect_urn="urn:ivcap:aspect:source",
        original_source=OriginalSource(source="test", url=source.as_uri()),
    )
    progress = []
    downloader = DefaultDatasetEntryDownloader(ivcap, cache_dir=tmp_path / "cache")
    result = downloader.download(
        entry, progress=lambda done, total: progress.append((done, total))
    )[0]
    assert result.aspect_urn is None
    assert result.content_type == "text/plain"
    assert result.size_bytes == source.stat().st_size
    assert progress[-1] == (result.size_bytes, result.size_bytes)
    assert (
        ivcap.get_artifact(result.artifact_urn).as_local_file().read_text()
        == "local data\n"
    )

    source.unlink()
    assert downloader.download(entry)[0].artifact_urn == result.artifact_urn


def test_collection_materializes_tar_member_with_scratch_cache(tmp_path, monkeypatch):
    monkeypatch.delenv("DATASET_DIR", raising=False)
    archive = tmp_path / "data.tar"
    member = tmp_path / "member.txt"
    member.write_text("archive content\n")
    with tarfile.open(archive, "w") as tar:
        tar.add(member, arcname="inner/member.txt")
    ivcap = IVCAP.local(base_dir=tmp_path / "ivcap")
    artifact = ivcap.upload_artifact(name="data.tar", file_path=str(archive))
    dataset = DatasetAspect(
        entries=[
            DatasetEntry(label="member", artifact_urn=f"{artifact.id}#inner/member.txt")
        ]
    )
    collection = DatasetCollection(dataset, ivcap, scratch_dir=tmp_path / "scratch")
    materialized = collection.materialize("member")
    assert materialized.read_text() == "archive content\n"
    assert collection.materialize("member") == materialized
    assert materialized.is_relative_to(tmp_path / "scratch")


def test_collection_prefers_mounted_dataset_path(tmp_path, monkeypatch):
    mounted = tmp_path / "mount"
    mounted.mkdir()
    file = mounted / "example.txt"
    file.write_text("mounted\n")
    monkeypatch.setenv("DATASET_DIR", str(mounted))
    dataset = DatasetAspect(
        entries=[
            DatasetEntry(
                label="mounted",
                aspect_urn="urn:aspect:test",
                dataset_path="example.txt",
            )
        ]
    )
    assert (
        DatasetCollection(
            dataset, object(), scratch_dir=tmp_path / "scratch"
        ).materialize("mounted")
        == file
    )


def test_scratch_cache_and_root_resolution(tmp_path, monkeypatch):
    monkeypatch.setenv("SCRATCH_DIR", str(tmp_path))
    assert resolve_cache_root() == tmp_path
    cache = ScratchCache(resolve_cache_root())
    source = tmp_path / "file.txt"
    source.write_text("cached")
    handle = cache.entry("test", "entry", "file.txt")
    assert cache.store_file(handle, source) == handle.payload_path
    assert cache.exists(handle)
    assert cache._read_meta(handle)["size_bytes"] == len("cached")
