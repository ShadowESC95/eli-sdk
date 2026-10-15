"""eli-sdk: check keys, bundle descriptions and package manifests from the command line."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .bundles import check_bundle
from .errors import InvalidKey
from .keys import entitlement, read_key
from .packages import (
    check_package,
    compatible,
    file_digest,
    public_key_of,
    release_digest,
    release_statement,
    sign_release,
)


def _load_json(path: str) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"eli-sdk: can't read {path}: {exc}") from None


def _emit(args: argparse.Namespace, payload: dict[str, Any], lines: list[str]) -> None:
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))
    else:
        print("\n".join(lines))


def _report_lines(problems: list[str], warnings: list[str], ok_line: str) -> list[str]:
    lines = [f"problem: {p}" for p in problems] + [f"warning: {w}" for w in warnings]
    return lines + ([ok_line] if not problems else [])


def _cmd_key(args: argparse.Namespace) -> int:
    key = Path(args.key).read_text(encoding="utf-8").strip() if os.path.isfile(args.key) else args.key
    try:
        lic = read_key(key, Path(args.public_key) if args.public_key else None)
    except InvalidKey as exc:
        _emit(args, {"valid": False, "error": str(exc)}, [f"invalid: {exc}"])
        return 1
    payload: dict[str, Any] = {"valid": True, "license": lic.as_dict()}
    lines = [f"{lic.label} {lic.major_version}.x, {lic.tier}, {lic.seats} seat(s)",
             f"license_id: {lic.license_id}",
             "perpetual" if lic.perpetual else f"expires: {lic.expires_at}"]
    lines += [f"includes: {name} {line}.x" for name, line in lic.includes.items()]
    if args.product:
        got = entitlement(args.product, [lic], version=args.version)
        payload["entitlement"] = {"product": got.product, "granted": got.granted, "reason": got.reason}
        lines.append(("covers " if got.granted else "does not cover ") + f"{args.product}: {got.reason}")
        _emit(args, payload, lines)
        return 0 if got.granted else 1
    _emit(args, payload, lines)
    return 0


def _cmd_bundle(args: argparse.Namespace) -> int:
    report = check_bundle(_load_json(args.file), core_version=args.core)
    b = report.bundle
    summary = (f"{b.title} {b.version}: contract {b.contract}, {b.kind}, runs on ELI {b.core}"
               if b else "")
    _emit(args, {"ok": report.ok, "problems": report.problems, "warnings": report.warnings,
                 "product": b.product if b else None},
          _report_lines(report.problems, report.warnings, summary))
    return 0 if report.ok else 1


def _cmd_package(args: argparse.Namespace) -> int:
    manifest = _load_json(args.file)
    report = check_package(manifest)
    problems = list(report.problems)
    if args.eli:
        fits, why = compatible(manifest, args.eli)
        if not fits:
            problems.append(why)
    _emit(args, {"ok": not problems, "problems": problems, "warnings": report.warnings},
          _report_lines(problems, report.warnings,
                        f"{manifest.get('id')} {manifest.get('version')}: ok"))
    return 0 if not problems else 1


def _cmd_release(args: argparse.Namespace) -> int:
    listing = _load_json(args.file)
    if args.artifact:
        listing["sha256"] = file_digest(Path(args.artifact).read_bytes())
    report = check_package(listing)
    if not report.ok:
        _emit(args, {"ok": False, "problems": report.problems},
              _report_lines(report.problems, [], ""))
        return 1
    out: dict[str, Any] = {"statement": release_statement(listing).decode("utf-8"),
                           "digest": release_digest(listing)}
    if listing.get("sha256"):
        out["sha256"] = listing["sha256"]
    if args.sign:
        out["release_signature"] = sign_release(listing, Path(args.sign).read_bytes())
    _emit(args, out, [f"{k}: {v}" for k, v in out.items()])
    return 0


def _cmd_new_key(args: argparse.Namespace) -> int:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    path = Path(args.path)
    if path.exists():
        raise SystemExit(f"eli-sdk: {path} exists; not overwriting a signing key")
    raw = Ed25519PrivateKey.generate().private_bytes_raw()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
    public = public_key_of(raw)
    _emit(args, {"private_key": str(path), "public_key": public},
          [f"private key: {path} (keep it secret and backed up)", f"public key:  {public}"])
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="eli-sdk", description=__doc__)
    parser.add_argument("--version", action="version", version=f"eli-sdk {__version__}")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("key", help="verify a licence key and show what it grants")
    p.add_argument("key", help="the key, or a file holding it")
    p.add_argument("--public-key", help="a PEM public key to check against instead of ELI's")
    p.add_argument("--product", help="also check it covers this product")
    p.add_argument("--version", dest="version", help="at this release of the product")
    p.set_defaults(func=_cmd_key)

    p = sub.add_parser("bundle", help="check a bundle description against the contract")
    p.add_argument("file")
    p.add_argument("--core", help="also check it runs on this ELI version")
    p.set_defaults(func=_cmd_bundle)

    p = sub.add_parser("package", help="check a package manifest")
    p.add_argument("file")
    p.add_argument("--eli", help="also check it supports this ELI version")
    p.set_defaults(func=_cmd_package)

    p = sub.add_parser("release", help="the release statement and digest for a listing, signed")
    p.add_argument("file", help="the listing or manifest")
    p.add_argument("--artifact", help="the file being released; sets sha256 from it")
    p.add_argument("--sign", help="your raw Ed25519 private key file")
    p.set_defaults(func=_cmd_release)

    p = sub.add_parser("new-key", help="make a signing key for your releases")
    p.add_argument("path")
    p.set_defaults(func=_cmd_new_key)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
