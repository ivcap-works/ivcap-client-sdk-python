# Environment Variables Reference

Complete reference of all environment variables used by the IVCAP Client SDK.

## Connection Configuration

### IVCAP_URL
- **Type**: String
- **Required**: Yes (external use)
- **Description**: Base URL for the IVCAP platform API
- **Example**: `https://api.your-ivcap-deployment.net`

### IVCAP_TOKEN
- **Type**: String
- **Required**: For external access unless `IVCAP_JWT` or an explicit `token` is provided
- **Description**: Preferred environment variable for a JWT access token when connecting to a live deployment from a local machine or other external client.
- **How to get**: `ivcap context get access-token`
- **Note**: Tokens expire — refresh as needed

### IVCAP_JWT
- **Type**: String
- **Required**: For external access unless `IVCAP_TOKEN` or an explicit `token` is provided
- **Description**: Also accepted by the SDK; used internally by the platform. Token precedence in the current SDK is explicit `IVCAP(token=...)`, then `IVCAP_JWT`, then `IVCAP_TOKEN`. If you intend to use `IVCAP_TOKEN`, ensure `IVCAP_JWT` is unset.

### IVCAP_BASE_URL
- **Type**: String
- **Required**: Only inside platform containers
- **Description**: Injected automatically by the IVCAP platform when running inside a service container. Used when `IVCAP_URL` is unset; no token is needed in that case.
- **Example**: `http://ivcap.local`

### IVCAP_ACCOUNT_ID
- **Type**: String (URN)
- **Required**: No
- **Description**: Your account URN. Some operations (e.g., listing secrets) require this.
- **Example**: `urn:ivcap:account:a1b2c3d4-e5f6-...`

### IVCAP_PROJECT_ID
- **Type**: String (URN)
- **Required**: No
- **Description**: Default project URN for `IVCAP(project_id=...)`. When set, the SDK sends the URN as a plain string in the `Ivcap-Project` header on platform requests. An explicit `project_id` takes precedence.
- **Example**: `urn:ivcap:project:27cd35e9-aa57-4e53-a48a-247165d28885`

## Local Mode Configuration

### IVCAP_LOCAL_DIR
- **Type**: String (filesystem path)
- **Required**: No
- **Default**: `ivcap_local`
- **Description**: Root directory for local artifact and aspect storage when running in **local mode**
  (i.e. when `IVCAP_URL` / `IVCAP_BASE_URL` are not set and `IVCAP.local()` /
  `LocalIVCAP` is used). Artifacts and aspects are stored under its `artifacts/`
  and `aspects/` subdirectories, created on first write.
- **Example**: `./output/artifacts`

This variable is read by `IVCAP.local()` when no explicit `base_dir` argument is passed:

```python
# With IVCAP_LOCAL_DIR=./output/artifacts set:
ivcap = IVCAP.local()          # base_dir → ./output/artifacts
ivcap = IVCAP.local("./other") # base_dir → ./other  (explicit arg wins)
```

See the [Local Mode guide](../guides/local-mode.md) for full usage details.

## Dataset Helpers

These settings apply to the [dataset helpers](../guides/datasets.md), not to
all SDK operations. Explicit arguments take precedence over environment values.

### CACHE_DIR
- **Type**: String (filesystem path)
- **Required**: No
- **Description**: Directory for `DefaultDatasetEntryDownloader`'s downloaded
  source files and processed-entry manifests. An explicit `cache_dir` on the
  downloader wins. Without either, downloads use a temporary workspace and
  are not retained by this cache.

### DATASET_DIR
- **Type**: String (filesystem path)
- **Required**: No
- **Description**: Existing mounted dataset directory. When a `DatasetEntry`
  has a `dataset_path`, `DatasetCollection.materialize()` tries the file under
  this directory before retrieving its artifact. Paths outside the mount are
  ignored. If the directory is missing, the mount is not used.

### SCRATCH_DIR
- **Type**: String (filesystem path)
- **Required**: No
- **Description**: Root for `DatasetCollection`'s `ScratchCache` when no
  `scratch_dir` is supplied. If unset and `/scratch` exists, `/scratch` is used;
  otherwise the collection has no scratch cache. This is separate from
  `CACHE_DIR` and is needed to extract tar members unless the artifact is a
  local directory.

## Usage

### In a `.env` / `.dbg-env` file (recommended for development)

```
IVCAP_URL=https://api.your-ivcap-deployment.net
IVCAP_TOKEN=eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9...
IVCAP_ACCOUNT_ID=urn:ivcap:account:<uuid>
```

Load with `python-dotenv`:

```python
from dotenv import load_dotenv
from ivcap_client.ivcap import IVCAP

load_dotenv('.dbg-env')
ivcap = IVCAP()
```

### As shell environment variables

```bash
export IVCAP_URL=https://api.your-ivcap-deployment.net
export IVCAP_TOKEN=$(ivcap context get access-token)
export IVCAP_ACCOUNT_ID=urn:ivcap:account:<uuid>

python my_script.py
```

### In CI/CD (GitHub Actions)

```yaml
env:
  IVCAP_URL: ${{ secrets.IVCAP_URL }}
  IVCAP_TOKEN: ${{ secrets.IVCAP_TOKEN }}
```

## Variable Priority

When constructing `IVCAP()` without an explicit URL, the SDK checks `IVCAP_URL`
before `IVCAP_BASE_URL`. With `IVCAP_BASE_URL` alone (inside a platform container),
the SDK uses the sidecar and does not require a token. For external access, set
`IVCAP_URL` and preferably `IVCAP_TOKEN`. An explicit `token` argument takes priority
over the environment; otherwise `IVCAP_JWT` takes priority over `IVCAP_TOKEN` when
both are set. Without a platform URL, `IVCAP()` uses filesystem-only local mode
and requires no token.

## Security

- Never commit `.env` or `.dbg-env` files to version control
- Add them to `.gitignore`:
  ```
  .env
  .dbg-env
  *.env
  ```
- JWT tokens expire — use `ivcap context get access-token` to refresh
- In production, use a secrets manager (AWS Secrets Manager, HashiCorp Vault, etc.)

## See Also

- [Authentication Guide](../getting-started/authentication.md) — Detailed setup instructions
- [ivcap-cli](https://github.com/reinventingscience/ivcap-cli) — Tool for obtaining JWT tokens
