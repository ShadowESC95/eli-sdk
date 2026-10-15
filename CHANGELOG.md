# Changelog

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
