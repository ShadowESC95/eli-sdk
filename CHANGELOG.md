# Changelog

## 1.2.1 — 2026-11-26

- The local trial's record is kept in the key store's own folders (`eli-keys`, `ELI Keys`) on
  every system, never a generic `eli` folder another ELI product uses (ELI v2 keeps its data in
  `~/.local/share/eli`). The fallback machine id is `~/.eli-keys-machine-id`.

## 1.2.0 — 2026-11-26

- Issuing: `eli_sdk.issuing` makes keys (`issue`, `licence_body`, `sign_key`), issuer
  certificates (`certify_issuer`) and revocation lists (`sign_revocations`). Every key is read
  back before it is returned.
- Issuers: a key signed by an issuer key that ELI's offline key certified is an ELI key, inside
  the certificate's period and products. Earlier SDKs refuse these keys.
- Revocation: signed lists of withdrawn licences and issuers, shipped in the SDK and saved in the
  key folder; `entitlement` and `KeyStore` honour them.
- Machine binding: a key may name one machine (`eli_sdk.machine.fingerprint`, the formula ELI v3
  binds activations with). A trial key never replaces a paid key that still works, and a paid key
  is preferred to a trial.
- Trials: `LocalTrial`, a seven-day trial from first use that deleting its record, changing
  environment variables, editing it or setting the clock back does not restart.
- Store: `eli_sdk.store` builds Buy links that carry a claim, collects the key bought under it,
  asks for machine-bound trial keys and fetches revocation lists, over HTTPS only.
- Integrity: signed release manifests of a product's Python files (`eli-sdk manifest`,
  `eli-sdk check-tree`, `eli_sdk.integrity`), checked against ELI's release key, which now ships
  in the SDK.
- `eli-sdk machine` prints this machine's fingerprint.

## 1.1.0 — 2026-10-15

- `KeyStore.shared()`: one folder every ELI product reads and writes, so a key activated in one
  is seen by the others. `ELI_KEYS_DIR` overrides it.

## 1.0.0 — 2026-10-15

First release.

- Licence keys: verify a key offline against ELI's public key, which ships here, read what it
  grants (formats 1 and 2, bundles included in an ELI key, version lines, expiry), and keep keys
  per product with `KeyStore`.
- Bundle contract 2: the ELI cores a bundle runs on, the capabilities it uses, its data folder
  and its data upgrades. Contract 1 descriptions still load.
- Package manifests: checks matching ELI's marketplace, purchase and entitlement fields, the ELI
  versions a package supports, and the release statement with Ed25519 signing.
- `eli-sdk` command line, JSON schemas for bundles and packages, and conformance vectors produced
  by ELI itself.
