# ELI SDK

What you need to build on [ELI](https://geteli.tech): licence keys, the bundle contract and
marketplace packages, as one small Python package and a command-line tool.

- **Licence keys.** Verify an ELI licence key offline and work out what it grants: ELI itself, an
  official bundle bought on its own, or a bundle an ELI key includes.
- **Bundles.** Describe an application that runs on ELI's core, and check that description
  against the contract: which ELI cores it runs on, what it uses from ELI, where its data lives
  and how it upgrades its own data.
- **Packages.** Check a marketplace manifest (plugin, MCP server, bundle or integration), say how
  it's sold, and sign the release the marketplace reviews.

The SDK is Apache-2.0, so you can build and sell proprietary bundles and plugins on it. It
contains none of ELI, which is licensed separately.

## Install

```bash
pip install "eli-sdk @ git+https://github.com/ShadowESC95/eli-sdk"
```

Python 3.10 or later. The only dependency is `cryptography`.

## Licence keys

```python
from eli_sdk import KeyStore

store = KeyStore("~/.local/share/acme/keys")
store.add(key_from_customer)        # verified against ELI's key, then kept

got = store.entitlement("legal", version="1.4.0")
if not got.granted:
    raise SystemExit(got.reason)    # "your ELI Legal licence covers ELI Legal 1.x; 2.0.0 needs an upgrade"
```

Keys are checked against ELI's public key, which ships with the SDK, and never leave the
machine. See [docs/keys.md](docs/keys.md) for the format.

## Bundles

```python
from eli_sdk import check_bundle

report = check_bundle(description, core_version="3.0.137")
for problem in report.problems:
    print("problem:", problem)
```

```json
{
  "contract": 2,
  "id": "acme-studio",
  "title": "Acme Studio",
  "version": "2.1.0",
  "command": ["/opt/acme-studio/acme-studio", "--from-eli"],
  "needs": ["server"],
  "core": { "min": "3.0", "below": "4" },
  "capabilities": ["server.chat"],
  "data": { "folder": "acme-studio" },
  "upgrade": { "data_version": 3, "migrates_from": 2 }
}
```

The contract is in [docs/bundles.md](docs/bundles.md).

## Packages

```bash
eli-sdk package eli_plugin.json --eli 3.0.137
eli-sdk new-key ~/.acme-signing.key
eli-sdk release eli_plugin.json --artifact plugin.py --sign ~/.acme-signing.key
```

`release` prints the file's `sha256`, the release digest and your `release_signature` for the
listing. Publish your public key so users can trust it. The manifest format and what a signature
covers are in [docs/packages.md](docs/packages.md).

## Command line

| Command | Does |
|---|---|
| `eli-sdk key KEY [--product P --version V]` | Verify a key, show what it grants |
| `eli-sdk bundle FILE [--core VERSION]` | Check a bundle description |
| `eli-sdk package FILE [--eli VERSION]` | Check a package manifest |
| `eli-sdk release FILE [--artifact F] [--sign KEY]` | Release statement, digest and signature |
| `eli-sdk new-key PATH` | Make a signing key for your releases |

Add `--json` before the command for machine-readable output.

## Versions

The SDK follows semantic versioning, and the formats it describes have versions of their own:
key formats 1 and 2, bundle contracts 1 and 2, package schema 1, release statement 1. What each SDK
release supports is in [docs/compatibility.md](docs/compatibility.md).

## Development

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
.venv/bin/ruff check .
```

`tests/vectors.json` holds keys and release statements produced by ELI itself. The SDK has to
read them exactly as ELI does.

## Licence

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

Jason Fitzgibbon Bridgeman ([@ShadowESC95](https://github.com/ShadowESC95)) ·
jaybridgeman0095@gmail.com
