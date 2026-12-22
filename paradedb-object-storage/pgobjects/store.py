"""Postgres-backed object storage.

Rows in storage.objects are the source of truth. Bytes live in
content-addressed blob files (one file per distinct SHA-256). Because the
row is written in the caller's transaction, an object and the application
rows that point to it commit or roll back together.

Blob lifecycle:
  * put() takes a SHARED advisory lock for the rest of its transaction,
    writes the bytes to a temp file, fsyncs, renames it to blobs/<aa>/<sha256>,
    then upserts the row.
  * gc() takes the same advisory lock EXCLUSIVELY, so it waits until every
    in-flight put has committed or rolled back. It then deletes blob files
    that no committed row references. No grace period or clock is involved.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import os
import re
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from importlib import resources
from typing import BinaryIO, Iterator, Optional, Union

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

# Arbitrary constant shared by put() and gc(): "blob directory lock".
GC_LOCK_KEY = 0x70676F62  # "pgob"
CHUNK = 1024 * 1024
BUCKET_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")


class NotFound(Exception):
    pass


class BadRequest(Exception):
    pass


@dataclass(frozen=True)
class ObjectInfo:
    id: uuid.UUID
    bucket: str
    key: str
    size: int
    sha256: str
    content_type: str
    metadata: dict
    created_at: object
    updated_at: object

    @property
    def etag(self) -> str:
        return '"%s"' % self.sha256


_COLUMNS = (
    "o.id, b.name AS bucket, o.key, o.size, o.sha256, o.content_type, "
    "o.metadata, o.created_at, o.updated_at"
)


class ObjectStore:
    def __init__(self, conninfo: str, blob_dir: str, secret: bytes, max_size: int = 100 * CHUNK):
        if not secret:
            raise ValueError("secret must not be empty")
        self.conninfo = conninfo
        self.blob_dir = os.path.abspath(blob_dir)
        self.secret = secret
        self.max_size = max_size
        os.makedirs(os.path.join(self.blob_dir, "tmp"), exist_ok=True)

    # ---------- connections ----------
    @contextmanager
    def _conn(self, conn: Optional[psycopg.Connection]) -> Iterator[psycopg.Connection]:
        """Use the caller's connection (and its open transaction) if given,
        otherwise open one and commit on success."""
        if conn is not None:
            yield conn
            return
        with psycopg.connect(self.conninfo) as own:
            yield own  # psycopg commits on clean exit, rolls back on error

    def install(self) -> None:
        sql = resources.files("pgobjects").joinpath("schema.sql").read_text()
        with self._conn(None) as c:
            c.execute(sql)

    # ---------- buckets ----------
    def create_bucket(self, name: str, conn: Optional[psycopg.Connection] = None) -> None:
        if not BUCKET_RE.match(name):
            raise BadRequest("invalid bucket name: %r" % name)
        with self._conn(conn) as c:
            c.execute(
                "INSERT INTO storage.buckets (name) VALUES (%s) ON CONFLICT (name) DO NOTHING",
                (name,),
            )

    # ---------- blobs ----------
    def blob_path(self, sha256: str) -> str:
        return os.path.join(self.blob_dir, sha256[:2], sha256)

    def _write_blob(self, data: Union[bytes, BinaryIO], length: Optional[int]) -> tuple[str, int]:
        stream = io.BytesIO(data) if isinstance(data, (bytes, bytearray)) else data
        tmp = os.path.join(self.blob_dir, "tmp", uuid.uuid4().hex)
        h = hashlib.sha256()
        size = 0
        try:
            with open(tmp, "wb") as f:
                while True:
                    want = CHUNK if length is None else min(CHUNK, length - size)
                    if want <= 0:
                        break
                    chunk = stream.read(want)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > self.max_size:
                        raise BadRequest("object larger than max_size (%d bytes)" % self.max_size)
                    h.update(chunk)
                    f.write(chunk)
                f.flush()
                os.fsync(f.fileno())
            if length is not None and size != length:
                raise BadRequest("body ended after %d of %d bytes" % (size, length))
            sha = h.hexdigest()
            final = self.blob_path(sha)
            os.makedirs(os.path.dirname(final), exist_ok=True)
            # Atomic. If identical content already exists this replaces it
            # with an identical file, which is harmless.
            os.replace(tmp, final)
            return sha, size
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    # ---------- objects ----------
    def put(
        self,
        bucket: str,
        key: str,
        data: Union[bytes, BinaryIO],
        content_type: str = "application/octet-stream",
        metadata: Optional[dict] = None,
        conn: Optional[psycopg.Connection] = None,
        length: Optional[int] = None,
    ) -> ObjectInfo:
        if not key or len(key) > 1024:
            raise BadRequest("key must be 1 to 1024 characters")
        with self._conn(conn) as c:
            # Held until this transaction ends, so gc() cannot run between
            # writing the blob and committing the row that points to it.
            c.execute("SELECT pg_advisory_xact_lock_shared(%s)", (GC_LOCK_KEY,))
            sha, size = self._write_blob(data, length)
            with c.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    WITH b AS (SELECT id, name FROM storage.buckets WHERE name = %(bucket)s),
                    up AS (
                      INSERT INTO storage.objects AS o
                             (bucket_id, key, size, sha256, content_type, metadata)
                      SELECT b.id, %(key)s, %(size)s, %(sha)s, %(ct)s, %(md)s FROM b
                      ON CONFLICT (bucket_id, key) DO UPDATE
                        SET size = EXCLUDED.size, sha256 = EXCLUDED.sha256,
                            content_type = EXCLUDED.content_type,
                            metadata = EXCLUDED.metadata, updated_at = now()
                      RETURNING o.*
                    )
                    SELECT up.id, b.name AS bucket, up.key, up.size, up.sha256,
                           up.content_type, up.metadata, up.created_at, up.updated_at
                    FROM up JOIN b ON b.id = up.bucket_id
                    """,
                    {
                        "bucket": bucket, "key": key, "size": size, "sha": sha,
                        "ct": content_type, "md": Jsonb(metadata or {}),
                    },
                )
                row = cur.fetchone()
            if row is None:
                raise NotFound("no such bucket: %s" % bucket)
            return ObjectInfo(**row)

    def head(self, bucket: str, key: str, conn: Optional[psycopg.Connection] = None) -> ObjectInfo:
        with self._conn(conn) as c, c.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT " + _COLUMNS + " FROM storage.objects o JOIN storage.buckets b "
                "ON b.id = o.bucket_id WHERE b.name = %s AND o.key = %s",
                (bucket, key),
            )
            row = cur.fetchone()
        if row is None:
            raise NotFound("%s/%s" % (bucket, key))
        return ObjectInfo(**row)

    def open(self, bucket: str, key: str, conn: Optional[psycopg.Connection] = None) -> tuple[ObjectInfo, BinaryIO]:
        info = self.head(bucket, key, conn)
        return info, open(self.blob_path(info.sha256), "rb")

    def get(self, bucket: str, key: str, conn: Optional[psycopg.Connection] = None) -> bytes:
        info, f = self.open(bucket, key, conn)
        with f:
            return f.read()

    def delete(self, bucket: str, key: str, conn: Optional[psycopg.Connection] = None) -> None:
        """Deletes the row. The blob is removed by gc() once nothing uses it.
        If an application table has a foreign key to this object, Postgres
        refuses the delete (ForeignKeyViolation), which is the point."""
        with self._conn(conn) as c:
            cur = c.execute(
                "DELETE FROM storage.objects o USING storage.buckets b "
                "WHERE b.id = o.bucket_id AND b.name = %s AND o.key = %s",
                (bucket, key),
            )
            if cur.rowcount == 0:
                raise NotFound("%s/%s" % (bucket, key))

    def list(self, bucket: str, prefix: str = "", after: str = "", limit: int = 100,
             conn: Optional[psycopg.Connection] = None) -> list[ObjectInfo]:
        """Keyset pagination: pass the last key you saw as `after`."""
        limit = max(1, min(int(limit), 1000))
        # Prefix match without LIKE, so % and _ in keys are not wildcards.
        with self._conn(conn) as c, c.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT " + _COLUMNS + " FROM storage.objects o JOIN storage.buckets b "
                "ON b.id = o.bucket_id WHERE b.name = %s "
                "AND left(o.key, length(%s)) = %s AND o.key COLLATE \"C\" > %s "
                "ORDER BY o.key COLLATE \"C\" LIMIT %s",
                (bucket, prefix, prefix, after, limit),
            )
            return [ObjectInfo(**r) for r in cur.fetchall()]

    # ---------- garbage collection ----------
    def gc(self) -> list[str]:
        """Delete blob files no committed row references. Returns removed SHAs."""
        removed = []
        with psycopg.connect(self.conninfo, autocommit=True) as c:
            c.execute("SELECT pg_advisory_lock(%s)", (GC_LOCK_KEY,))
            try:
                live = {r[0] for r in c.execute("SELECT DISTINCT sha256 FROM storage.objects")}
                for sub in sorted(os.listdir(self.blob_dir)):
                    d = os.path.join(self.blob_dir, sub)
                    if sub == "tmp" or not os.path.isdir(d):
                        continue
                    for name in os.listdir(d):
                        if name not in live:
                            os.remove(os.path.join(d, name))
                            removed.append(name)
                    if not os.listdir(d):
                        os.rmdir(d)
                # With the exclusive lock held no put is writing, so any
                # temp file left behind is from a crashed process.
                tmpd = os.path.join(self.blob_dir, "tmp")
                for name in os.listdir(tmpd):
                    os.remove(os.path.join(tmpd, name))
            finally:
                c.execute("SELECT pg_advisory_unlock(%s)", (GC_LOCK_KEY,))
        return removed

    # ---------- signed URLs ----------
    def _sig(self, bucket: str, key: str, exp: int) -> str:
        msg = ("%s\n%s\n%d" % (bucket, key, exp)).encode()
        digest = hmac.new(self.secret, msg, hashlib.sha256).digest()
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()

    def sign(self, bucket: str, key: str, expires_in: int = 300, now: Optional[float] = None) -> tuple[int, str]:
        exp = int((now if now is not None else time.time()) + expires_in)
        return exp, self._sig(bucket, key, exp)

    def verify(self, bucket: str, key: str, exp: int, sig: str, now: Optional[float] = None) -> bool:
        if (now if now is not None else time.time()) > exp:
            return False
        return hmac.compare_digest(self._sig(bucket, key, exp), sig)
