# Exceptions

All exceptions raised by the IVCAP Client SDK. Import them from
`ivcap_client.exception`.

## Quick Reference

```python
from ivcap_client.exception import (
    IvcapError,                       # base for API and artifact-size errors
    IvcapApiError,                    # HTTP errors (.status_code, .operation)
    NotAuthorizedException,           # 401/403
    ResourceNotFound,                 # missing resource in selected lookup methods
    AmbiguousRequest,                 # multiple matches for get_service_by_name
    MissingParameterValue,            # missing required parameter
    ArtifactTooLargeForDataUrlError,  # Artifact.as_data_url() exceeded max_length
)
```

## What to catch

| Exception | Typical case |
|---|---|
| `IvcapApiError` | Platform HTTP failure; inspect `status_code` |
| `NotAuthorizedException` | HTTP 401/403 |
| `ArtifactTooLargeForDataUrlError` | Artifact exceeds `as_data_url(max_length=...)` |
| `ResourceNotFound` | Missing service, collection or local aspect; `get_dataset` maps a 404 to this |
| `AmbiguousRequest` | Name lookup matched multiple services |
| `MissingParameterValue` | Required aspect argument omitted |
| `ValueError` / Pydantic `ValidationError` | Wrong dataset URN/schema or invalid dataset content |

!!! note
    `ResourceNotFound`, `AmbiguousRequest`, and `MissingParameterValue` inherit
    directly from the built-in `Exception`, **not** from `IvcapError`. Catch
    `IvcapError` to handle HTTP/API and artifact-size errors; use individual exception types
    (or the base `Exception`) when you also need to catch these.

## Exception Documentation

::: ivcap_client.exception
