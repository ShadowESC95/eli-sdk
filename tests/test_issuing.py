"""Making keys: with ELI's key or a certified issuer's, read back exactly as the products read
them; withdrawn when a revocation list says so; bound to one machine when they name one."""
from datetime import datetime, timedelta, timezone

import pytest

from eli_sdk import InvalidKey, KeyStore, entitlement, read_key
from eli_sdk.issuing import (
    certify_issuer,
    issue,
    licence_body,
    new_signing_key,
    public_pem_of,
    sign_key,
    sign_revocations,
)
from eli_sdk.keys import read_certificate
from eli_sdk.revocations import Revocations, read_revocations

NOW = datetime(2026, 11, 26, tzinfo=timezone.utc)


@pytest.fixture()
def master():
    private, public = new_signing_key()
    return private, public


@pytest.fixture()
def shop(master):
    """An online issuer, certified by the offline key for a year."""
    private, public = new_signing_key()
    cert = certify_issuer(master[0], public, issuer_id="shop-2026",
                          not_before=NOW - timedelta(days=1), not_after=NOW + timedelta(days=365))
    return private, cert


def test_every_tier_and_product_is_issued_and_read_back(master):
    for product in ("eli", "legal", "vr", "healthcare", "finance"):
        for tier in ("trial", "personal", "pro", "enterprise"):
            key, lic = issue(product, tier, master[0], public_key=master[1], customer_ref="t-1")
            assert read_key(key, master[1]) == lic
            assert (lic.product, lic.tier, lic.format) == (product, tier, 1 if product == "eli" else 2)
    _, pro = issue("legal", "pro", master[0], public_key=master[1])
    assert pro.seats == 3 and pro.perpetual and pro.major_version == 1
    _, trial = issue("legal", "trial", master[0], public_key=master[1])
    assert trial.trial and not trial.perpetual, "a trial always ends (seven days by default)"


def test_a_bundled_sale_and_an_upgrade_line(master):
    key, lic = issue("eli", "pro", master[0], public_key=master[1], includes=["legal", "vr:2"])
    assert dict(lic.includes) == {"legal": 1, "vr": 2}
    assert entitlement("legal", [lic], version="1.4.0").included
    assert not entitlement("vr", [lic], version="3.0").granted
    with pytest.raises(InvalidKey, match="only an ELI v3 key"):
        issue("legal", "pro", master[0], public_key=master[1], includes=["vr"])


def test_a_key_from_a_certified_issuer_is_an_eli_key(master, shop):
    key, lic = issue("legal", "pro", shop[0], certificate=shop[1], public_key=master[1],
                     issued_at=NOW)
    assert lic.issuer_id == "shop-2026"
    assert read_key(key, master[1]).license_id == lic.license_id


def test_an_issuer_cannot_sign_outside_its_certificate(master):
    private, public = new_signing_key()
    only_vr = certify_issuer(master[0], public, issuer_id="vr-shop", products=["vr"],
                             not_before=NOW, not_after=NOW + timedelta(days=30))
    with pytest.raises(InvalidKey, match="not certified for ELI Legal"):
        issue("legal", "pro", private, certificate=only_vr, public_key=master[1], issued_at=NOW)
    with pytest.raises(InvalidKey, match="outside"):
        issue("vr", "pro", private, certificate=only_vr, public_key=master[1],
              issued_at=NOW + timedelta(days=60))


def test_a_certificate_must_come_from_elis_key(master):
    rogue, _ = new_signing_key()
    private, public = new_signing_key()
    cert = certify_issuer(rogue, public, issuer_id="rogue", not_after=NOW + timedelta(days=9))
    with pytest.raises(InvalidKey, match="not signed by ELI"):
        read_certificate(cert, master[1])
    body = licence_body("legal", "pro", issued_at=NOW)
    with pytest.raises(InvalidKey, match="not signed by ELI"):
        sign_key(body, private, certificate=cert, public_key=master[1])


def test_an_edited_key_does_not_verify(master):
    key, _ = issue("legal", "trial", master[0], public_key=master[1])
    body, sig = key[6:].split(".")
    import base64
    import json

    raw = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    raw["tier"], raw["expires_at"] = "pro", None
    forged = base64.urlsafe_b64encode(json.dumps(raw).encode()).decode().rstrip("=")
    with pytest.raises(InvalidKey, match="signature"):
        read_key(f"ELIV3-{forged}.{sig}", master[1])


def test_revocation_withdraws_a_licence_and_an_issuer(master, shop, tmp_path):
    key, lic = issue("legal", "pro", shop[0], certificate=shop[1], public_key=master[1], issued_at=NOW)
    store = KeyStore(tmp_path)
    store.add(key, master[1])
    assert store.entitlement("legal", master[1], now=NOW).granted

    # the shop withdraws its own licence (a refund)
    by_shop = sign_revocations(shop[0], certificate=shop[1], serial=1, licences=[lic.license_id])
    assert store.add_revocations(by_shop, master[1])
    got = store.entitlement("legal", master[1], now=NOW)
    assert not got.granted and "withdrawn" in got.reason
    with pytest.raises(InvalidKey, match="withdrawn"):
        store.add(key, master[1])
    assert not store.add_revocations(by_shop, master[1]), "the same list again changes nothing"

    # a shop may not withdraw issuers, nor another issuer's licences
    with pytest.raises(InvalidKey, match="only ELI's own key"):
        sign_revocations(shop[0], certificate=shop[1], serial=2, issuers=["shop-2026"])
    _, own = issue("legal", "pro", master[0], public_key=master[1])
    revs = Revocations()
    revs.add(read_revocations(sign_revocations(shop[0], certificate=shop[1], serial=3,
                                               licences=[own.license_id]), master[1]))
    assert revs.why(own) == "", "an issuer withdraws only what it issued"

    # ELI's own key withdraws the whole issuer, as after a break-in
    other, other_lic = issue("legal", "personal", shop[0], certificate=shop[1], public_key=master[1],
                             issued_at=NOW)
    revs.add(read_revocations(sign_revocations(master[0], serial=1, issuers=["shop-2026"]), master[1]))
    assert "issuer that has been withdrawn" in revs.why(other_lic)


def test_a_machine_bound_key_works_on_that_machine_only(master, tmp_path):
    key, lic = issue("legal", "trial", master[0], public_key=master[1], machine="a" * 64)
    assert entitlement("legal", [lic], machine="a" * 64).granted
    got = entitlement("legal", [lic], machine="b" * 64)
    assert not got.granted and "another machine" in got.reason
    with pytest.raises(InvalidKey, match="another machine"):
        KeyStore(tmp_path).add(key, master[1], machine="b" * 64)


def test_a_trial_key_never_takes_a_paid_keys_place(master, tmp_path):
    store = KeyStore(tmp_path)
    paid, _ = issue("legal", "pro", master[0], public_key=master[1])
    trial, _ = issue("legal", "trial", master[0], public_key=master[1])
    store.add(paid, master[1])
    with pytest.raises(InvalidKey, match="already holds a paid"):
        store.add(trial, master[1])
    assert store.entitlement("legal", master[1]).license.tier == "pro"


def test_the_public_half_of_a_key_is_what_verifies(master):
    assert public_pem_of(master[0]) == master[1]


def test_a_future_bundle_is_issued_and_older_builds_still_honour_the_rest(master):
    from eli_sdk.products import OFFICIAL_BUNDLES, register_product

    _, lic = issue("eli", "pro", master[0], public_key=master[1], includes={"legal": 1})
    assert lic.includes == {"legal": 1}
    body = licence_body("eli", "pro", includes={"legal": 1})
    body["includes"]["medical"] = 1  # a bundle released after this SDK
    key = sign_key(body, master[0], public_key=master[1])
    older = read_key(key, master[1])
    assert entitlement("legal", [older]).included, "the key still opens what this build knows"
    assert entitlement("medical", [older]).included, "and the new bundle's own program honours it"
    try:
        register_product("medical", "ELI Medical")
        own, lic2 = issue("medical", "pro", master[0], public_key=master[1])
        assert lic2.product == "medical" and lic2.format == 2 and lic2.label == "ELI Medical"
    finally:
        OFFICIAL_BUNDLES.pop("medical", None)
    with pytest.raises(InvalidKey, match="not .*know"):
        read_key(own, master[1])
