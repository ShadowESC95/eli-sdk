import json

import pytest

from eli_sdk import InvalidManifest, check_bundle, read_bundle

# What ELI v3 reads today: contract 1, as ELI Legal describes itself.
CONTRACT_1 = {"contract": 1, "id": "legal", "title": "ELI Legal", "version": "0.5.0",
              "edition": "legal", "launch": "eli_legal.bundle:launch"}


def _base(**over):
    raw = {"contract": 2, "id": "acme", "title": "Acme", "version": "1.0.0",
           "launch": "acme.bundle:launch", "core": {"min": "3.0", "below": "4"},
           "data": {"folder": "acme"}}
    raw.update(over)
    return raw


@pytest.mark.parametrize("name", ["eli-legal.json", "eli-vr.json", "standalone-app.json"])
def test_the_examples_keep_the_contract(examples, name):
    report = check_bundle(json.loads((examples / "bundles" / name).read_text()), core_version="3.0.137")
    assert report.ok, report.problems
    assert report.warnings == []


def test_contract_1_still_loads_and_is_told_what_2_adds():
    report = check_bundle(CONTRACT_1)
    assert report.ok and report.bundle.product == "legal" and report.bundle.kind == "in-process"
    assert any("contract 2" in w for w in report.warnings)


def test_contract_2_says_where_it_runs_and_where_its_data_lives():
    report = check_bundle(_base(core=None, data=None))
    assert not report.ok
    assert any("core" in p for p in report.problems)
    assert any("data.folder" in p for p in report.problems)


def test_a_newer_contract_is_refused_plainly():
    report = check_bundle(_base(contract=3))
    assert not report.ok and "newer than this SDK" in report.problems[0]


@pytest.mark.parametrize("over,problem", [
    ({"id": "Bad Id!"}, "id must be"),
    ({"version": "soon"}, "is not a version"),
    ({"launch": "acme"}, "module:function"),
    ({"launch": "", "command": []}, "launch function"),
    ({"launch": "", "command": ["ok", 3]}, "list of strings"),
    ({"needs": ["gpu"]}, "not something ELI provides"),
    ({"core": ">=4,<3"}, "core:"),
    ({"capabilities": ["Chat"]}, "dotted lowercase"),
    ({"data": {"folder": "ELI_v3"}}, "never one of ELI's"),
    ({"data": {"folder": "../escape"}}, "plain name"),
    ({"upgrade": {"data_version": 2, "migrates_from": 3}}, "migrates_from"),
    ({"upgrade": {"data_version": "two"}}, "whole numbers"),
])
def test_what_breaks_the_contract(over, problem):
    report = check_bundle(_base(**over))
    assert not report.ok
    assert any(problem in p for p in report.problems), report.problems


def test_warnings_do_not_refuse():
    report = check_bundle(_base(capabilities=["model.dream"], needs=["server"], colour="teal"))
    assert report.ok
    joined = " ".join(report.warnings)
    assert "model.dream" in joined and "server.*" in joined and "colour" in joined
    assert report.bundle.extra == {"colour": "teal"}


def test_the_core_it_runs_on():
    bundle = read_bundle(_base())
    assert bundle.runs_on("3.0.137") == (True, "")
    ok, why = bundle.runs_on("4.0")
    assert not ok and "needs ELI >=3.0,<4" in why
    assert not check_bundle(_base(), core_version="2.4").ok


def test_the_legacy_requires_core_field_is_read():
    bundle = read_bundle(_base(core=None, requires_core=">=3.0.131"))
    assert bundle.runs_on("3.0.131")[0] and not bundle.runs_on("3.0.130")[0]


def test_upgrading_its_own_data():
    bundle = read_bundle(_base(upgrade={"data_version": 3, "migrates_from": 2}))
    assert bundle.can_upgrade_from(2)[0] and bundle.can_upgrade_from(3)[0]
    assert "intermediate release" in bundle.can_upgrade_from(1)[1]
    assert "newer" in bundle.can_upgrade_from(4)[1]


def test_an_external_bundle_is_its_own_program():
    bundle = read_bundle(_base(launch="", command=["/opt/acme/run"]))
    assert bundle.kind == "external" and bundle.command == ("/opt/acme/run",)
    assert bundle.product is None


def test_read_bundle_says_everything_wrong_at_once():
    with pytest.raises(InvalidManifest) as caught:
        read_bundle({"contract": 2, "id": "X X"})
    assert len(caught.value.problems) >= 3


def test_not_an_object():
    assert not check_bundle(["legal"]).ok
    assert not check_bundle({"contract": "two"}).ok
