"""Reading ELI licence keys and deciding what they grant.

Verification only. Keys are issued with a private signing key that never leaves its owner; this
module needs nothing but the matching public key, and works offline.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ._encoding import b64url_decode
from .errors import InvalidKey
from .products import (
    LEGACY_MAJOR,
    OFFICIAL_BUNDLES,
    PLATFORM,
    is_product,
    major_line,
    product_label,
)
from .versions import Version

PREFIX = "ELIV3-"
PLATFORM_FORMAT = 1
PRODUCT_FORMAT = 2
TIERS = frozenset({"trial", "personal", "pro", "enterprise"})

_SHAPE = re.compile(r"^ELIV3-[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$")


def format_for(product: str) -> int:
    """A key for ELI itself is format 1, which every ELI v3 build reads. A bundle's key is
    format 2, which builds from before bundles had keys refuse instead of misreading."""
    return PLATFORM_FORMAT if product == PLATFORM else PRODUCT_FORMAT


def normalize(key: str) -> str:
    text = str(key or "").strip()
    if text.upper().startswith(PREFIX):
        return PREFIX + text[len(PREFIX):].strip()
    return text


def fingerprint(key: str) -> str:
    return hashlib.sha256(normalize(key).encode("utf-8")).hexdigest()[:16]


def load_public_key(source: Any):
    """An Ed25519 public key from PEM text or bytes, a path to a PEM file, or a key object."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    if isinstance(source, Ed25519PublicKey):
        return source
    if isinstance(source, bytes):
        data = source
    elif isinstance(source, str) and "-----BEGIN" in source:
        data = source.encode("ascii")
    else:
        data = Path(source).expanduser().read_bytes()
    try:
        key = serialization.load_pem_public_key(data)
    except ValueError as exc:
        raise InvalidKey(f"not a PEM public key ({exc})") from None
    if not isinstance(key, Ed25519PublicKey):
        raise InvalidKey("the public key is not an Ed25519 key")
    return key


def eli_public_key():
    """ELI's own verification key. Every ELI product checks its keys against it."""
    from importlib.resources import files

    return load_public_key(files("eli_sdk").joinpath("eli.pub").read_bytes())


def _when(text: Any) -> datetime | None:
    if not text:
        return None
    try:
        moment = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class License:
    """What one key grants."""

    license_id: str
    tier: str
    seats: int
    issued_at: str
    product: str = PLATFORM
    major_version: int = LEGACY_MAJOR
    includes: Mapping[str, int] = field(default_factory=dict)
    expires_at: str | None = None
    customer_ref: str | None = None
    format: int = PLATFORM_FORMAT
    fingerprint: str = ""

    @property
    def label(self) -> str:
        return product_label(self.product)

    @property
    def perpetual(self) -> bool:
        return not self.expires_at

    def expired(self, now: datetime | None = None) -> bool:
        ends = _when(self.expires_at)
        return ends is not None and (now or datetime.now(timezone.utc)) > ends

    def as_dict(self) -> dict[str, Any]:
        return {
            "license_id": self.license_id, "tier": self.tier, "seats": self.seats,
            "issued_at": self.issued_at, "product": self.product,
            "major_version": self.major_version, "includes": dict(self.includes),
            "expires_at": self.expires_at, "customer_ref": self.customer_ref,
            "format": self.format, "fingerprint": self.fingerprint,
        }


def read_key(key: str, public_key: Any = None) -> License:
    """Verify a key and return what it grants. Raises InvalidKey.

    Checked against ELI's own key unless another is given.
    """
    from cryptography.exceptions import InvalidSignature

    text = normalize(key)
    if not _SHAPE.match(text):
        raise InvalidKey("not an ELI licence key")
    body_part, sig_part = text[len(PREFIX):].split(".", 1)
    try:
        body, signature = b64url_decode(body_part), b64url_decode(sig_part)
    except ValueError:
        raise InvalidKey("the key is not valid base64") from None
    try:
        verifier = eli_public_key() if public_key is None else load_public_key(public_key)
        verifier.verify(signature, body)
    except InvalidSignature:
        raise InvalidKey("the key's signature is invalid") from None
    try:
        raw = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise InvalidKey("the key's contents are not JSON") from None
    if not isinstance(raw, dict):
        raise InvalidKey("the key's contents are not an object")
    return _license(raw, fingerprint(text))


def _license(raw: dict[str, Any], key_print: str) -> License:
    try:
        lic = License(
            license_id=str(raw["license_id"]),
            tier=str(raw["tier"]).lower(),
            seats=max(1, int(raw.get("seats", 1))),
            issued_at=str(raw["issued_at"]),
            product=str(raw.get("product") or PLATFORM).lower(),
            major_version=int(raw.get("major_version") or LEGACY_MAJOR),
            includes={str(k).lower(): int(v) for k, v in dict(raw.get("includes") or {}).items()},
            expires_at=raw.get("expires_at"),
            customer_ref=raw.get("customer_ref"),
            format=int(raw.get("version", PLATFORM_FORMAT)),
            fingerprint=key_print,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidKey(f"the key's contents are incomplete ({exc})") from None
    if lic.format not in (PLATFORM_FORMAT, PRODUCT_FORMAT):
        raise InvalidKey(f"unsupported key format {lic.format}")
    if lic.tier not in TIERS:
        raise InvalidKey(f"unknown tier {lic.tier!r}")
    if not is_product(lic.product):
        raise InvalidKey(f"this key is for {lic.product!r}, a product this SDK does not know; "
                         "a newer SDK may")
    if lic.format != format_for(lic.product):
        raise InvalidKey("the key's format does not match its product")
    if lic.major_version < 1:
        raise InvalidKey("the key names no version line")
    check_includes(lic.product, lic.includes)
    return lic


def check_includes(product: str, includes: Mapping[str, int]) -> None:
    if not includes:
        return
    if product != PLATFORM:
        raise InvalidKey("only an ELI v3 key can include bundles")
    for name, line in includes.items():
        if name not in OFFICIAL_BUNDLES:
            raise InvalidKey(f"included product {name!r} is not an official bundle")
        if int(line) < 1:
            raise InvalidKey(f"included {name!r} needs a version line of 1 or more")


@dataclass(frozen=True)
class Entitlement:
    product: str
    granted: bool
    reason: str
    license: License | None = None
    included: bool = False


def entitlement(product: str, licenses: Iterable[License], *, version: str | Version | None = None,
                now: datetime | None = None) -> Entitlement:
    """Whether the licences cover a product, at a version if one is given.

    A product is covered by a key of its own, or, for a bundle, by an ELI v3 key that includes
    it. A key covers its version line and every earlier one: whoever bought 4.x may run 3.x.
    """
    product = str(product or "").lower()
    label = product_label(product)
    line = major_line(version) if version is not None else None
    held = list(licenses)
    reason = f"no {label} licence"

    for lic in held:
        if lic.product != product:
            continue
        if lic.expired(now):
            reason = f"the {label} licence has expired"
        elif line is not None and lic.major_version < line:
            reason = (f"your {label} licence covers {label} {lic.major_version}.x; "
                      f"{version} needs an upgrade")
        else:
            return Entitlement(product, True, f"{label} licence", lic)

    if product != PLATFORM:
        for lic in held:
            if lic.product != PLATFORM or product not in lic.includes:
                continue
            covered = int(lic.includes[product])
            if lic.expired(now):
                reason = "the ELI v3 licence that includes it has expired"
            elif line is not None and covered < line:
                reason = (f"your ELI v3 licence includes {label} {covered}.x; "
                          f"{version} needs an upgrade")
            else:
                return Entitlement(product, True, f"{label} is included in your ELI v3 licence",
                                   lic, included=True)
    return Entitlement(product, False, reason)


def shared_directory() -> Path:
    """Where every ELI product keeps the keys it has been given, so a key activated in one is
    seen by the others. ELI_KEYS_DIR overrides it."""
    override = os.environ.get("ELI_KEYS_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "ELI Keys"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "ELI Keys"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "eli-keys"


class KeyStore:
    """Licence keys kept as files, one per product, in a folder."""

    def __init__(self, directory: str | os.PathLike[str]):
        self.directory = Path(directory).expanduser()

    @classmethod
    def shared(cls) -> KeyStore:
        """The folder every ELI product reads and writes (shared_directory)."""
        return cls(shared_directory())

    def _path(self, product: str) -> Path:
        return self.directory / f"{product}.key"

    def add(self, key: str, public_key: Any = None) -> License:
        """Verify a key and keep it, replacing any key held for the same product."""
        lic = read_key(key, public_key)
        self.directory.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.directory, prefix=".key-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(normalize(key) + "\n")
            os.chmod(tmp, 0o600)
            os.replace(tmp, self._path(lic.product))
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        return lic

    def remove(self, product: str) -> bool:
        path = self._path(product)
        if path.is_file():
            path.unlink()
            return True
        return False

    def licenses(self, public_key: Any = None) -> list[License]:
        """Every key held that still verifies. One that doesn't is skipped, never trusted."""
        held = []
        for path in sorted(self.directory.glob("*.key")) if self.directory.is_dir() else []:
            try:
                held.append(read_key(path.read_text(encoding="utf-8"), public_key))
            except (InvalidKey, OSError):
                continue
        return held

    def entitlement(self, product: str, public_key: Any = None, *, version: str | None = None,
                    now: datetime | None = None) -> Entitlement:
        return entitlement(product, self.licenses(public_key), version=version, now=now)
