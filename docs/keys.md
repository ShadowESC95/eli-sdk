# Licence keys

ELI issues a licence key when a purchase completes. It's signed with ELI's private key, so anyone
holding the public key can check it offline, and nobody without the private key can make one. The
public key ships with the SDK (`eli_sdk/eli.pub`), and keys are checked against it unless you pass
another.

## Format

```
ELIV3-<body>.<signature>
```

- `body` is a JSON object, base64url-encoded without padding.
- `signature` is the Ed25519 signature of the body's exact bytes, base64url-encoded without
  padding.

The prefix is case-insensitive, and surrounding whitespace is ignored.

## The body

| Field | Meaning |
|---|---|
| `version` | Key format: `1` for a key to ELI itself, `2` for a key to a bundle |
| `license_id` | The licence this key belongs to |
| `tier` | `trial`, `personal`, `pro` or `enterprise` |
| `seats` | Machines or seats the licence is for (at least 1) |
| `issued_at` | ISO 8601 time of issue |
| `expires_at` | ISO 8601 time it ends, or `null`. Paid keys don't expire |
| `customer_ref` | The order it came from, or `null` |
| `product` | `eli`, or an official bundle: `legal`, `vr`, `healthcare`, `finance` |
| `major_version` | The version line the key covers |
| `includes` | ELI keys only: bundles the licence includes, with the line each covers |

Keys issued before `product` existed have no `product`, `major_version` or `includes`. They are
ELI v3 keys: `product` is `eli` and `major_version` is `3`.

## Rules

A key is refused when:

- the signature doesn't verify against the public key;
- `version` isn't 1 or 2, or doesn't match the product (1 for `eli`, 2 for a bundle);
- `tier` isn't one of the four;
- `product` isn't a product this SDK knows (a newer SDK may);
- a bundle's key has `includes`, or `includes` names something that isn't an official bundle.

Format 2 exists so that an ELI build from before bundle keys refuses a bundle's key outright.
That build ignores `product`, so a format 1 bundle key would have opened ELI for someone who
bought only the bundle.

## Where keys live

`KeyStore.shared()` is the folder every ELI product reads and writes, so a key activated in ELI v3
is seen by ELI Legal and ELI VR, and the other way round. It holds one `<product>.key` file per
product, readable only by the user.

| System | Folder |
|---|---|
| Linux | `$XDG_CONFIG_HOME/eli-keys` (`~/.config/eli-keys`) |
| macOS | `~/Library/Application Support/ELI Keys` |
| Windows | `%APPDATA%\ELI Keys` |

`ELI_KEYS_DIR` overrides it. A key that no longer verifies is ignored, never trusted.

## What a key grants

A product is covered by a key of its own or, for a bundle, by an ELI key that includes it.
`entitlement()` checks both.

A key covers its version line and every earlier one: a 2.x key runs 1.x and 2.x, not 3.0.
Releases before 1.0 belong to the 1.x line. An expired key covers nothing.

Seats aren't enforced across machines; they are part of the licence terms. Machine binding, if an
application wants it, is the application's own business.
