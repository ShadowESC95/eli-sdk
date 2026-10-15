from __future__ import annotations

import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from eli_sdk._encoding import b64url_encode

HERE = Path(__file__).parent
ROOT = HERE.parent


@pytest.fixture(scope="session")
def vectors() -> dict:
    return json.loads((HERE / "vectors.json").read_text(encoding="utf-8"))


@pytest.fixture()
def vector_key_file(vectors, tmp_path) -> Path:
    path = tmp_path / "issuer.pub"
    path.write_text(vectors["public_key_pem"], encoding="utf-8")
    return path


class Issuer:
    """Signs test keys the way ELI's issuer does."""

    def __init__(self):
        self.private = Ed25519PrivateKey.generate()
        self.public_pem = self.private.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)

    def key(self, **fields) -> str:
        body = {"version": 1 if fields.get("product", "eli") == "eli" else 2, "license_id": "t",
                "tier": "pro", "seats": 1, "issued_at": "2026-10-15T00:00:00+00:00"}
        body.update(fields)
        raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
        return f"ELIV3-{b64url_encode(raw)}.{b64url_encode(self.private.sign(raw))}"


@pytest.fixture()
def issuer() -> Issuer:
    return Issuer()


@pytest.fixture(scope="session")
def examples() -> Path:
    return ROOT / "examples"
