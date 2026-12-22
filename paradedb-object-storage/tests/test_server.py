import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from pgobjects.server import make_handler


@pytest.fixture()
def base(store):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(store))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield "http://127.0.0.1:%d" % srv.server_port
    srv.shutdown()


def call(method, url, data=None, auth=True, headers=None):
    h = dict(headers or {})
    if auth:
        h["Authorization"] = "Bearer test-secret"
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def test_http_lifecycle(base):
    code, hdrs, body = call("PUT", base + "/o/receipts/docs/hello%20world.txt", b"hi there",
                            headers={"Content-Type": "text/plain", "X-Meta": '{"lang": "en"}'})
    assert code == 201 and json.loads(body)["size"] == 8
    etag = hdrs["ETag"]

    code, hdrs, body = call("GET", base + "/o/receipts/docs/hello%20world.txt")
    assert (code, body, hdrs["Content-Type"]) == (200, b"hi there", "text/plain")

    code, _, _ = call("GET", base + "/o/receipts/docs/hello%20world.txt",
                      headers={"If-None-Match": etag})
    assert code == 304

    code, hdrs, body = call("HEAD", base + "/o/receipts/docs/hello%20world.txt")
    assert code == 200 and hdrs["Content-Length"] == "8" and body == b""

    code, _, body = call("GET", base + "/o/receipts?prefix=docs/")
    assert [o["key"] for o in json.loads(body)["objects"]] == ["docs/hello world.txt"]

    code, _, _ = call("DELETE", base + "/o/receipts/docs/hello%20world.txt")
    assert code == 204
    code, _, _ = call("GET", base + "/o/receipts/docs/hello%20world.txt")
    assert code == 404


def test_auth_and_signed_get(base):
    assert call("PUT", base + "/o/receipts/k", b"x", auth=False)[0] == 401
    assert call("PUT", base + "/o/receipts/k", b"secret bytes")[0] == 201
    assert call("GET", base + "/o/receipts/k", auth=False)[0] == 403

    code, _, body = call("POST", base + "/sign/receipts/k?expires_in=60", b"")
    url = json.loads(body)["url"]
    code, _, body = call("GET", base + url, auth=False)
    assert (code, body) == (200, b"secret bytes")

    tampered = url.replace("/k?", "/k2?")
    assert call("GET", base + tampered, auth=False)[0] == 403
    assert call("POST", base + "/sign/receipts/missing", b"")[0] == 404


def test_delete_blocked_by_foreign_key_returns_409(base, store):
    import psycopg
    info = store.put("receipts", "inv.pdf", b"pdf")
    with psycopg.connect(store.conninfo) as c:
        c.execute("CREATE TABLE invoices (receipt uuid REFERENCES storage.objects(id))")
        c.execute("INSERT INTO invoices VALUES (%s)", (info.id,))
    assert call("DELETE", base + "/o/receipts/inv.pdf")[0] == 409
