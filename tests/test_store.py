"""The store client, against a store on this machine."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from eli_sdk import store


class _Store(BaseHTTPRequestHandler):
    paid: set[str] = set()

    def log_message(self, *a):  # quiet
        pass

    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/v1/claim/"):
            claim = self.path.rsplit("/", 1)[1]
            if claim in self.paid:
                return self._send(200, {"status": "ready", "keys": ["ELIV3-a.b"]})
            return self._send(200, {"status": "pending"})
        if self.path == "/v1/revocations":
            return self._send(200, {"lists": ["ELIREV-x.y"]})
        self._send(404, {"error": "no such page"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length))
        if body.get("product") == "nope":
            return self._send(400, {"error": "unknown product"})
        self._send(200, {"key": f"ELIV3-trial-{body['machine'][:4]}.sig"})


@pytest.fixture()
def local_store():
    server = HTTPServer(("127.0.0.1", 0), _Store)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def test_a_purchase_is_collected_once_it_is_paid(local_store):
    claim = store.new_claim()
    url = store.buy_url("legal-pro", claim, store=local_store, email="a@b.ie")
    assert url.startswith(f"{local_store}/buy/legal-pro?claim={claim}") and "email=a%40b.ie" in url
    assert store.collect(claim, store=local_store) == []
    _Store.paid.add(claim)
    assert store.collect(claim, store=local_store) == ["ELIV3-a.b"]


def test_the_shop_page_carries_the_claim(local_store):
    assert store.shop_url("legal", "abc", store=local_store) == f"{local_store}/?product=legal&claim=abc"
    assert store.shop_url(store=local_store) == f"{local_store}/"


def test_trial_keys_revocations_and_refusals(local_store):
    assert store.request_trial_key("legal", "abcd" * 16, store=local_store) == "ELIV3-trial-abcd.sig"
    assert store.fetch_revocations(store=local_store) == ["ELIREV-x.y"]
    with pytest.raises(store.StoreError, match="unknown product"):
        store.request_trial_key("nope", "x", store=local_store)


def test_only_https_leaves_this_machine():
    with pytest.raises(store.StoreError, match="HTTPS"):
        store.buy_url("legal-pro", store="http://licences.example.com")
    with pytest.raises(store.StoreError, match="could not be reached"):
        store.collect("x", store="https://127.0.0.1:1", timeout=1)
