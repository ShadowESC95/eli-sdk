# Marketplace packages

A package is anything listed on ELI's marketplace: a plugin, an MCP server, a bundle or an
integration. The publisher keeps it and chooses its licence and its price.

## The manifest

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | 2-48 characters: lowercase letters, digits and `_`, starting with a letter |
| `name`, `description`, `author` | yes | Shown in ELI and on the store |
| `version` | yes | `1.2.0`, optionally with a `-` or `+` suffix |
| `license` | yes | The package's own licence: `MIT`, `Apache-2.0`, `Proprietary`… |
| `license_url` | | Where its terms are, for anything other than a standard licence |
| `kind` | | `plugin` (default), `mcp`, `bundle` or `integration` |
| `permissions` | | What it may do (below) |
| `pip` | | Python packages it installs |
| `sha256` | | The file's digest. Without one, ELI can't tell the download is the file described |
| `source` | | Where the file is downloaded from |
| `mcp` | for `mcp` | `{"transport": "stdio", "command": …, "args": […]}` or `{"transport": "http", "url": …}` |
| `eli_min_version`, `eli_max_version` | | The ELI versions it supports, both inclusive |
| `homepage`, `support_url`, `privacy_url`, `terms_url` | | Links |
| `purchase` | | How it's sold (below) |
| `entitlement` | | How a buyer's right is checked (below) |

### Permissions

| Permission | Risk |
|---|---|
| `audio_playback`, `notifications` | low |
| `model_access` | medium |
| `clipboard`, `filesystem_read`, `memory_read`, `memory_write`, `network`, `screen_capture` | high |
| `camera`, `filesystem_write`, `microphone`, `os_control`, `process_exec` | critical |

ELI asks the user before a package uses each one, and blocks code that reaches past what the
manifest declares. A package that uses the network should link a privacy notice.

### Selling

```json
"purchase": { "model": "perpetual", "price": 12, "currency": "EUR",
              "purchase_url": "https://acme.example/buy" },
"entitlement": { "method": "publisher_api" }
```

- **Models:** `free`, `perpetual`, `subscription`, `trial`, `external` (a free client for a paid
  service of your own).
- **Methods:**
  - `none`: installs without a key.
  - `local_key` and `publisher_api`: ELI asks the buyer for the key you issued and passes it to
    you.
  - `marketplace`: reserved for an integrated checkout that doesn't exist yet.

Older manifests give a flat `price`, `currency` and `purchase_url`. A paid one that doesn't say how
purchases are checked is treated as `publisher_api`.

Payment, refunds and tax are between you and the buyer.

## Releases

A release signature covers the **release statement**: what runs and what it may do, for one id and
version.

```json
{"id":"…","kind":"plugin","mcp":null,"official":false,"permissions":["network"],
 "pip":["pint>=0.23"],"sha256":"…","statement":1,"version":"1.2.0"}
```

The statement is JSON with sorted keys, no whitespace and UTF-8 text. `permissions` are de-duplicated and
sorted, `pip` is sorted, and `sha256` is lowercase or `null`. The signature is Ed25519 over those
bytes, in standard base64, and goes in the listing as `release_signature`, beside `publisher_id`.

Name, description, price and links are outside the statement, so they can change without a new
review. Anything inside it can't: **one id and version is one release.** ELI refuses a release that
changes under a version it has already seen, and the marketplace refuses one in its index. To
change a file, its permissions, its dependencies or an MCP server's command, publish a new version.

Only the marketplace's own key can set `official`, and ELI ignores the flag from any other key.

```bash
eli-sdk release eli_plugin.json --artifact plugin.py --sign ~/.acme-signing.key
```
