"""Build on ELI: licence keys, the bundle contract and marketplace packages."""
from __future__ import annotations

__version__ = "1.3.0"

from .activation import ActivationError, activation_code, anchor_trial
from .bundles import CONTRACT, Bundle, BundleReport, check_bundle, read_bundle
from .errors import InvalidKey, InvalidManifest, NeedsActivation, SDKError
from .issuing import (
    activated_body,
    certify_issuer,
    issue,
    licence_body,
    new_signing_key,
    sign_key,
    sign_revocations,
)
from .keys import (
    ACTIVATION_FORMAT,
    Entitlement,
    IssuerCertificate,
    KeyStore,
    License,
    eli_public_key,
    entitlement,
    read_certificate,
    read_key,
)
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
from .products import OFFICIAL_BUNDLES, PLATFORM, TIER_SEATS, TRIAL_DAYS, bundle_product, major_line
from .revocations import RevocationList, Revocations, read_revocations
from .trial import LocalTrial, TrialStatus
from .versions import Version, VersionRange

__all__ = [
    "ActivationError", "activation_code", "anchor_trial",
    "CONTRACT", "Bundle", "BundleReport", "check_bundle", "read_bundle",
    "InvalidKey", "InvalidManifest", "NeedsActivation", "SDKError",
    "ACTIVATION_FORMAT", "Entitlement", "IssuerCertificate", "KeyStore", "License", "eli_public_key",
    "entitlement", "read_certificate", "read_key",
    "activated_body", "certify_issuer", "issue", "licence_body", "new_signing_key", "sign_key",
    "sign_revocations",
    "RevocationList", "Revocations", "read_revocations",
    "LocalTrial", "TrialStatus", "TIER_SEATS", "TRIAL_DAYS",
    "PackageReport", "check_package", "commerce", "compatible", "release_digest",
    "release_statement", "sign_release", "verify_release",
    "OFFICIAL_BUNDLES", "PLATFORM", "bundle_product", "major_line",
    "Version", "VersionRange",
    "__version__",
]
