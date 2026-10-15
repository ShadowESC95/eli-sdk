import base64
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from eli_sdk import check_package, commerce, compatible, release_digest, sign_release, verify_release
from eli_sdk.packages import public_key_of, release_statement, risk_of


def _plugin(**over):
    raw = {"id": "converter", "name": "Converter", "version": "1.0.0", "description": "Convert",
           "author": "Acme", "license": "MIT", "sha256": "a" * 64}
    raw.update(over)
    return raw


@pytest.mark.parametrize("name", ["unit-converter.json", "notes-sync.json", "files-mcp.json"])
def test_the_examples_are_accepted(examples, name):
    report = check_package(json.loads((examples / "packages" / name).read_text()))
    assert report.ok, report.problems
    assert report.warnings == []


@pytest.mark.parametrize("over,problem", [
    ({"name": ""}, "missing required field: name"),
    ({"id": "Converter"}, "id must be"),
    ({"version": "one"}, "is not a version"),
    ({"kind": "theme"}, "kind must be"),
    ({"permissions": "network"}, "must be a list"),
    ({"pip": "requests"}, "pip must be a list"),
    ({"sha256": "abc"}, "64 hex"),
    ({"kind": "mcp"}, "describes its server"),
    ({"kind": "mcp", "mcp": {"transport": "stdio"}}, "needs mcp.command"),
    ({"kind": "mcp", "mcp": {"transport": "http", "url": "ftp://x"}}, "mcp.url"),
    ({"kind": "mcp", "mcp": {"transport": "pigeon"}}, "mcp.transport"),
    ({"price": -1}, "cannot be negative"),
    ({"price": "lots"}, "must be a number"),
    ({"purchase": {"model": "rental"}}, "purchase.model"),
    ({"purchase": {"purchase_url": "http://x.example"}}, "https URL"),
    ({"entitlement": {"method": "honour"}}, "entitlement.method"),
    ({"eli_min_version": "three"}, "is not a version"),
    ({"eli_min_version": "3.2.0", "eli_max_version": "3.1.0"}, "below eli_min_version"),
    ({"support_url": "mailto:help@x.example"}, "http(s) URL"),
])
def test_what_the_marketplace_refuses(over, problem):
    report = check_package(_plugin(**over))
    assert not report.ok
    assert any(problem in p for p in report.problems), report.problems


def test_what_it_warns_about():
    report = check_package(_plugin(permissions=["network", "teleport"], homepage="http://x.example",
                                   sha256=None, entitlement={"method": "marketplace"}))
    assert report.ok
    joined = " ".join(report.warnings)
    for expected in ("teleport", "privacy notice", "plain http", "no sha256", "integrated checkout"):
        assert expected in joined, expected


def test_how_it_is_sold():
    assert commerce({"price": 5, "currency": "USD"})["needs_key"] is True
    honour = commerce({"purchase": {"model": "perpetual", "price": 5}, "entitlement": {"method": "none"}})
    assert honour["needs_key"] is False and honour["price_display"] == "5 EUR"
    assert commerce({})["model"] == "free"


def test_which_eli_it_supports():
    assert compatible({"eli_min_version": "3.0.0"}, "3.0.137") == (True, "")
    assert not compatible({"eli_min_version": "3.1.0"}, "3.0.137")[0]
    assert not compatible({"eli_max_version": "2.9"}, "3.0")[0]
    assert compatible({}, "dev")[0]


def test_release_statements_match_eli(vectors):
    raw_key = vectors["public_key_raw"]
    for case in vectors["release_statements"]:
        assert release_statement(case["listing"]).decode("utf-8") == case["statement"], case["name"]
        assert release_digest(case["listing"]) == case["digest"], case["name"]
        assert verify_release(case["listing"], case["signature"], raw_key), case["name"]


def test_display_text_is_outside_the_signature(vectors):
    case = vectors["release_statements"][0]
    reworded = dict(case["listing"], name="Better name", description="Better words", price=3)
    assert verify_release(reworded, case["signature"], vectors["public_key_raw"])


@pytest.mark.parametrize("change", [{"permissions": ["process_exec"]}, {"pip": ["evil"]},
                                    {"version": "9.9.9"}, {"official": True}, {"sha256": "0" * 64}])
def test_what_runs_is_inside_it(vectors, change):
    case = vectors["release_statements"][0]
    assert not verify_release(dict(case["listing"], **change), case["signature"], vectors["public_key_raw"])


def test_publishers_sign_their_own_releases():
    private = Ed25519PrivateKey.generate().private_bytes_raw()
    listing = _plugin(permissions=["network"])
    signature = sign_release(listing, private)
    assert verify_release(listing, signature, public_key_of(private))
    assert not verify_release(listing, signature, base64.b64encode(b"\0" * 32).decode())
    assert not verify_release(listing, "not base64!", public_key_of(private))


def test_risk():
    assert risk_of([]) == "low"
    assert risk_of(["notifications", "model_access"]) == "medium"
    assert risk_of(["network", "process_exec"]) == "critical"
    assert risk_of(["unheard_of"]) == "critical"
