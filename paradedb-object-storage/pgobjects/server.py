"""A small HTTP front end for ObjectStore (standard library only).

  PUT    /o/<bucket>/<key>           upload (Authorization: Bearer <secret>)
  GET    /o/<bucket>/<key>           download (bearer, or ?exp=&sig= from /sign)
  HEAD   /o/<bucket>/<key>           size, type, ETag
  DELETE /o/<bucket>/<key>           delete (bearer)
  GET    /o/<bucket>?prefix=&after=&limit=   list, JSON (bearer)
  POST   /sign/<bucket>/<key>?expires_in=300 signed GET URL, JSON (bearer)

Run:  python -m pgobjects.server --db "$DATABASE_URL" --blobs ./blobs --port 8080
The secret is read from PGOBJECTS_SECRET.
"""
from __future__ import annotations

import argparse
import hmac
import json
import os
import shutil
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

import psycopg

from .store import BadRequest, NotFound, ObjectStore


def make_handler(store: ObjectStore):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):  # keep test output quiet
            pass

        # ----- helpers -----
        def _parts(self):
            u = urlsplit(self.path)
            q = {k: v[-1] for k, v in parse_qs(u.query).items()}
            segs = u.path.split("/", 3)  # '', 'o', bucket, key
            route = segs[1] if len(segs) > 1 else ""
            bucket = unquote(segs[2]) if len(segs) > 2 else ""
            key = unquote(segs[3]) if len(segs) > 3 else ""
            return route, bucket, key, q

        def _authed(self) -> bool:
            h = self.headers.get("Authorization", "")
            return h.startswith("Bearer ") and hmac.compare_digest(
                h[7:].encode(), store.secret
            )

        def _send(self, code, body=b"", ctype="application/json", extra=None):
            if isinstance(body, (dict, list)):
                body = json.dumps(body, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _err(self, code, msg):
            self._send(code, {"error": msg})

        def _dispatch(self, fn):
            try:
                fn()
            except NotFound as e:
                self._err(404, "not found: %s" % e)
            except BadRequest as e:
                self._err(400, str(e))
            except psycopg.errors.ForeignKeyViolation:
                self._err(409, "object is still referenced by another table")

        # ----- verbs -----
        def do_PUT(self):
            def run():
                route, bucket, key, _ = self._parts()
                if route != "o" or not bucket or not key:
                    return self._err(404, "use /o/<bucket>/<key>")
                if not self._authed():
                    return self._err(401, "missing or wrong bearer token")
                n = self.headers.get("Content-Length")
                if n is None:
                    return self._err(411, "Content-Length required")
                md = {}
                if self.headers.get("X-Meta"):
                    try:
                        md = json.loads(self.headers["X-Meta"])
                    except ValueError:
                        return self._err(400, "X-Meta must be JSON")
                info = store.put(
                    bucket, key, self.rfile, length=int(n),
                    content_type=self.headers.get("Content-Type", "application/octet-stream"),
                    metadata=md,
                )
                self._send(201, {"id": str(info.id), "key": info.key, "size": info.size,
                                 "sha256": info.sha256}, extra={"ETag": info.etag})
            self._dispatch(run)

        def do_GET(self):
            def run():
                route, bucket, key, q = self._parts()
                if route == "o" and bucket and not key:
                    if not self._authed():
                        return self._err(401, "missing or wrong bearer token")
                    items = store.list(bucket, q.get("prefix", ""), q.get("after", ""),
                                       int(q.get("limit", "100")))
                    return self._send(200, {"objects": [
                        {"key": i.key, "size": i.size, "sha256": i.sha256,
                         "content_type": i.content_type, "updated_at": i.updated_at}
                        for i in items
                    ], "next_after": items[-1].key if items else None})
                if route != "o" or not key:
                    return self._err(404, "use /o/<bucket>/<key>")
                if not self._authed():
                    try:
                        ok = store.verify(bucket, key, int(q.get("exp", "0")), q.get("sig", ""))
                    except ValueError:
                        ok = False
                    if not ok:
                        return self._err(403, "signature missing, wrong or expired")
                info, f = store.open(bucket, key)
                with f:
                    hdrs = {"ETag": info.etag}
                    if self.headers.get("If-None-Match") == info.etag:
                        self.send_response(304)
                        self.send_header("ETag", info.etag)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", info.content_type)
                    self.send_header("Content-Length", str(info.size))
                    for k, v in hdrs.items():
                        self.send_header(k, v)
                    self.end_headers()
                    if self.command != "HEAD":
                        shutil.copyfileobj(f, self.wfile)
            self._dispatch(run)

        do_HEAD = do_GET

        def do_DELETE(self):
            def run():
                route, bucket, key, _ = self._parts()
                if route != "o" or not key:
                    return self._err(404, "use /o/<bucket>/<key>")
                if not self._authed():
                    return self._err(401, "missing or wrong bearer token")
                store.delete(bucket, key)
                self._send(204, b"")
            self._dispatch(run)

        def do_POST(self):
            def run():
                route, bucket, key, q = self._parts()
                if route != "sign" or not key:
                    return self._err(404, "use /sign/<bucket>/<key>")
                if not self._authed():
                    return self._err(401, "missing or wrong bearer token")
                store.head(bucket, key)  # 404 for unknown objects
                exp, sig = store.sign(bucket, key, int(q.get("expires_in", "300")))
                url = "/o/%s/%s?exp=%d&sig=%s" % (quote(bucket), quote(key), exp, sig)
                self._send(200, {"url": url, "expires_at": exp})
            self._dispatch(run)

    return Handler


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.environ.get("DATABASE_URL"))
    ap.add_argument("--blobs", default="./blobs")
    ap.add_argument("--port", type=int, default=8080)
    a = ap.parse_args()
    secret = os.environ.get("PGOBJECTS_SECRET", "").encode()
    store = ObjectStore(a.db, a.blobs, secret)
    store.install()
    print("listening on http://127.0.0.1:%d" % a.port)
    ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(store)).serve_forever()


if __name__ == "__main__":
    main()
