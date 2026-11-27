"""Keys bought to be activated: what they grant before and after, the store's answers as a buyer
reads them, giving a seat back, single activations released, and the trial held to the store's."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from eli_sdk import (
    ActivationError,
    KeyStore,
    LocalTrial,
    NeedsActivation,
    Revocations,
    activated_body,
    activation_code,
    anchor_trial,
    entitlement,
    licence_body,
    read_key,
    read_revocations,
    sign_key,
    sign_revocations,
)
from eli_sdk import activation as act
from eli_sdk.errors import InvalidKey

HERE = "a" * 64
THERE = "b" * 64


class Signer:
    def __init__(self):
        self.private = Ed25519PrivateKey.generate()
        self.public = self.private.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)

    def bought(self, product="legal", seats=1, **fields):
        return sign_key(licence_body(product, "pro", seats=seats, activate=True, license_id="L-1", **fields),
                        self.private, public_key=self.public)


class FakeStore(BaseHTTPRequestHandler):
    """Counts computers per licence as the real store does, and signs their keys."""
    signer: Signer
    seats: dict[str, set[str]] = {}
    online = True

    def log_message(self, *a):
        pass

    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        if self.path == "/v1/activate":
            lic = read_key(body["key"], self.signer.public)
            on = self.seats.setdefault(lic.license_id, set())
            if body["machine"] not in on and len(on) >= lic.seats:
                return self._send(409, {"error": "every seat is in use", "code": "seats_full",
                                        "seats": lic.seats, "used": len(on)})
            on.add(body["machine"])
            bound = sign_key(activated_body(lic, body["machine"], f"A-{body['machine'][:4]}"),
                             self.signer.private, public_key=self.signer.public)
            return self._send(200, {"key": bound})
        if self.path == "/v1/deactivate":
            lic = read_key(body["key"], self.signer.public)
            on = self.seats.get(lic.license_id, set())
            if lic.machine not in on:
                return self._send(404, {"error": "not activated", "code": "not_activated"})
            on.discard(lic.machine)
            return self._send(200, {"used": len(on), "seats": lic.seats})
        if self.path == "/v1/trial":
            first = datetime(2026, 1, 1, tzinfo=timezone.utc)
            key = sign_key(licence_body(body["product"], "trial", machine=body["machine"], issued_at=first,
                                        days=7, license_id="T-1"),
                           self.signer.private, public_key=self.signer.public)
            return self._send(200, {"key": key})
        self._send(404, {"error": "no such page"})


@pytest.fixture()
def signer():
    return Signer()


@pytest.fixture()
def shop(signer):
    FakeStore.signer, FakeStore.seats = signer, {}
    server = HTTPServer(("127.0.0.1", 0), FakeStore)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


@pytest.fixture()
def keys(tmp_path):
    return KeyStore(tmp_path / "keys")


def test_a_key_to_be_activated_opens_nothing_by_itself(signer, keys):
    key = signer.bought()
    lic = read_key(key, signer.public)
    assert lic.needs_activation and lic.format == 3 and not lic.machine
    got = entitlement("legal", [lic], machine=HERE)
    assert not got.granted and "has not been activated on this computer" in got.reason
    with pytest.raises(NeedsActivation, match="must be activated first"):
        keys.add(key, signer.public)


def test_a_key_to_be_activated_names_no_computer(signer):
    with pytest.raises(InvalidKey, match="names no computer"):
        licence_body("legal", "pro", activate=True, machine=HERE)
    body = {**licence_body("legal", "pro", activate=True), "machine": HERE}
    with pytest.raises(InvalidKey, match="names no computer"):
        sign_key(body, signer.private, public_key=signer.public)


def test_activating_keeps_this_computers_own_key(signer, keys, shop):
    lic = act.activate(signer.bought(), keys, public_key=signer.public, machine=HERE, store=shop)
    assert (lic.license_id, lic.machine, lic.activation, lic.format) == ("L-1", HERE, "A-aaaa", 2)
    assert keys.entitlement("legal", signer.public, machine=HERE).granted
    assert not keys.entitlement("legal", signer.public, machine=THERE).granted  # copied elsewhere
    # asking again from the same computer uses no other seat
    act.activate(signer.bought(), keys, public_key=signer.public, machine=HERE, store=shop)
    assert FakeStore.seats["L-1"] == {HERE}


def test_every_seat_in_use_is_explained(signer, tmp_path, shop):
    one = KeyStore(tmp_path / "one")
    act.activate(signer.bought(), one, public_key=signer.public, machine=HERE, store=shop)
    with pytest.raises(ActivationError) as err:
        act.activate(signer.bought(), KeyStore(tmp_path / "two"), public_key=signer.public, machine=THERE,
                     store=shop)
    assert err.value.code == "seats_full"
    assert "already in use on 1 of its 1 computer" in str(err.value)
    assert f"{shop}/activations" in str(err.value) and "Deactivate this computer" in str(err.value)


def test_offline_the_buyer_is_told_how_to_activate_from_another_device(signer, keys):
    with pytest.raises(ActivationError) as err:
        act.activate(signer.bought(), keys, public_key=signer.public, machine=HERE,
                     store="http://127.0.0.1:9", timeout=2)
    assert err.value.code == "offline"
    assert "http://127.0.0.1:9/activate" in str(err.value) and activation_code(HERE) in str(err.value)
    assert activation_code(HERE) == " ".join(["aaaaaaaa"] * 8)


def test_a_key_already_for_one_computer_is_kept_as_it_is(signer, keys):
    key = sign_key(licence_body("legal", "pro", machine=HERE), signer.private, public_key=signer.public)
    got = act.activate(key, keys, public_key=signer.public, machine=HERE, store="http://127.0.0.1:9")
    assert got.machine == HERE


def test_deactivating_gives_the_seat_back(signer, tmp_path, shop):
    old, new = KeyStore(tmp_path / "old"), KeyStore(tmp_path / "new")
    act.activate(signer.bought(), old, public_key=signer.public, machine=HERE, store=shop)
    assert act.deactivate("legal", old, public_key=signer.public, store=shop)
    assert old.key_text("legal") is None and FakeStore.seats["L-1"] == set()
    got = act.activate(signer.bought(), new, public_key=signer.public, machine=THERE, store=shop)
    assert got.machine == THERE


def test_deactivating_offline_keeps_the_key_until_the_seat_is_freed(signer, keys, shop):
    act.activate(signer.bought(), keys, public_key=signer.public, machine=HERE, store=shop)
    with pytest.raises(ActivationError, match="could not be reached") as err:
        act.deactivate("legal", keys, public_key=signer.public, store="http://127.0.0.1:9", timeout=2)
    assert "/activations" in str(err.value) and keys.key_text("legal")


def test_a_released_activation_is_withdrawn_and_the_licence_is_not(signer, shop, keys):
    lic = act.activate(signer.bought(seats=2), keys, public_key=signer.public, machine=HERE, store=shop)
    bought = read_key(signer.bought(seats=2), signer.public)
    other = read_key(sign_key(activated_body(bought, THERE, "A-other"),
                              signer.private, public_key=signer.public), signer.public)
    revs = Revocations()
    released = sign_revocations(signer.private, serial=1, activations=["A-aaaa"])
    revs.add(read_revocations(released, signer.public))
    assert "activation has been released" in revs.why(lic) and revs.why(other) == ""
    assert not entitlement("legal", [lic], machine=HERE, revocations=revs).granted


def test_a_list_without_activations_reads_as_before(signer):
    from eli_sdk._encoding import b64url_decode

    token = sign_revocations(signer.private, serial=3, licences=["L-9"])
    body = json.loads(b64url_decode(token[len("ELIREV-"):].split(".")[0]))
    assert "activations" not in body  # what earlier SDKs signed and read, unchanged
    assert read_revocations(token, signer.public).activations == frozenset()


def test_the_trial_ends_when_this_computers_first_one_did(signer, keys, shop, tmp_path):
    trial = LocalTrial("legal", locations=[tmp_path / "t"], machine=HERE)
    assert anchor_trial(trial, keys, public_key=signer.public, store=shop).state == "available"
    trial.start()  # a fresh trial, as after its records were deleted
    status = anchor_trial(trial, keys, public_key=signer.public, store=shop)
    assert status.state == "ended" and "2026-01-08" in status.why  # the store's first trial ended then
    assert trial.status().state == "ended"  # and stays ended offline


def test_offline_the_trial_on_this_computer_stands(signer, keys, tmp_path):
    trial = LocalTrial("legal", locations=[tmp_path / "t"], machine=HERE)
    trial.start()
    assert anchor_trial(trial, keys, public_key=signer.public, store="http://127.0.0.1:9", timeout=1).active


def test_an_activation_is_for_one_computer(signer):
    lic = read_key(signer.bought(), signer.public)
    with pytest.raises(InvalidKey, match="64 hexadecimal"):
        activated_body(lic, "not-a-computer", "A-1")
    when = datetime.now(timezone.utc) - timedelta(minutes=1)
    body = activated_body(lic, HERE.upper(), "A-1", issued_at=when)
    assert body["machine"] == HERE and body["version"] == 2 and body["seats"] == 1
