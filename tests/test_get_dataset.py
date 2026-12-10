"""Offline tests for loading dataset aspect records without resolving entries."""

import httpx
import pytest
from pydantic import ValidationError

from ivcap_client import IVCAP, DatasetAspect, LocalIVCAP
from ivcap_client.client.client import AuthenticatedClient
from ivcap_client.exception import ResourceNotFound

DATASET_SCHEMA = "urn:ivcap:schema:dataset.1"
ASPECT_URN = "urn:ivcap:aspect:3c106b03-3515-4e78-a733-53b496730e3e"
ENTITY_URN = "urn:ivcap:artifact:example"
CONTENT = {
    "$schema": DATASET_SCHEMA,
    "label": "sample",
    "entries": [{"label": "readme", "artifact_urn": "urn:ivcap:artifact:missing"}],
}


@pytest.fixture
def local_client(tmp_path):
    return LocalIVCAP(base_dir=tmp_path / "ivcap")


def test_get_dataset_local_roundtrip_without_materializing(local_client, monkeypatch):
    created = local_client.add_aspect(ENTITY_URN, CONTENT)
    # A fresh client must load the saved record, not an in-memory copy.
    client = IVCAP.local(base_dir=local_client.base_dir)
    monkeypatch.setattr(
        client, "get_artifact", lambda *args: pytest.fail("must not fetch entries")
    )
    dataset = client.get_dataset(created.id)

    assert isinstance(dataset, DatasetAspect)
    assert dataset.label == "sample"
    assert dataset.entries[0].artifact_urn == "urn:ivcap:artifact:missing"
    assert client.get_aspect(created.id).entity == ENTITY_URN


def test_get_dataset_missing_aspect(local_client):
    with pytest.raises(ResourceNotFound, match="urn:ivcap:aspect:"):
        local_client.get_dataset(ASPECT_URN)


def test_get_dataset_rejects_entity_urn(local_client, monkeypatch):
    monkeypatch.setattr(
        local_client, "get_aspect", lambda *args: pytest.fail("must not fetch")
    )
    with pytest.raises(ValueError, match="aspect URN"):
        local_client.get_dataset(ENTITY_URN)


def test_get_dataset_rejects_wrong_record_schema(local_client):
    created = local_client.add_aspect(ENTITY_URN, CONTENT, schema="urn:test:other.1")
    with pytest.raises(ValueError, match="urn:test:other.1"):
        local_client.get_dataset(created.id)


@pytest.mark.parametrize(
    "content",
    [
        {**CONTENT, "entries": [{"label": "broken"}]},
        {**CONTENT, "$schema": "urn:test:other.1"},
    ],
)
def test_get_dataset_rejects_invalid_content(local_client, content):
    created = local_client.add_aspect(ENTITY_URN, content, schema=DATASET_SCHEMA)
    with pytest.raises(ValidationError):
        local_client.get_dataset(created.id)


def _platform_client(handler):
    client = IVCAP(url="http://test", token="token")
    client._client = AuthenticatedClient(
        base_url="http://test",
        token="token",
        httpx_args={"transport": httpx.MockTransport(handler)},
    )
    return client


def test_get_dataset_platform_reads_only_aspect():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "account": "urn:ivcap:account:1",
                "asserter": "urn:ivcap:user:1",
                "content": CONTENT,
                "content-type": "application/json",
                "entity": ENTITY_URN,
                "id": ASPECT_URN,
                "links": [],
                "policy": "urn:ivcap:policy:ivcap.open.aspect",
                "schema": DATASET_SCHEMA,
                "valid-from": "2026-11-22T11:31:16Z",
            },
        )

    dataset = _platform_client(handler).get_dataset(ASPECT_URN)
    assert isinstance(dataset, DatasetAspect)
    assert dataset.entries[0].artifact_urn == "urn:ivcap:artifact:missing"
    assert [(r.method, r.url.path) for r in requests] == [
        ("GET", f"/1/aspects/{ASPECT_URN}")
    ]


def test_get_dataset_platform_404_is_resource_not_found():
    def handler(request):
        return httpx.Response(404, json={"id": ASPECT_URN, "message": "not found"})

    with pytest.raises(ResourceNotFound, match="urn:ivcap:aspect:"):
        _platform_client(handler).get_dataset(ASPECT_URN)
