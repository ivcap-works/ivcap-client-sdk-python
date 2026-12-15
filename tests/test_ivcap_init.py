"""Tests for IVCAP class initialisation and simple factory methods.

No network connection is required – these tests exercise the constructor's
argument/env-var resolution logic and the lightweight factory helpers
(get_service, get_order, get_artifact with a local file path).
"""

import asyncio

import httpx
import pytest

from ivcap_client.artifact import LocalFileArtifact
from ivcap_client.ivcap import IVCAP
from ivcap_client.order import Order
from ivcap_client.service import Service

# ---------------------------------------------------------------------------
# Constructor – missing/invalid arguments
# ---------------------------------------------------------------------------


def test_ivcap_init_requires_url(monkeypatch):
    monkeypatch.delenv("IVCAP_URL", raising=False)
    monkeypatch.delenv("IVCAP_BASE_URL", raising=False)
    with pytest.raises(ValueError, match="url"):
        IVCAP(token="tok")


def test_ivcap_init_requires_token_for_external_url(monkeypatch):
    monkeypatch.delenv("IVCAP_JWT", raising=False)
    monkeypatch.delenv("IVCAP_TOKEN", raising=False)
    with pytest.raises(ValueError, match="token"):
        IVCAP(url="http://example.com")


# ---------------------------------------------------------------------------
# Constructor – environment-variable resolution
# ---------------------------------------------------------------------------


def test_ivcap_init_url_from_ivcap_url_env(monkeypatch):
    monkeypatch.setenv("IVCAP_URL", "http://from-env.example.com")
    monkeypatch.delenv("IVCAP_BASE_URL", raising=False)
    iv = IVCAP(token="tok")
    assert iv.url == "http://from-env.example.com"


def test_ivcap_init_token_from_env(monkeypatch):
    monkeypatch.setenv("IVCAP_JWT", "env-token")
    monkeypatch.delenv("IVCAP_BASE_URL", raising=False)
    # Should not raise even though no explicit token is passed
    iv = IVCAP(url="http://example.com")
    assert iv._token == "env-token"


def test_ivcap_init_token_from_alias_env(monkeypatch):
    monkeypatch.delenv("IVCAP_JWT", raising=False)
    monkeypatch.setenv("IVCAP_TOKEN", "alias-token")
    iv = IVCAP(url="http://example.com")
    assert iv._token == "alias-token"
    assert (
        iv._client.get_httpx_client().headers["Authorization"] == "Bearer alias-token"
    )


def test_ivcap_init_jwt_env_precedes_alias(monkeypatch):
    monkeypatch.setenv("IVCAP_JWT", "jwt-token")
    monkeypatch.setenv("IVCAP_TOKEN", "alias-token")
    iv = IVCAP(url="http://example.com")
    assert iv._token == "jwt-token"


def test_ivcap_init_explicit_token_precedes_env(monkeypatch):
    monkeypatch.setenv("IVCAP_JWT", "jwt-token")
    monkeypatch.setenv("IVCAP_TOKEN", "alias-token")
    iv = IVCAP(url="http://example.com", token="explicit-token")
    assert iv._token == "explicit-token"


def test_ivcap_init_inside_platform_via_base_url_env(monkeypatch):
    """IVCAP_BASE_URL triggers 'inside_platform' mode: no token required."""
    monkeypatch.setenv("IVCAP_BASE_URL", "http://platform.internal")
    monkeypatch.delenv("IVCAP_URL", raising=False)
    monkeypatch.delenv("IVCAP_JWT", raising=False)
    iv = IVCAP()
    assert iv.url == "http://platform.internal"


@pytest.mark.parametrize("inside_platform", [False, True])
def test_project_header_from_environment_on_platform_requests(
    monkeypatch, inside_platform
):
    project_id = "urn:ivcap:project:27cd35e9-aa57-4e53-a48a-247165d28885"
    monkeypatch.setenv("IVCAP_PROJECT_ID", project_id)
    monkeypatch.delenv("IVCAP_URL", raising=False)
    if inside_platform:
        monkeypatch.setenv("IVCAP_BASE_URL", "http://platform.internal")
        iv = IVCAP()
    else:
        monkeypatch.delenv("IVCAP_BASE_URL", raising=False)
        iv = IVCAP(url="http://example.com", token="tok")

    def handler(request):
        assert request.headers["Ivcap-Project"] == project_id
        assert request.headers.get("Authorization") == (
            None if inside_platform else "Bearer tok"
        )
        return httpx.Response(200)

    iv._client._httpx_args["transport"] = httpx.MockTransport(handler)
    iv._client.get_httpx_client().get("/1/test")


def test_explicit_project_id_overrides_environment(monkeypatch):
    monkeypatch.setenv("IVCAP_PROJECT_ID", "urn:ivcap:project:from-env")
    iv = IVCAP(
        url="http://example.com", token="tok", project_id="urn:ivcap:project:explicit"
    )
    assert iv._project_id == "urn:ivcap:project:explicit"
    assert (
        iv._client.get_httpx_client().headers["Ivcap-Project"]
        == "urn:ivcap:project:explicit"
    )


def test_no_project_header_when_project_is_unset(monkeypatch):
    monkeypatch.delenv("IVCAP_PROJECT_ID", raising=False)
    iv = IVCAP(url="http://example.com", token="tok")
    assert "Ivcap-Project" not in iv._client.get_httpx_client().headers


def test_project_header_on_async_requests(monkeypatch):
    monkeypatch.delenv("IVCAP_PROJECT_ID", raising=False)
    project_id = "urn:ivcap:project:async"

    def handler(request):
        assert request.headers["Ivcap-Project"] == project_id
        return httpx.Response(200)

    iv = IVCAP(url="http://example.com", token="tok", project_id=project_id)
    iv._client._httpx_args["transport"] = httpx.MockTransport(handler)

    async def send_request():
        async with iv._client.get_async_httpx_client() as client:
            await client.get("/1/test")

    asyncio.run(send_request())


# ---------------------------------------------------------------------------
# __repr__
# ---------------------------------------------------------------------------


def test_ivcap_repr():
    iv = IVCAP(url="http://example.com", token="tok")
    assert "http://example.com" in repr(iv)


# ---------------------------------------------------------------------------
# get_service – lightweight (no HTTP, just wraps the id)
# ---------------------------------------------------------------------------


def test_get_service_returns_service_with_id():
    iv = IVCAP(url="http://example.com", token="tok")
    svc = iv.get_service("urn:ivcap:service:test")
    assert isinstance(svc, Service)
    assert svc.id == "urn:ivcap:service:test"


# ---------------------------------------------------------------------------
# get_order – lightweight (no HTTP, just wraps the id)
# ---------------------------------------------------------------------------


def test_get_order_returns_order_with_id():
    iv = IVCAP(url="http://example.com", token="tok")
    order = iv.get_order("urn:ivcap:order:test")
    assert isinstance(order, Order)
    assert order.id == "urn:ivcap:order:test"


# ---------------------------------------------------------------------------
# get_artifact – local-file shortcut (no HTTP needed)
# ---------------------------------------------------------------------------


def test_get_artifact_urn_file_scheme(tmp_path):
    f = tmp_path / "sample.txt"
    f.write_text("hello")
    iv = IVCAP(url="http://example.com", token="tok")
    art = iv.get_artifact(f"urn:file://{f}")
    assert isinstance(art, LocalFileArtifact)


def test_get_artifact_bare_file_scheme(tmp_path):
    f = tmp_path / "sample.txt"
    f.write_text("hello")
    iv = IVCAP(url="http://example.com", token="tok")
    art = iv.get_artifact(f"file://{f}")
    assert isinstance(art, LocalFileArtifact)


# ---------------------------------------------------------------------------
# artifact_for_file – returns None when file not yet uploaded
# ---------------------------------------------------------------------------


def test_artifact_for_file_returns_none_when_not_uploaded(tmp_path):
    f = tmp_path / "new.txt"
    f.write_text("data")
    iv = IVCAP(url="http://example.com", token="tok")
    result = iv.artifact_for_file(str(f))
    assert result is None


# ---------------------------------------------------------------------------
# Auto-detection: IVCAP() falls back to LocalIVCAP when no URL is set
# ---------------------------------------------------------------------------


def test_ivcap_auto_detects_local_when_no_url(monkeypatch):
    """IVCAP() with no URL env vars and no explicit token returns LocalIVCAP."""
    from ivcap_client.artifact import LocalIVCAP

    monkeypatch.delenv("IVCAP_URL", raising=False)
    monkeypatch.delenv("IVCAP_BASE_URL", raising=False)
    monkeypatch.delenv("IVCAP_LOCAL_DIR", raising=False)

    ivcap = IVCAP()
    assert isinstance(ivcap, LocalIVCAP)
    assert str(ivcap.base_dir) == "ivcap_local"


def test_default_local_root_contains_artifacts_and_aspects(monkeypatch, tmp_path):
    monkeypatch.delenv("IVCAP_URL", raising=False)
    monkeypatch.delenv("IVCAP_BASE_URL", raising=False)
    monkeypatch.delenv("IVCAP_LOCAL_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "input.txt"
    source.write_text("hello")

    ivcap = IVCAP()
    artifact = ivcap.upload_artifact(name="input.txt", file_path=str(source))
    aspect = ivcap.add_aspect(
        entity=artifact.id, aspect={"$schema": "urn:test:schema:tag.1"}
    )

    assert (tmp_path / "ivcap_local" / "artifacts" / "input.txt").read_text() == "hello"
    assert (
        tmp_path / "ivcap_local" / "aspects" / f"{aspect.id.rsplit(':', 1)[-1]}.json"
    ).exists()


def test_ivcap_auto_detect_uses_ivcap_local_dir(monkeypatch, tmp_path):
    """IVCAP() auto-detect respects IVCAP_LOCAL_DIR."""
    from ivcap_client.artifact import LocalIVCAP

    monkeypatch.delenv("IVCAP_URL", raising=False)
    monkeypatch.delenv("IVCAP_BASE_URL", raising=False)
    monkeypatch.setenv("IVCAP_LOCAL_DIR", str(tmp_path / "auto-dir"))

    ivcap = IVCAP()
    assert isinstance(ivcap, LocalIVCAP)
    assert str(ivcap.base_dir) == str(tmp_path / "auto-dir")


def test_ivcap_auto_detect_local_can_upload(monkeypatch, tmp_path):
    """IVCAP() in auto-detect local mode can upload artifacts end-to-end."""
    from ivcap_client.artifact import LocalFileArtifact

    monkeypatch.delenv("IVCAP_URL", raising=False)
    monkeypatch.delenv("IVCAP_BASE_URL", raising=False)
    monkeypatch.setenv("IVCAP_LOCAL_DIR", str(tmp_path / "local-store"))

    src = tmp_path / "input.txt"
    src.write_text("auto-detect content")

    ivcap = IVCAP()
    artifact = ivcap.upload_artifact(name="output.txt", file_path=str(src))
    assert isinstance(artifact, LocalFileArtifact)
    # artifacts are written under base_dir/artifacts/
    assert (
        tmp_path / "local-store" / "artifacts" / "output.txt"
    ).read_text() == "auto-detect content"


def test_ivcap_with_explicit_token_and_no_url_still_raises(monkeypatch):
    """Passing an explicit token signals platform intent — should still raise."""
    monkeypatch.delenv("IVCAP_URL", raising=False)
    monkeypatch.delenv("IVCAP_BASE_URL", raising=False)
    with pytest.raises(ValueError, match="url"):
        IVCAP(token="my-jwt")


def test_ivcap_with_url_env_var_is_not_local(monkeypatch):
    """When IVCAP_URL is set, IVCAP() must NOT return LocalIVCAP."""
    from ivcap_client.artifact import LocalIVCAP

    monkeypatch.setenv("IVCAP_URL", "http://example.com")
    monkeypatch.setenv("IVCAP_JWT", "tok")
    monkeypatch.delenv("IVCAP_BASE_URL", raising=False)

    ivcap = IVCAP()
    assert not isinstance(ivcap, LocalIVCAP)
    assert isinstance(ivcap, IVCAP)
