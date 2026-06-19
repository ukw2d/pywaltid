# pywaltid

Async Python SDK for the Walt.id Community Stack APIs.

The package is distributed as `pywaltid` and imported as `waltid`:

```python
from waltid import CredentialIssuer, IssuerAPI, WalletAPI
```

## Install

```bash
uv add pywaltid
```

## Local Development

```bash
uv sync
uv run python -m build
uv run twine check dist/*
```

## Configuration

Settings are read from environment variables with the `WALTID_` prefix.

| Variable | Default |
| --- | --- |
| `WALTID_WALLET_URL` | `http://localhost:7001` |
| `WALTID_ISSUER_URL` | `http://localhost:7002` |
| `WALTID_VERIFIER_URL` | `http://localhost:7003` |
| `WALTID_MOCK` | `false` |

Set `WALTID_MOCK=true` to exercise the high-level SDK flow without making HTTP calls.
