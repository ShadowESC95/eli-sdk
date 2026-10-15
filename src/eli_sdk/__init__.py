"""Build on ELI: licence keys, the bundle contract and marketplace packages."""
from __future__ import annotations

__version__ = "1.0.0"

from .bundles import CONTRACT, Bundle, BundleReport, check_bundle, read_bundle
from .errors import InvalidKey, InvalidManifest, SDKError
from .keys import Entitlement, KeyStore, License, eli_public_key, entitlement, read_key
from .packages import (
    PackageReport,
    check_package,
    commerce,
    compatible,
    release_digest,
    release_statement,
    sign_release,
    verify_release,
)
from .products import OFFICIAL_BUNDLES, PLATFORM, bundle_product, major_line
from .versions import Version, VersionRange

__all__ = [
    "CONTRACT", "Bundle", "BundleReport", "check_bundle", "read_bundle",
    "InvalidKey", "InvalidManifest", "SDKError",
    "Entitlement", "KeyStore", "License", "eli_public_key", "entitlement", "read_key",
    "PackageReport", "check_package", "commerce", "compatible", "release_digest",
    "release_statement", "sign_release", "verify_release",
    "OFFICIAL_BUNDLES", "PLATFORM", "bundle_product", "major_line",
    "Version", "VersionRange",
    "__version__",
]
