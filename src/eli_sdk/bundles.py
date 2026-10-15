"""The bundle contract: how a separate application describes itself to ELI.

A bundle is an application of its own that runs on ELI's core. In process, it is found through
the ``eli.bundles`` entry-point group and named by a ``launch`` function; as its own program, it
registers a JSON description with a ``command``. Both describe themselves the same way, and
:func:`check_bundle` holds a description to the contract.

Contract 2 adds what contract 1 left unsaid: which ELI cores it runs on, what it uses from ELI,
where its data lives, and which of its own earlier data it can upgrade.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .errors import InvalidManifest
from .products import bundle_product, valid_id
from .versions import Version, VersionRange

CONTRACT = 2
SUPPORTED_CONTRACTS = (1, 2)

NEEDS = frozenset({"server"})

# What ELI offers a bundle today. A bundle may name others; ELI ignores what it doesn't offer, and
# check_bundle says so rather than refusing, so a newer bundle still loads on an older core.
CAPABILITIES = frozenset({
    "model.generate",
    "settings.read",
    "server.chat",
    "server.speech_in",
    "server.speech_out",
    "server.world_feed",
})

_CAPABILITY = re.compile(r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+$")
_LAUNCH = re.compile(r"^[A-Za-z_][\w.]*:[A-Za-z_]\w*$")
_FOLDER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
# Folders that belong to ELI itself. A bundle keeps its data out of them.
_CORE_FOLDERS = frozenset({"eli", "eli_v3", "eli-v3", "elidata", "eli_data"})

_KNOWN = {"contract", "id", "title", "summary", "version", "edition", "icon", "launch", "command",
          "needs", "core", "requires_core", "capabilities", "data", "upgrade", "publisher"}


@dataclass(frozen=True)
class Bundle:
    id: str
    title: str
    version: str
    contract: int = CONTRACT
    edition: str = ""
    summary: str = ""
    icon: str = ""
    publisher: str = ""
    launch: str = ""
    command: tuple[str, ...] = ()
    needs: tuple[str, ...] = ()
    core: VersionRange = field(default_factory=VersionRange)
    capabilities: tuple[str, ...] = ()
    data_folder: str = ""
    data_version: int = 1
    migrates_from: int = 1
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def kind(self) -> str:
        return "in-process" if self.launch else "external"

    @property
    def product(self) -> str | None:
        """The ELI Product whose key starts it, or None for another publisher's bundle."""
        return bundle_product(self.id, self.edition)

    def runs_on(self, core_version: str | Version) -> tuple[bool, str]:
        if self.core.unbounded or self.core.contains(core_version):
            return True, ""
        return False, f"{self.title} {self.version} needs ELI {self.core}; this is {core_version}"

    def can_upgrade_from(self, installed: int) -> tuple[bool, str]:
        """Whether this release can take over data written in format `installed`."""
        if installed > self.data_version:
            return False, (f"the data was written by a newer {self.title} (format {installed}); "
                           f"this release reads up to {self.data_version}")
        if installed < self.migrates_from:
            return False, (f"the data is format {installed}; this release upgrades from "
                           f"{self.migrates_from} onwards, so install an intermediate release first")
        return True, ""


@dataclass
class BundleReport:
    ok: bool
    problems: list[str]
    warnings: list[str]
    bundle: Bundle | None = None


def check_bundle(raw: Any, *, core_version: str | Version | None = None) -> BundleReport:
    """Hold a bundle description to the contract. Problems refuse it; warnings don't.

    With `core_version`, a bundle that does not run on that core is a problem too.
    """
    problems: list[str] = []
    warnings: list[str] = []
    if not isinstance(raw, dict):
        return BundleReport(False, ["a bundle description is a JSON object"], [])

    try:
        contract = int(raw.get("contract", 1))
    except (TypeError, ValueError):
        return BundleReport(False, [f"contract must be a number, not {raw.get('contract')!r}"], [])
    if contract not in SUPPORTED_CONTRACTS:
        return BundleReport(False, [f"contract {contract} is newer than this SDK "
                                    f"({max(SUPPORTED_CONTRACTS)})"], [])

    bundle_id = str(raw.get("id") or "").strip().lower()
    if not valid_id(bundle_id):
        problems.append("id must be 1-48 lowercase letters, digits, - or _")
    title = str(raw.get("title") or bundle_id).strip()
    version = str(raw.get("version") or "").strip()
    if Version.parse(version) is None:
        problems.append(f"version {version!r} is not a version")
    edition = str(raw.get("edition") or bundle_id).strip().lower()

    launch = str(raw.get("launch") or "").strip()
    command = raw.get("command") or ()
    if launch and not _LAUNCH.match(launch):
        problems.append("launch must name a function as module:function")
    if command and (not isinstance(command, (list, tuple))
                    or not all(isinstance(c, str) and c for c in command)):
        problems.append("command must be a list of strings")
        command = ()
    if not launch and not command:
        problems.append("a bundle names a launch function (in process) or a command (its own program)")

    needs = raw.get("needs") or []
    if not isinstance(needs, list):
        problems.append("needs must be a list")
        needs = []
    for need in needs:
        if need not in NEEDS:
            problems.append(f"needs: {need!r} is not something ELI provides ({', '.join(sorted(NEEDS))})")

    core = VersionRange()
    spec = raw.get("core") if raw.get("core") not in (None, "", {}) else raw.get("requires_core")
    try:
        core = VersionRange.parse(spec)
    except ValueError as exc:
        problems.append(f"core: {exc}")

    capabilities = raw.get("capabilities") or []
    if not isinstance(capabilities, list):
        problems.append("capabilities must be a list")
        capabilities = []
    for cap in capabilities:
        if not isinstance(cap, str) or not _CAPABILITY.match(cap):
            problems.append(f"capability {cap!r} is not a dotted lowercase name")
        elif cap not in CAPABILITIES:
            warnings.append(f"capability {cap!r} is not one this SDK knows ELI to offer")
    if "server" in needs and not any(str(c).startswith("server.") for c in capabilities):
        warnings.append('needs "server" but names no server.* capability it uses')

    data = raw.get("data") or {}
    folder, data_version, migrates_from = "", 1, 1
    if not isinstance(data, dict):
        problems.append("data must be an object")
    else:
        folder = str(data.get("folder") or "").strip()
        if folder and (not _FOLDER.match(folder) or folder.lower() in _CORE_FOLDERS):
            problems.append(f"data folder {folder!r} must be a plain name of the bundle's own, "
                            "never one of ELI's")
    upgrade = raw.get("upgrade") or {}
    if not isinstance(upgrade, dict):
        problems.append("upgrade must be an object")
    else:
        try:
            data_version = int(upgrade.get("data_version", 1))
            migrates_from = int(upgrade.get("migrates_from", data_version))
        except (TypeError, ValueError):
            problems.append("upgrade.data_version and upgrade.migrates_from are whole numbers")
        else:
            if data_version < 1 or not 1 <= migrates_from <= data_version:
                problems.append("upgrade needs 1 <= migrates_from <= data_version")

    if contract >= 2:
        if core.unbounded:
            problems.append("contract 2 names the ELI cores it runs on (core)")
        if not folder:
            problems.append("contract 2 names its own data folder (data.folder)")
    else:
        warnings.append("contract 1 says nothing of the cores it runs on, what it uses from ELI "
                        "or where its data lives; contract 2 does")

    for key in sorted(set(raw) - _KNOWN):
        warnings.append(f"{key!r} is not part of the contract and is passed through as is")

    bundle = None
    if not problems:
        bundle = Bundle(
            id=bundle_id, title=title, version=version, contract=contract, edition=edition,
            summary=str(raw.get("summary") or ""), icon=str(raw.get("icon") or ""),
            publisher=str(raw.get("publisher") or ""), launch=launch, command=tuple(command),
            needs=tuple(needs), core=core, capabilities=tuple(capabilities), data_folder=folder,
            data_version=data_version, migrates_from=migrates_from,
            extra={k: v for k, v in raw.items() if k not in _KNOWN},
        )
        if core_version is not None:
            ok, why = bundle.runs_on(core_version)
            if not ok:
                problems.append(why)
                bundle = None
    return BundleReport(not problems, problems, warnings, bundle)


def read_bundle(raw: Any, *, core_version: str | Version | None = None) -> Bundle:
    """The bundle a description declares. Raises InvalidManifest with every problem found."""
    report = check_bundle(raw, core_version=core_version)
    if not report.ok or report.bundle is None:
        raise InvalidManifest(report.problems)
    return report.bundle
