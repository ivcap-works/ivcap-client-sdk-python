#
# Copyright (c) 2023-2026 Commonwealth Scientific and Industrial Research Organisation (CSIRO). All rights reserved.
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file. See the AUTHORS file for names of contributors.
#
"""Run IVCAP services as local Docker containers.

Used by :class:`~ivcap_client.ivcap.LocalIVCAP` when ``IVCAP_LOCAL_SERVICES``
points at a YAML file. Each entry maps a service URN to a container image.
Jobs run one-shot with ``--test-file --test-without-sidecar``, so the container
exits once the job has finished.
"""

from __future__ import annotations

import io
import json
import subprocess
import tempfile
import uuid
from dataclasses import asdict, dataclass, field, is_dataclass
from pathlib import Path
from typing import Any

from ivcap_client.exception import ResourceNotFound
from ivcap_client.job import JobStatus

_PYYAML_HINT = (
    "IVCAP_LOCAL_SERVICES needs the PyYAML package to read the services file. "
    "Install it with: pip install pyyaml"
)


def _load_yaml(path: Path) -> dict[str, Any]:
    """Read a YAML file, importing PyYAML only when it is needed."""
    try:
        import yaml  # noqa: PLC0415 - optional dependency, imported on demand
    except ImportError as e:
        raise ImportError(_PYYAML_HINT) from e
    with open(path) as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a mapping at the top level")
    return data


@dataclass
class LocalServiceSpec:
    """One service entry from the local services file."""

    service_id: str
    image: str
    platform: str | None = None
    env: dict[str, str] = field(default_factory=dict)
    mounts: list[dict[str, Any]] = field(default_factory=list)


def load_local_services(path: str | Path) -> dict[str, LocalServiceSpec]:
    """Return the service specs in ``path``, keyed by service URN."""
    path = Path(path)
    data = _load_yaml(path)
    specs: dict[str, LocalServiceSpec] = {}
    for name, entry in (data.get("services") or {}).items():
        if "service_id" not in entry or "image" not in entry:
            raise ValueError(f"{path}: service '{name}' needs 'service_id' and 'image'")
        mode = entry.get("mode", "one-shot")
        if mode != "one-shot":
            raise ValueError(
                f"{path}: service '{name}' has mode '{mode}'; only 'one-shot' is supported"
            )
        spec = LocalServiceSpec(
            service_id=entry["service_id"],
            image=entry["image"],
            platform=entry.get("platform"),
            env=dict(entry.get("env") or {}),
            mounts=list(entry.get("mounts") or []),
        )
        specs[spec.service_id] = spec
    return specs


def get_local_service(
    specs: dict[str, LocalServiceSpec], service_id: str
) -> LocalService:
    """Return a runnable service for ``service_id``, or raise ``ResourceNotFound``."""
    if service_id not in specs:
        raise ResourceNotFound(service_id)
    return LocalService(specs[service_id])


class LocalJob:
    """A finished one-shot job. Implements the parts of ``Job`` callers use."""

    def __init__(self, job_id: str, status: JobStatus, result: Any):
        self.id = job_id
        self._status = status
        self._result = result

    @property
    def finished(self) -> bool:
        return True

    @property
    def succeeded(self) -> bool:
        return self._status == JobStatus.SUCCEEDED

    @property
    def result(self) -> Any:
        return self._result

    def status(self, refresh: bool = True) -> JobStatus:
        return self._status

    def refresh(self) -> LocalJob:
        return self

    def __repr__(self) -> str:
        return f"<LocalJob id={self.id}, status={self._status.value}>"


class LocalService:
    """Stand-in for :class:`~ivcap_client.service.Service` that runs a container."""

    def __init__(self, spec: LocalServiceSpec):
        self.id = spec.service_id
        self._spec = spec

    def _docker_args(self, job_file: Path) -> list[str]:
        spec = self._spec
        args = ["docker", "run", "--rm"]
        if spec.platform:
            args += ["--platform", spec.platform]
        for m in spec.mounts:
            host = Path(m["host"]).expanduser().resolve()
            mode = ":ro" if m.get("readonly") else ""
            args += ["-v", f"{host}:{m['container']}{mode}"]
        for k, v in spec.env.items():
            args += ["-e", f"{k}={v}"]
        args += ["-v", f"{job_file}:/tmp/job.json:ro"]
        args += [spec.image, "--test-file", "/tmp/job.json", "--test-without-sidecar"]
        return args

    def request_job(self, data: Any, timeout: int | None = 0, **_: Any) -> LocalJob:
        """Run the job to completion in a container and return it."""
        job_id = f"urn:ivcap:job:{uuid.uuid4()}"
        envelope = {
            "id": job_id,
            "in-content-type": "application/json",
            "in-content": _request_body(data),
        }
        with tempfile.TemporaryDirectory(prefix="ivcap-local-job-") as tmp:
            job_file = Path(tmp) / "job.json"
            job_file.write_text(json.dumps(envelope))
            proc = subprocess.run(
                self._docker_args(job_file), capture_output=True, text=True
            )
        if proc.returncode != 0:
            raise RuntimeError(
                f"container for {self.id} exited with {proc.returncode}: "
                f"{proc.stderr.strip()[-2000:]}"
            )
        try:
            result = json.loads(proc.stdout)
        except ValueError as e:
            raise RuntimeError(f"container for {self.id} did not print JSON") from e
        failed = (
            isinstance(result, dict) and "traceback" in result and "error" in result
        )
        status = JobStatus.FAILED if failed else JobStatus.SUCCEEDED
        return LocalJob(job_id, status, result)


def _request_body(data: Any) -> Any:
    """Turn the same inputs ``Service.request_job`` accepts into a JSON value."""
    if isinstance(data, io.IOBase) and callable(getattr(data, "read", None)):
        return json.load(data)
    if hasattr(data, "model_dump"):
        return data.model_dump(mode="json", by_alias=True)
    if is_dataclass(data):
        return asdict(data)
    raise TypeError(
        "Input data must be a dataclass object, Pydantic instance, "
        "or a readable file object containing JSON."
    )

    return LocalService(specs[service_id])
