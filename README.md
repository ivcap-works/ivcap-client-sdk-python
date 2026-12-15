# ivcap-client — Python SDK for IVCAP

> **Using an AI coding assistant?** Start with [AGENTS.md](./AGENTS.md), the
> agent-facing guide to this SDK. The same guide is available on the
> [documentation site](https://ivcap-works.github.io/ivcap-client-sdk-python/agent/).
> For task-oriented help, see the [user guides](./docs/docs/guides/overview.md).

`ivcap-client` is a Python library for **interacting with an
[IVCAP](https://github.com/reinventingscience/ivcap-core/) (Intelligent Visual
Computing and Analytics Platform) deployment from the outside** — from your laptop,
a notebook, a data pipeline, or an AI agent.

Use it to:

- **Discover and invoke services** — find registered analytic capabilities by name or
  URN and submit jobs to them
- **Monitor jobs** — poll status and retrieve results as jobs move through the platform
- **Manage artifacts** — upload data files and download results (images, CSV, NetCDF, …)
- **Work with the Datafabric** — read and write typed metadata (Aspects) attached to any
  platform entity; query provenance across the emergent knowledge graph
- **Orchestrate workflows** — chain service calls, fan out parallel jobs, and integrate
  IVCAP into broader data pipelines or agentic systems
- **Work with datasets and collections** — load validated dataset aspects, resolve
  source-only drafts, and manage groups of entity URNs

> **Want to build and deploy your own analytic service on IVCAP?**
> Use the [**ivcap-service-sdk**](https://pypi.org/project/ivcap_service/) instead.
> Packaging your code as an IVCAP service lets it take full advantage of the platform's
> managed compute and storage, and makes it a reusable, discoverable building block
> that other users and agents can invoke through the same API described here.

---

## Contents

- [Installation](#installation)
- [Quick Start](#quick-start)
- [Core Concepts](#core-concepts)
- [Common Patterns](#common-patterns)
- [Datasets and Collections](#datasets-and-collections)
- [Local Mode — Testing Services Without a Platform](#local-mode--testing-services-without-a-platform)
- [Examples](#examples)
- [Going Deeper](#going-deeper)
- [Related Projects](#related-projects)

---

## Installation

```bash
pip install ivcap-client
```

---

## Quick Start

```python
from ivcap_client.ivcap import IVCAP

# Reads IVCAP_URL and IVCAP_TOKEN from environment variables
ivcap = IVCAP()

# List available services
for service in ivcap.list_services(limit=10):
    print(service)

# Find a service by name and run a job
# request_job accepts a Pydantic BaseModel, dataclass, or IO[str] (JSON)
import io, json
service = ivcap.get_service_by_name("hello-world-python")
job = service.request_job(io.StringIO(json.dumps({"msg": "Hello, IVCAP!"})))

# Wait for the result
while not job.finished:
    import time; time.sleep(5)

if job.succeeded:
    print(job.result)
```

### Credentials

You need an IVCAP deployment URL and a JWT access token. The easiest way to get a
token is via the [ivcap-cli](https://github.com/reinventingscience/ivcap-cli):

```bash
ivcap context get access-token
```

Set your credentials as environment variables or in a `.env` file:

```
IVCAP_URL=https://api.your-ivcap-deployment.net
IVCAP_TOKEN=<your-jwt-token>
IVCAP_ACCOUNT_ID=urn:ivcap:account:<uuid>   # optional
```

---

## Core Concepts

IVCAP is built around five first-class concepts:

| Concept | What it is |
|---|---|
| **Service** | A registered, executable analytic capability (Docker image + parameter schema) |
| **Job** | One invocation of a service — tracks lifecycle from `pending` → `executing` → `succeeded` |
| **Artifact** | A binary or structured data blob (image, CSV, model, …) stored in object storage |
| **Aspect** | A typed JSON assertion attached to any entity URN — forms the Datafabric knowledge graph |
| **URN** | The universal identifier for every platform entity (`urn:ivcap:service:<uuid>`, etc.) |

The platform supports multiple execution backends (Lambda, Batch, Nextflow, Argo) — you
don't need to know which one a service uses; the `request_job()` call is the same for all
of them.

---

## Common Patterns

### Upload data, run a service, download the result

```python
from ivcap_client.ivcap import IVCAP

ivcap = IVCAP()

# Upload an input artifact
artifact = ivcap.upload_artifact(name="input-image", file_path="/data/photo.jpg")

# Find the service and submit a job
import io, json
service = ivcap.get_service_by_name("my-image-processor")
job = service.request_job(io.StringIO(json.dumps({"image": artifact.id, "threshold": 0.8})))

# Poll until done
import time
while not job.finished:
    time.sleep(5)

# Download the output artifact after checking the job succeeded
from ivcap_client import JobStatus
if job.status() != JobStatus.SUCCEEDED:
    raise RuntimeError(f"Job ended with {job.status()}")
output = ivcap.get_artifact(job.result["output_artifact"])
with output.as_local_file() as path:
    print(f"Result saved at: {path}")
```

### Attach metadata to any entity

```python
ivcap.add_aspect(
    entity="urn:ivcap:artifact:<uuid>",
    aspect={
        "$schema": "urn:my-project:schema:image-annotation.1",
        "label": "coral reef",
        "confidence": 0.97,
    },
)
```

### Async usage

Async job submission and polling are available for use with `asyncio`.
`request_job_async` waits for completion before returning:

```python
import asyncio
from ivcap_client import JobStatus
from ivcap_client.ivcap import IVCAP

async def run():
    ivcap = IVCAP()
    svc = ivcap.get_service("urn:ivcap:service:<uuid>")
    Model = await svc.request_model_async()
    job = await svc.request_job_async(Model(param="value"))
    if await job.status_async(refresh=False) == JobStatus.SUCCEEDED:
        print(await job.result_async())

asyncio.run(run())
```

---

## Datasets and Collections

Load a published dataset by its **aspect URN**, not the entity URN:

```python
from ivcap_client import DatasetCollection

dataset = ivcap.get_dataset("urn:ivcap:aspect:<uuid>")
collection = DatasetCollection(dataset, ivcap)
print(collection.list_labels())
# Fetch a file only if needed: collection.materialize("entry-label")
```

`get_dataset` validates schema and content without downloading entries.
To turn a source-only draft into a dataset, use `resolve_dataset(draft, ivcap)`;
unlike `get_dataset`, this can download sources and upload artifacts. To publish
the result, explicitly call
`ivcap.add_aspect(entity=entity_urn, aspect=dataset.model_dump(by_alias=True))`.
See the [dataset guide](./docs/docs/guides/datasets.md) and
[local import example](./examples/README-dataset.md) (the sample source URL requires internet).

For a named group of entity URNs instead, use the distinct Datafabric
[Collection API](./docs/docs/guides/collections.md): `create_collection`,
`add_to_collection`, and `list_collections`.

---

## Local Mode — Testing Services Without a Platform

`ivcap-client` supports three operating modes, all selected automatically from
environment variables with the same `ivcap = IVCAP()` call:

| Mode | When to use | ENV vars |
|---|---|---|
| **Platform (external)** | Scripts, notebooks, and agents that access a live deployment | `IVCAP_URL` + `IVCAP_TOKEN` (preferred) |
| **Platform (in-container)** | Service code running inside an IVCAP job container | `IVCAP_BASE_URL` (injected by platform) |
| **Local** | Developing and testing a service before deployment — no platform needed | *(none)* |

When neither `IVCAP_URL` nor `IVCAP_BASE_URL` is set, `IVCAP()` automatically returns a
**`LocalIVCAP`** instance — a filesystem-backed subclass that stores artifacts and aspects
on disk. This is the recommended way to test a service locally before deploying it:

```python
from ivcap_client import IVCAP

ivcap = IVCAP()   # → LocalIVCAP when no IVCAP_URL is set

artifact = ivcap.upload_artifact(name="result.csv", file_path="/tmp/result.csv")
print(artifact.id)
# urn:file:///abs/path/to/ivcap_local/artifacts/result.csv

ivcap.add_aspect(
    entity=artifact.id,
    aspect={"$schema": "urn:my:schema:result.1", "rows": 42},
)
```

Artifacts land in `ivcap_local/artifacts/` and aspects in `ivcap_local/aspects/`
(configurable via `IVCAP_LOCAL_DIR` or the `base_dir` argument to `IVCAP.local()`).

For the full picture — mode detection logic, unit-test patterns, and the
`LocalIVCAP` capability table — see the
[Local Mode guide](https://ivcap-works.github.io/ivcap-client-sdk-python/guides/local-mode/).

---

## Schema-tagged Pydantic models

The client SDK can tag Pydantic models with an IVCAP schema URN without
installing `ivcap-service`:

```python
from pydantic import BaseModel
from ivcap_client import with_schema

@with_schema("urn:example:schema:request.1")
class Request(BaseModel):
    value: int

request = Request(value=3)
assert request.model_dump()["$schema"] == "urn:example:schema:request.1"
```

`with_schema` also supports aspect references by default when a resolver is
provided in Pydantic's validation context. Use
`make_aspect_resolver(ivcap)` and validate with
`context={"resolve_aspect": make_aspect_resolver(ivcap)}`; set
`aspect_refs=False` on the decorator to disable resolution. Without a resolver,
validation makes no network requests and leaves references untouched.

For detailed examples of dataset imports, loader plugins, scratch caching and
schema-tagged models, see the [Dataset guide](./docs/docs/guides/datasets.md)
and [Schema models guide](./docs/docs/guides/schema-models.md).

## Examples

The [`examples/`](./examples/) directory contains ready-to-run scripts covering the most
common use cases:

| Script | What it demonstrates |
|---|---|
| [`list_services.py`](./examples/list_services.py) | Compare service IDs with service-aspect IDs across all pages |
| [`find_service_by_name.py`](./examples/find_service_by_name.py) | Look up a service by name |
| [`run_async_job.py`](./examples/run_async_job.py) | Async job submission and monitoring |
| [`upload_artifact.py`](./examples/upload_artifact.py) | Upload a local file as an artifact |
| [`download_artifact.py`](./examples/download_artifact.py) | Download artifact content |
| [`list_artifacts.py`](./examples/list_artifacts.py) | Browse artifacts in the platform |
| [`search_aspect.py`](./examples/search_aspect.py) | Query the Datafabric for aspects |
| [`run_crewai_agent.py`](./examples/run_crewai_agent.py) | Run a CrewAI agent via IVCAP |
| [`batch_stress_test.py`](./examples/batch_stress_test.py) | Submit and monitor many parallel jobs |
| [`lambda_stress_test.py`](./examples/lambda_stress_test.py) | Stress-test a Lambda-mode service |
| [`import_dataset.py`](./examples/import_dataset.py) | Resolve a local dataset draft with a source-only image entry ([instructions](./examples/README-dataset.md)) |

Deployment-backed examples read credentials from `.dbg-env` in the current
working directory (or environment variables); see
[`examples/_common.py`](./examples/_common.py). The dataset
import example uses `IVCAP.local()` instead and needs no credentials.

---

## Going Deeper

**[`AGENTS.md`](./AGENTS.md)** is the agent-facing usage reference, also useful
to developers. It covers:

- A detailed explanation of every platform concept (Services, Jobs, Artifacts, Aspects,
  URNs, the Datafabric)
- Dataset and collection workflows alongside core operations
- Async patterns and parallel job management
- Error handling and all exception types
- Environment variable reference

For public signatures see the [API reference](./docs/docs/api/overview.md).
Implementation notes live separately in [DESIGN.md](./DESIGN.md).

---

## Related Projects

| Project | Purpose |
|---|---|
| [ivcap-core](https://github.com/reinventingscience/ivcap-core/) | The IVCAP platform itself |
| [ivcap-service-sdk](https://pypi.org/project/ivcap_service/) | Build and deploy services *on* IVCAP |
| [ivcap-cli](https://github.com/reinventingscience/ivcap-cli) | Command-line tool (also the easiest way to get a JWT token) |

---

## License

See [LICENSE](./LICENSE).
