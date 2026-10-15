"""Marketplace packages: the manifest, how it's sold, and the signed release.

A package is a plugin, an MCP server, a bundle or an integration. Its manifest says what it is,
what it may do and how it is sold. Its release statement is the part a signature covers: what
runs and what it may do, for one id and version. Display text is outside it, so a description
or a price can change without a new review; a version's code, permissions and dependencies can't.
"""
from __future__ import annotations

import base64
import hashlib
import re
from dataclasses import dataclass
from typing import Any

from ._encoding import canonical_json
from .versions import Version

SCHEMA = 1
RELEASE_STATEMENT = 1

KINDS = ("plugin", "mcp", "bundle", "integration")
PURCHASE_MODELS = ("free", "perpetual", "subscription", "trial", "external")
ENTITLEMENT_METHODS = ("none", "local_key", "publisher_api", "marketplace")
MCP_TRANSPORTS = ("stdio", "http")

# What a package can be allowed to do, and how much the user is trusting it with each.
PERMISSIONS: dict[str, str] = {
    "audio_playback": "low",
    "notifications": "low",
    "model_access": "medium",
    "clipboard": "high",
    "filesystem_read": "high",
    "memory_read": "high",
    "memory_write": "high",
    "network": "high",
    "screen_capture": "high",
    "camera": "critical",
    "filesystem_write": "critical",
    "microphone": "critical",
    "os_control": "critical",
    "process_exec": "critical",
}

REQUIRED = ("id", "name", "version", "description", "author", "license")
URL_FIELDS = ("source", "homepage", "publisher_url", "purchase_url", "support_url",
              "privacy_url", "terms_url", "license_url")

_ID = re.compile(r"^[a-z][a-z0-9_]{1,47}$")
_VERSION = re.compile(r"^\d+\.\d+(\.\d+)?([-+][0-9A-Za-z.-]+)?$")
_SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")

_RISK_ORDER = ("low", "medium", "high", "critical")


@dataclass
class PackageReport:
    ok: bool
    problems: list[str]
    warnings: list[str]


def kind_of(manifest: dict[str, Any]) -> str:
    return str(manifest.get("kind") or ("mcp" if manifest.get("mcp") else "plugin"))


def risk_of(permissions: list[str]) -> str:
    """The highest risk among the permissions; unknown ones count as critical."""
    levels = [PERMISSIONS.get(p, "critical") for p in permissions] or ["low"]
    return max(levels, key=_RISK_ORDER.index)


def check_package(manifest: Any) -> PackageReport:
    """Hold a manifest to the format ELI's marketplace accepts. Problems refuse it."""
    problems: list[str] = []
    warnings: list[str] = []
    if not isinstance(manifest, dict):
        return PackageReport(False, ["a manifest is a JSON object"], [])
    m = manifest

    for name in REQUIRED:
        if not str(m.get(name) or "").strip():
            problems.append(f"missing required field: {name}")
    if m.get("id") and not _ID.match(str(m["id"])):
        problems.append("id must be 2-48 characters: lowercase letters, digits, _, starting with a letter")
    if m.get("version") and not _VERSION.match(str(m["version"])):
        problems.append(f"version {m['version']!r} is not a version (e.g. 1.0.0)")

    kind = kind_of(m)
    if kind not in KINDS:
        problems.append(f"kind must be one of: {', '.join(KINDS)}")

    permissions = m.get("permissions", [])
    if not isinstance(permissions, list):
        problems.append("permissions must be a list")
        permissions = []
    unknown = sorted({str(p) for p in permissions} - set(PERMISSIONS))
    if unknown:
        warnings.append(f"permissions ELI does not know, which it treats as critical: {', '.join(unknown)}")
    if "network" in permissions and not m.get("privacy_url"):
        warnings.append("uses the network but links no privacy notice (privacy_url)")

    if not isinstance(m.get("pip", []), list):
        problems.append("pip must be a list of package specifiers")
    if m.get("sha256") and not _SHA256.match(str(m["sha256"])):
        problems.append("sha256 must be 64 hex characters")
    if kind == "plugin" and not m.get("sha256"):
        warnings.append("no sha256: ELI can't tell the download is the file described")

    if kind == "mcp":
        problems += _mcp_problems(m.get("mcp"))

    _price_problems(m.get("price"), "price", problems)
    purchase = m.get("purchase")
    if purchase is not None:
        if not isinstance(purchase, dict):
            problems.append("purchase must be an object")
        else:
            if purchase.get("model") is not None and purchase["model"] not in PURCHASE_MODELS:
                problems.append(f"purchase.model must be one of: {', '.join(PURCHASE_MODELS)}")
            _price_problems(purchase.get("price"), "purchase.price", problems)
            url = str(purchase.get("purchase_url") or "")
            if url and not url.startswith("https://"):
                problems.append("purchase.purchase_url must be an https URL")
    entitlement = m.get("entitlement")
    if entitlement is not None:
        if not isinstance(entitlement, dict):
            problems.append("entitlement must be an object")
        elif entitlement.get("method") is not None and entitlement["method"] not in ENTITLEMENT_METHODS:
            problems.append(f"entitlement.method must be one of: {', '.join(ENTITLEMENT_METHODS)}")
    if commerce(m)["entitlement"] == "marketplace":
        warnings.append("marketplace entitlements need an integrated checkout ELI does not offer yet")

    for name in ("eli_min_version", "eli_max_version"):
        if m.get(name) is not None and not _VERSION.match(str(m[name])):
            problems.append(f"{name} {m[name]!r} is not a version (e.g. 3.0.0)")
    low, high = Version.parse(m.get("eli_min_version")), Version.parse(m.get("eli_max_version"))
    if low is not None and high is not None and high < low:
        problems.append("eli_max_version is below eli_min_version")

    for name in URL_FIELDS:
        url = str(m.get(name) or "")
        if url and not url.startswith(("https://", "http://")):
            problems.append(f"{name} must be an http(s) URL")
        elif url.startswith("http://"):
            warnings.append(f"{name} is plain http, which can be altered in transit")

    return PackageReport(not problems, problems, warnings)


def _price_problems(value: Any, name: str, problems: list[str]) -> None:
    if value is None:
        return
    try:
        if float(value) < 0:
            problems.append(f"{name} cannot be negative")
    except (TypeError, ValueError):
        problems.append(f"{name} must be a number (0 for free)")


def _mcp_problems(spec: Any) -> list[str]:
    if not isinstance(spec, dict) or not spec:
        return ["an MCP package describes its server (mcp)"]
    transport = str(spec.get("transport") or "stdio").lower()
    if transport not in MCP_TRANSPORTS:
        return [f"mcp.transport must be one of: {', '.join(MCP_TRANSPORTS)}"]
    if transport == "stdio":
        problems = [] if str(spec.get("command") or "").strip() else ["a stdio server needs mcp.command"]
        if not isinstance(spec.get("args", []), list):
            problems.append("mcp.args must be a list")
        return problems
    url = str(spec.get("url") or "")
    return [] if url.startswith(("https://", "http://")) else ["an http server needs an http(s) mcp.url"]


def commerce(manifest: dict[str, Any]) -> dict[str, Any]:
    """How a package is sold and whether installing it needs a key from its publisher.

    Older manifests give a flat price, currency and purchase_url; a paid one that doesn't say how
    a purchase is checked is taken as checked by the publisher's server.
    """
    purchase = manifest.get("purchase") if isinstance(manifest.get("purchase"), dict) else {}
    terms = manifest.get("entitlement") if isinstance(manifest.get("entitlement"), dict) else {}
    try:
        price = float(purchase.get("price", manifest.get("price")) or 0)
    except (TypeError, ValueError):
        price = 0.0
    currency = str(purchase.get("currency") or manifest.get("currency") or "EUR")
    method = str(terms.get("method") or ("publisher_api" if price > 0 else "none"))
    return {
        "model": str(purchase.get("model") or ("free" if price <= 0 else "paid")),
        "price": price,
        "currency": currency,
        "price_display": str(purchase.get("price_display")
                             or ("Free" if price <= 0 else f"{price:g} {currency}")),
        "purchase_url": str(purchase.get("purchase_url") or manifest.get("purchase_url")
                            or manifest.get("homepage") or ""),
        "entitlement": method,
        "needs_key": method in ("local_key", "publisher_api"),
    }


def compatible(manifest: dict[str, Any], eli_version: str | Version) -> tuple[bool, str]:
    """Whether the package declares support for this ELI (both bounds inclusive)."""
    current = eli_version if isinstance(eli_version, Version) else Version.parse(eli_version)
    if current is None:
        return True, ""
    low, high = Version.parse(manifest.get("eli_min_version")), Version.parse(manifest.get("eli_max_version"))
    if low is not None and current < low:
        return False, f"needs ELI {low} or later; this is {current}"
    if high is not None and current > high:
        return False, f"supports ELI up to {high}; this is {current}"
    return True, ""


def release_statement(listing: dict[str, Any]) -> bytes:
    """The bytes a release signature covers."""
    mcp = listing.get("mcp")
    return canonical_json({
        "statement": RELEASE_STATEMENT,
        "id": str(listing.get("id") or ""),
        "version": str(listing.get("version") or ""),
        "kind": kind_of(listing),
        "sha256": str(listing.get("sha256") or "").lower() or None,
        "permissions": sorted({str(p) for p in (listing.get("permissions") or [])}),
        "pip": sorted(str(p) for p in (listing.get("pip") or [])),
        "mcp": mcp if isinstance(mcp, dict) and mcp else None,
        "official": bool(listing.get("official")),
    })


def release_digest(listing: dict[str, Any]) -> str:
    """One id and version is one release: a different digest under the same version is refused."""
    return hashlib.sha256(release_statement(listing)).hexdigest()


def file_digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sign_release(listing: dict[str, Any], private_key: Any) -> str:
    """Sign a listing's release statement with an Ed25519 key (raw 32 bytes or a key object)."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    key = private_key if isinstance(private_key, Ed25519PrivateKey) \
        else Ed25519PrivateKey.from_private_bytes(bytes(private_key))
    return base64.b64encode(key.sign(release_statement(listing))).decode("ascii")


def verify_release(listing: dict[str, Any], signature: str, public_key: str | bytes) -> bool:
    """Whether `signature` is the publisher's over this listing's release statement. The key is
    the raw 32-byte Ed25519 public key, as published, in base64."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        raw = base64.b64decode(public_key, validate=True) if isinstance(public_key, str) else public_key
        Ed25519PublicKey.from_public_bytes(raw).verify(base64.b64decode(signature),
                                                       release_statement(listing))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def public_key_of(private_key: bytes) -> str:
    """The base64 public key to publish for a raw 32-byte private key."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    pub = Ed25519PrivateKey.from_private_bytes(bytes(private_key)).public_key()
    return base64.b64encode(pub.public_bytes(serialization.Encoding.Raw,
                                             serialization.PublicFormat.Raw)).decode("ascii")
