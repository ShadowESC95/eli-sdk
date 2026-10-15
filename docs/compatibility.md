# Compatibility

## Formats

| Format | Versions | Since |
|---|---|---|
| Licence key | 1 (ELI), 2 (a bundle) | ELI 3.0.137 |
| Bundle contract | 1, 2 | Contract 2 is new in SDK 1.0 |
| Package manifest | 1 | ELI 3.0 |
| Release statement | 1 | ELI 3.0.137 |

## SDK and ELI

| SDK | ELI |
|---|---|
| 1.x | 3.x |

## The promises

- **A format version never changes meaning.** Something new gets a new version.
- **Within an ELI major version, the bundle contract and the package manifest stay compatible.**
  A bundle or package that works on 3.0 works on every later 3.x.
- **An old version keeps working for a while.** It stays supported for at least one ELI major
  version after the version replacing it ships, and the SDK warns about it in the meantime.
  Contract 1 is in that window now.
- **The SDK follows semantic versioning.** Breaking changes to the Python API only come in a new
  major version of the SDK. A new product, capability or permission is a minor release.
- **Unknown capabilities and permissions get warnings, not refusals.** That's what lets a bundle
  or package written for a newer ELI load on an older one.
