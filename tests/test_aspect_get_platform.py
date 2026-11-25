import httpx
import pytest

from ivcap_client.aspect import Aspect
from ivcap_client.client.client import AuthenticatedClient
from ivcap_client.exception import IvcapApiError
from ivcap_client.ivcap import IVCAP

BASE_URL = "http://test"
ASPECT_ID = "urn:ivcap:aspect:3c106b03-3515-4e78-a733-53b496730e3e"


def _aspect_payload():
    return {
        "account": "urn:ivcap:account:1",
        "asserter": "urn:ivcap:user:1",
        "content": {"$schema": "urn:test:schema:tag.1", "tag": "platform"},
        "content-type": "application/json",
        "entity": "urn:ivcap:artifact:xyz",
        "id": ASPECT_ID,
        "links": [],
        "policy": "urn:ivcap:policy:ivcap.open.aspect",
        "schema": "urn:test:schema:tag.1",
        "valid-from": "2026-11-22T11:31:16Z",
    }


def _client_with(handler):
    iv = IVCAP(url=BASE_URL, token="token")
    iv._client = AuthenticatedClient(
        base_url=BASE_URL,
        token="token",
        httpx_args={"transport": httpx.MockTransport(handler)},
    )
    return iv


def test_get_aspect_returns_aspect_by_urn():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        assert request.method == "GET"
        # The generated client percent-encodes the URN in the path.
        assert request.url.path == f"/1/aspects/{ASPECT_ID}"
        return httpx.Response(200, json=_aspect_payload())

    aspect = _client_with(handler).get_aspect(ASPECT_ID)

    assert len(seen) == 1
    assert isinstance(aspect, Aspect)
    assert aspect.id == ASPECT_ID
    assert aspect.entity == "urn:ivcap:artifact:xyz"
    assert aspect.aspect["tag"] == "platform"


def test_get_aspect_accepts_bare_uuid():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        assert request.url.path == f"/1/aspects/{ASPECT_ID}"
        return httpx.Response(200, json=_aspect_payload())

    bare_uuid = ASPECT_ID[len("urn:ivcap:aspect:") :]
    aspect = _client_with(handler).get_aspect(bare_uuid)

    assert len(seen) == 1
    assert aspect.id == ASPECT_ID


def test_get_aspect_error_is_mapped_to_api_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="boom")

    with pytest.raises(IvcapApiError):
        _client_with(handler).get_aspect(ASPECT_ID)
