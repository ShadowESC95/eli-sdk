import os
from datetime import datetime, timezone

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from eli_sdk import InvalidKey, KeyStore, entitlement, read_key
from eli_sdk.keys import fingerprint, load_public_key, normalize

NOW = datetime(2026, 10, 15, tzinfo=timezone.utc)


# Keys issued by ELI v3 itself, read the same way here.

def test_every_vector_reads_as_eli_reads_it(vectors, vector_key_file):
    for name, case in vectors["keys"].items():
        if case["valid"]:
            lic = read_key(case["key"], vector_key_file)
            assert lic.product == case["product"], name
            assert lic.format == case["format"], name
            if "major_version" in case:
                assert lic.major_version == case["major_version"], name
            assert dict(lic.includes) == case.get("includes", {}), name
            assert lic.expired(NOW) is case.get("expired", False), name
        else:
            with pytest.raises(InvalidKey, match=case["error"]):
                read_key(case["key"], vector_key_file)


def test_a_key_from_before_products_is_an_eli_v3_key(vectors, vector_key_file):
    lic = read_key(vectors["keys"]["legacy"]["key"], vector_key_file)
    assert (lic.product, lic.major_version, lic.perpetual) == ("eli", 3, True)


def test_the_prefix_and_whitespace_are_forgiven(vectors, vector_key_file):
    key = vectors["keys"]["eli_pro"]["key"]
    messy = "  eliv3-" + key[6:] + "\n"
    assert normalize(messy) == key
    assert read_key(messy, vector_key_file).fingerprint == fingerprint(key)


@pytest.mark.parametrize("junk", ["", "hello", "ELIV3-abc", "ELIV3-a.b!"])
def test_junk_is_not_a_key(junk, vector_key_file):
    with pytest.raises(InvalidKey):
        read_key(junk, vector_key_file)


def test_a_key_from_another_issuer_is_refused(issuer, vector_key_file):
    with pytest.raises(InvalidKey, match="signature"):
        read_key(issuer.key(), vector_key_file)


def test_the_public_key_must_be_ed25519(issuer, tmp_path):
    other = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    with pytest.raises(InvalidKey, match="Ed25519"):
        read_key(issuer.key(), other)
    with pytest.raises(InvalidKey, match="PEM"):
        load_public_key(b"-----BEGIN PUBLIC KEY-----\nnot a key\n-----END PUBLIC KEY-----\n")


@pytest.mark.parametrize("fields,error", [
    ({"tier": "platinum"}, "unknown tier"),
    ({"version": 4}, "unsupported key format"),
    ({"product": "legal", "version": 1}, "does not match its product"),
    ({"includes": {"legal": 0}}, "version line of 1"),
    ({"major_version": -1}, "no version line"),
])
def test_what_eli_refuses_is_refused(issuer, fields, error):
    with pytest.raises(InvalidKey, match=error):
        read_key(issuer.key(**fields), issuer.public_pem)


def test_incomplete_contents_are_refused(issuer):
    from eli_sdk._encoding import b64url_encode
    raw = b'{"tier":"pro"}'
    bare = f"ELIV3-{b64url_encode(raw)}.{b64url_encode(issuer.private.sign(raw))}"
    with pytest.raises(InvalidKey, match="incomplete"):
        read_key(bare, issuer.public_pem)


# What the keys grant.

def _lic(issuer, **fields):
    return read_key(issuer.key(**fields), issuer.public_pem)


def test_a_bundle_is_granted_by_its_own_key(issuer):
    got = entitlement("legal", [_lic(issuer, product="legal", major_version=1)], version="0.6.1")
    assert got.granted and not got.included


def test_a_bundle_is_granted_by_an_eli_v3_key_that_includes_it(issuer):
    lic = _lic(issuer, includes={"legal": 1})
    got = entitlement("legal", [lic], version="1.4")
    assert got.granted and got.included and "included" in got.reason
    assert not entitlement("vr", [lic]).granted


def test_a_key_covers_its_line_and_earlier_ones(issuer):
    lic = _lic(issuer, product="legal", major_version=2)
    assert entitlement("legal", [lic], version="1.9").granted
    assert entitlement("legal", [lic], version="2.5").granted
    later = entitlement("legal", [lic], version="3.0")
    assert not later.granted and "covers ELI Legal 2.x" in later.reason


def test_an_eli_v3_key_does_not_open_a_bundle_or_the_reverse(issuer):
    assert not entitlement("legal", [_lic(issuer)]).granted
    assert not entitlement("eli", [_lic(issuer, product="legal")]).granted


def test_an_expired_key_grants_nothing(issuer):
    lic = _lic(issuer, tier="trial", expires_at="2026-01-01T00:00:00Z")
    got = entitlement("eli", [lic], now=NOW)
    assert not got.granted and "expired" in got.reason
    assert entitlement("eli", [lic], now=datetime(2025, 12, 1, tzinfo=timezone.utc)).granted


def test_an_inclusion_is_bounded_by_its_own_line(issuer):
    got = entitlement("vr", [_lic(issuer, includes={"vr": 1})], version="2.0")
    assert not got.granted and "includes ELI VR 1.x" in got.reason


# Keeping keys.

def test_the_store_keeps_one_key_per_product(issuer, tmp_path):
    store = KeyStore(tmp_path / "keys")
    store.add(issuer.key(license_id="first", product="legal"), issuer.public_pem)
    store.add(issuer.key(license_id="second", product="legal"), issuer.public_pem)
    store.add(issuer.key(license_id="v3"), issuer.public_pem)
    held = {lic.product: lic.license_id for lic in store.licenses(issuer.public_pem)}
    assert held == {"legal": "second", "eli": "v3"}
    if os.name != "nt":
        assert (tmp_path / "keys" / "legal.key").stat().st_mode & 0o777 == 0o600
    assert store.entitlement("legal", issuer.public_pem, version="0.9").granted
    assert store.remove("legal") and not store.remove("legal")


def test_the_store_never_trusts_an_edited_key(issuer, tmp_path):
    store = KeyStore(tmp_path)
    store.add(issuer.key(product="vr"), issuer.public_pem)
    path = tmp_path / "vr.key"
    path.write_text(path.read_text()[:-5] + "AAAA\n")
    assert store.licenses(issuer.public_pem) == []


def test_the_store_refuses_a_bad_key_and_keeps_nothing(issuer, tmp_path):
    store = KeyStore(tmp_path / "k")
    with pytest.raises(InvalidKey):
        store.add("ELIV3-nope.nope", issuer.public_pem)
    assert store.licenses(issuer.public_pem) == []


def test_paths_may_start_with_home(issuer, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    (tmp_path / "eli.pub").write_bytes(issuer.public_pem)
    store = KeyStore("~/keys")
    assert store.directory == tmp_path / "keys"
    store.add(issuer.key(product="vr"), "~/eli.pub")
    assert [lic.product for lic in store.licenses("~/eli.pub")] == ["vr"]


def test_elis_own_key_ships_with_the_sdk_and_is_the_default(issuer):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    from eli_sdk import eli_public_key
    assert isinstance(eli_public_key(), Ed25519PublicKey)
    with pytest.raises(InvalidKey, match="signature"):
        read_key(issuer.key())          # a stranger's key is not ELI's


def test_every_product_shares_one_key_folder(issuer, tmp_path, monkeypatch):
    from eli_sdk.keys import shared_directory
    monkeypatch.setenv("ELI_KEYS_DIR", str(tmp_path / "shared"))
    assert KeyStore.shared().directory == tmp_path / "shared"
    KeyStore.shared().add(issuer.key(includes={"legal": 1}), issuer.public_pem)
    assert KeyStore.shared().entitlement("legal", issuer.public_pem, version="0.6.1").granted
    monkeypatch.delenv("ELI_KEYS_DIR")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    if os.name != "nt" and __import__("sys").platform != "darwin":
        assert shared_directory() == tmp_path / "cfg" / "eli-keys"
