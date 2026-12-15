# Authentication

The IVCAP Client SDK connects to an IVCAP deployment over HTTPS using your JWT access token.

## Getting Credentials

You need two things:

1. **IVCAP deployment URL** — the API endpoint for your IVCAP cluster
2. **JWT access token** — obtained via the `ivcap-cli`

The easiest way to get a token is via the [ivcap-cli](https://github.com/reinventingscience/ivcap-cli):

```bash
ivcap context get access-token
```

## Setting Credentials

### Environment Variables (Recommended)

When connecting to a live deployment **from your laptop or other external client**,
set credentials as environment variables before running your script:

```bash
export IVCAP_URL=https://api.your-ivcap-deployment.net
export IVCAP_TOKEN=<your-jwt-token>
export IVCAP_ACCOUNT_ID=urn:ivcap:account:<uuid>   # optional
```

`IVCAP_TOKEN` is preferred for external/local-machine use; `IVCAP_JWT` remains
supported and is used internally by the platform. If both are set, the SDK
currently chooses `IVCAP_JWT`; an explicit `token` argument overrides both.
Unset `IVCAP_JWT` in your shell if you want `IVCAP_TOKEN` to be used.

### `.env` File

Create a `.env` file in your project directory (never commit this to version control):

```
IVCAP_URL=https://api.your-ivcap-deployment.net
IVCAP_TOKEN=<your-jwt-token>
IVCAP_ACCOUNT_ID=urn:ivcap:account:<uuid>
```

Then load it with `python-dotenv`:

```python
from dotenv import load_dotenv
from ivcap_client.ivcap import IVCAP

load_dotenv('.env')   # or load_dotenv('.dbg-env') as used in examples
ivcap = IVCAP()
```

### Explicit Credentials in Code

For programmatic configuration (e.g., in CI/CD pipelines):

```python
from ivcap_client.ivcap import IVCAP

ivcap = IVCAP(
    url="https://api.your-ivcap-deployment.net",
    token="<jwt-token>",
    account_id="urn:ivcap:account:<uuid>",  # optional
)
```

## Inside the IVCAP Platform

When code runs *inside* an IVCAP service container (as a deployed job), the platform
automatically injects `IVCAP_BASE_URL`. The sidecar handles authentication, so you
do not need to set a token for the SDK in this mode:

```python
# IVCAP_BASE_URL is set by the platform sidecar; no token required
ivcap = IVCAP()
```

Filesystem-only local mode (`IVCAP()` with no platform URL) also requires no token.

## Environment Variable Reference

| Variable | Required | Description |
|---|---|---|
| `IVCAP_URL` | Yes | Base URL for the IVCAP platform |
| `IVCAP_TOKEN` | For external access, unless `IVCAP_JWT` or explicit `token` is set | Preferred token variable for local-machine access |
| `IVCAP_JWT` | For external access, unless `IVCAP_TOKEN` or explicit `token` is set | Also supported; takes precedence over `IVCAP_TOKEN` |
| `IVCAP_BASE_URL` | No | Used inside platform containers when `IVCAP_URL` is unset |
| `IVCAP_ACCOUNT_ID` | No | Your account URN (some operations require this) |
| `IVCAP_PROJECT_ID` | No | Project URN sent as a plain `Ivcap-Project` header |

See the [full environment variable reference](../reference/environment-variables.md) for all options.

## Security Best Practices

- **Never commit** JWT tokens or `.env` files to version control
- Add `.env` and `.dbg-env` to your `.gitignore`
- JWT tokens expire — use `ivcap context get access-token` to refresh
- Use environment variables or secrets management in production pipelines

## Next Steps

- Follow the [Quick Start](quick-start.md) guide
- Learn about [Discovering Services](../guides/services.md)
