import json
import os

import pytest

from eli_sdk.cli import main


def _run(capsys, *argv):
    code = main(list(argv))
    return code, capsys.readouterr().out


def test_a_key_is_verified_and_described(capsys, vectors, vector_key_file):
    code, out = _run(capsys, "key", vectors["keys"]["bundled"]["key"], "--public-key", str(vector_key_file))
    assert code == 0
    assert "ELI v3 3.x, enterprise" in out and "includes: legal 1.x" in out


def test_a_key_in_a_file_and_a_product_it_covers(capsys, vectors, vector_key_file, tmp_path):
    held = tmp_path / "k.txt"
    held.write_text(vectors["keys"]["bundled"]["key"] + "\n")
    code, out = _run(capsys, "--json", "key", str(held), "--public-key", str(vector_key_file),
                     "--product", "vr", "--version", "2.1")
    assert code == 0 and json.loads(out)["entitlement"]["granted"] is True
    code, _ = _run(capsys, "key", str(held), "--public-key", str(vector_key_file),
                   "--product", "vr", "--version", "3.0")
    assert code == 1


def test_an_invalid_key_fails(capsys, vectors, vector_key_file):
    code, out = _run(capsys, "key", vectors["keys"]["tampered"]["key"], "--public-key", str(vector_key_file))
    assert code == 1 and "signature" in out


def test_bundles_and_packages_are_checked(capsys, examples):
    code, out = _run(capsys, "bundle", str(examples / "bundles" / "eli-vr.json"), "--core", "3.0.137")
    assert code == 0 and "ELI VR 0.9.2: contract 2, in-process" in out
    code, out = _run(capsys, "bundle", str(examples / "bundles" / "eli-vr.json"), "--core", "3.0.100")
    assert code == 1 and "needs ELI" in out
    code, out = _run(capsys, "package", str(examples / "packages" / "notes-sync.json"), "--eli", "4.0")
    assert code == 1 and "supports ELI up to" in out


def test_a_release_is_digested_and_signed(capsys, examples, tmp_path):
    key = tmp_path / "signing.key"
    code, out = _run(capsys, "--json", "new-key", str(key))
    public = json.loads(out)["public_key"]
    artifact = tmp_path / "plugin.py"
    artifact.write_text("print('hi')\n")
    code, out = _run(capsys, "--json", "release", str(examples / "packages" / "unit-converter.json"),
                     "--artifact", str(artifact), "--sign", str(key))
    got = json.loads(out)
    assert code == 0 and len(got["digest"]) == 64 and got["sha256"] != "9f2c" + "0" * 60

    from eli_sdk import verify_release
    listing = json.loads((examples / "packages" / "unit-converter.json").read_text())
    listing["sha256"] = got["sha256"]
    assert verify_release(listing, got["release_signature"], public)


def test_a_signing_key_is_never_overwritten(capsys, tmp_path):
    key = tmp_path / "signing.key"
    _run(capsys, "new-key", str(key))
    before = key.read_bytes()
    with pytest.raises(SystemExit):
        main(["new-key", str(key)])
    assert key.read_bytes() == before
    if os.name != "nt":
        assert key.stat().st_mode & 0o777 == 0o600


def test_an_unreadable_file_is_reported(tmp_path):
    with pytest.raises(SystemExit, match="can't read"):
        main(["bundle", str(tmp_path / "missing.json")])
