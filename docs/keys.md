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
| `version` | Key format: `1` for a key to ELI itself, `2` for a key to a bundle, `3` for a key to be activated (any product, below) |
| `license_id` | The licence this key belongs to |
| `tier` | `trial`, `personal`, `pro` or `enterprise` |
| `seats` | Machines or seats the licence is for (at least 1) |
| `issued_at` | ISO 8601 time of issue |
| `expires_at` | ISO 8601 time it ends, or `null`. Paid keys don't expire |
| `customer_ref` | The order it came from, or `null` |
| `product` | `eli`, or an official bundle: `legal`, `vr`, `healthcare`, `finance` |
| `major_version` | The version line the key covers |
| `includes` | ELI keys only: bundles the licence includes, with the line each covers |
| `machine` | Optional: the one machine the key works on (`eli-sdk machine` prints it). Trial keys from the store carry it |
| `activation` | Optional: the store's id for one computer's activation of the licence (keys the store made for that computer) |
| `issuer` | Optional: the certificate of the issuer key that signed it (below) |

Keys issued before `product` existed have no `product`, `major_version` or `includes`. They are
ELI v3 keys: `product` is `eli` and `major_version` is `3`.

## Rules

A key is refused when:

- the signature doesn't verify against the public key;
- `version` isn't 1, 2 or 3, or (1 and 2) doesn't match the product (1 for `eli`, 2 for a bundle);
- a format 3 key names a `machine` or an `activation`, or a key names an `activation` and no `machine`;
- `tier` isn't one of the four;
- `product` isn't a product this SDK knows (a newer SDK may);
- a bundle's key has `includes`, or `includes` names something that isn't a valid bundle id.

A bundle an ELI v3 key includes that this SDK does not know yet (released later) is allowed: it
grants nothing here and the key still opens everything else. A new bundle is made known with
`eli_sdk.products.register_product(id, label)`: the licence tool does it from its catalogue, a
new bundle's own program for its own id.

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

A key bound to a machine (`machine`) covers nothing on any other. A key to be activated (format 3)
covers nothing at all until it is activated.

## Activation

**ELI's products never go online.** A licence for computers to be added (format 3) is the
seller's record of what was bought; each computer gets its own key, made by the seller from that
computer's activation code (`eli_sdk.activation.activation_code()`, which every product's licence
screen shows) with `issuing.activated_body` and `sign_key`, and kept with `KeyStore.add`. A product
given the format 3 key itself (`NeedsActivation`) tells the person to send the seller that code.
The online path below (a licence store that counts computers itself) exists for a seller who runs
one; no ELI product uses it.

A key that was bought is a key to be activated (format 3): the licence (product, tier, seats,
version line, add-ons, end date, customer) for no computer yet. On its own it opens nothing, and
SDKs and products from before 1.3 refuse it outright ("unsupported key format 3"), so it cannot be
passed round to copies that would not count.

`eli_sdk.activation.activate(key)` sends it to the store once, with this computer's fingerprint
(`POST /v1/activate`). The store counts the computers the licence is on against its `seats`. With a
seat free, or for a computer already counted, it returns that computer's own key: the same licence
in format 1 or 2, with `machine` set to the computer and `activation` naming this activation,
signed by the store's issuer key. That key is what the product keeps (`KeyStore.add` refuses the
format 3 key itself, with `NeedsActivation`), and it works offline from then on. With every seat
taken the store refuses with `code` `seats_full`, and the buyer is told how to free one.

A seat is given back by `eli_sdk.activation.deactivate(product)` (`POST /v1/deactivate`, sending
that computer's own key, which only it holds), or on the store's activations page
(`/activations`), or by support. A computer released without being deactivated (lost, broken) has
its `activation` added to the store's revocation list, which withdraws that computer's key and
nothing else.

A computer that cannot go online is activated on the store's page (`/activate`) from any other
device, with the computer's activation code (`eli_sdk.activation.activation_code()`: its
fingerprint in groups of eight).

What is sent: the key and the computer's fingerprint, a one-way hash of the operating system's
install id (not its name, address or anything about the person).

## Issuers

ELI's own signing key stays offline. An online shop signs with an *issuer* key instead, and
ELI's key certifies it (`eli_sdk.issuing.certify_issuer`):

```
ELICERT-<body>.<signature by ELI's key>
```

The body names the issuer (`issuer_id`), its Ed25519 public key, the period it may sign in
(`not_before`, `not_after`), the products it may sign for (`["*"]` for all) and whether it may
withdraw licences it issued (`may_revoke`). A key the issuer signs carries the certificate in its
`issuer` field. It is accepted when the certificate verifies against ELI's key, the key's
signature verifies against the issuer key, the key was issued inside the certificate's period,
and its product is covered. ELI builds before SDK 1.2 refuse such keys.

## Revocation

```
ELIREV-<body>.<signature>
```

A signed, numbered, complete list of withdrawn `licences`, single computers' `activations`
released from a licence, and (from ELI's key only) withdrawn `issuers`. A later list from the same signer replaces the earlier one. An issuer's list withdraws
only keys that issuer made. Products read the lists shipped in the SDK (`eli_sdk/revoked.list`)
and those saved in the key folder (`revocations.list`, written by `KeyStore.add_revocations`).

## Trials

Every product may run for seven days before a key is entered (`TRIAL_DAYS`), and a key can be
entered at any time. `LocalTrial` keeps the trial so the simple ways round it fail: its record is
mirrored to several places in the account (and the Windows registry), found from the account
itself rather than environment variables, sealed with a code tied to the machine, protected
against the clock being set back, and not restarted where the product has been used before. A
trial key from the store (`eli_sdk.store.request_trial_key`) is a signed `trial` key bound to the
machine, given once per machine and product. `eli_sdk.activation.anchor_trial` asks for it once
the trial has started, when the store can be reached, and brings the trial's end forward to the
store's (`LocalTrial.no_later_than`): a trial whose records were deleted ends when the computer's
first one did.

A key store never lets a trial key replace a paid key that still works, and `entitlement`
prefers a paid key to a trial.

## Release manifests

Products shipped as Python source carry `RELEASE.manifest`, a signed list of every Python
file's SHA-256 (`eli-sdk manifest`, signed with ELI's *release* key, `eli_sdk/release.pub`).
`eli_sdk.integrity.check_tree` says what changed, was removed or was added; the product refuses
to start until it is reinstalled.
