"""Tests for running IVCAP services as local containers (IVCAP_LOCAL_SERVICES)."""

import io
import json
import os
import stat
import sys
from pathlib import Path

import pytest

from ivcap_client.exception import ResourceNotFound
from ivcap_client.ivcap import IVCAP, LocalIVCAP
from ivcap_client.local_services import load_local_services

SERVICE_ID = "urn:ivcap:service:abc"


def _write_yaml(path, image="tool:local", mode=None):
    lines = [
        "services:",
        "  svc:",
        f"    service_id: {SERVICE_ID}",
        f"    image: {image}",
        "    platform: linux/arm64",
        "    mounts:",
        "      - host: ./data",
        "        container: /data",
        "        readonly: true",
    ]
    if mode:
        lines.append(f"    mode: {mode}")
    path.write_text("\n".join(lines) + "\n")
    return path


def _fake_docker(bin_dir, stdout, exit_code=0):
    """Put a fake 'docker' on PATH that records its argv and prints ``stdout``."""
    log = bin_dir / "argv.json"
    script = bin_dir / "docker"
    script.write_text(
        f"#!{sys.executable}\n"
        "import json, sys\n"
        f"open({str(log)!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
        f"sys.stdout.write({stdout!r})\n"
        f"sys.stderr.write('boom')\n"
        f"sys.exit({exit_code})\n"
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return log


def test_ivcap_selects_local_when_services_env_set(tmp_path, monkeypatch):
    monkeypatch.setenv("IVCAP_LOCAL_SERVICES", str(tmp_path / "s.yaml"))
    monkeypatch.setenv("IVCAP_URL", "https://platform.example")
    monkeypatch.setenv("IVCAP_JWT", "token")
    monkeypatch.setenv("IVCAP_LOCAL_DIR", str(tmp_path / "arts"))
    ivcap = IVCAP()
    assert isinstance(ivcap, LocalIVCAP)
    assert ivcap.base_dir == tmp_path / "arts"


def test_get_service_unknown_id_raises_resource_not_found(tmp_path, monkeypatch):
    path = _write_yaml(tmp_path / "s.yaml")
    monkeypatch.setenv("IVCAP_LOCAL_SERVICES", str(path))
    with pytest.raises(ResourceNotFound):
        LocalIVCAP(base_dir=tmp_path).get_service("urn:ivcap:service:other")


def test_get_service_without_env_raises_value_error(tmp_path, monkeypatch):
    monkeypatch.delenv("IVCAP_LOCAL_SERVICES", raising=False)
    with pytest.raises(ValueError, match="IVCAP_LOCAL_SERVICES"):
        LocalIVCAP(base_dir=tmp_path).get_service(SERVICE_ID)


def test_missing_pyyaml_gives_install_hint(tmp_path, monkeypatch):
    import builtins

    real_import = builtins.__import__

    def no_yaml(name, *args, **kwargs):
        if name == "yaml":
            raise ImportError("no module named yaml")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_yaml)
    path = _write_yaml(tmp_path / "s.yaml")
    with pytest.raises(ImportError, match="pip install pyyaml"):
        load_local_services(path)


def test_unsupported_mode_is_rejected(tmp_path):
    path = _write_yaml(tmp_path / "s.yaml", mode="server")
    with pytest.raises(ValueError, match="only 'one-shot' is supported"):
        load_local_services(path)


def test_request_job_runs_one_shot_container_and_returns_result(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    result = {"$schema": "urn:x", "echo": "hi"}
    argv_log = _fake_docker(bin_dir, json.dumps(result))
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    path = _write_yaml(tmp_path / "s.yaml")
    monkeypatch.setenv("IVCAP_LOCAL_SERVICES", str(path))

    svc = LocalIVCAP(base_dir=tmp_path).get_service(SERVICE_ID)
    job = svc.request_job(io.StringIO(json.dumps({"echo": "hi"})), timeout=0)

    assert job.finished and job.succeeded
    assert job.status(refresh=False).value == "succeeded"
    assert job.result == result
    argv = json.loads(argv_log.read_text())
    assert argv[:2] == ["run", "--rm"]
    assert argv[argv.index("--platform") + 1] == "linux/arm64"
    assert "--test-file" in argv and "--test-without-sidecar" in argv
    assert argv[-4:] == [
        "tool:local",
        "--test-file",
        "/tmp/job.json",
        "--test-without-sidecar",
    ]
    # './data' is resolved against the current working directory
    assert f"{Path('data').resolve()}:/data:ro" in argv


def test_request_job_container_failure_raises(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _fake_docker(bin_dir, "", exit_code=3)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    path = _write_yaml(tmp_path / "s.yaml")
    monkeypatch.setenv("IVCAP_LOCAL_SERVICES", str(path))

    svc = LocalIVCAP(base_dir=tmp_path).get_service(SERVICE_ID)
    with pytest.raises(RuntimeError, match="exited with 3"):
        svc.request_job(io.StringIO(json.dumps({"echo": "hi"})))
