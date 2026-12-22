import os
import uuid

import psycopg
import pytest

from pgobjects import ObjectStore


@pytest.fixture()
def dburl():
    """A fresh, empty database per test, created from DATABASE_URL."""
    base = os.environ.get("DATABASE_URL")
    if not base:
        pytest.skip("set DATABASE_URL to a Postgres you can CREATE DATABASE on")
    name = "pgobjects_test_" + uuid.uuid4().hex[:8]
    with psycopg.connect(base, autocommit=True) as c:
        c.execute('CREATE DATABASE "%s"' % name)
    url = psycopg.conninfo.make_conninfo(base, dbname=name)
    yield url
    with psycopg.connect(base, autocommit=True) as c:
        c.execute('DROP DATABASE "%s" WITH (FORCE)' % name)


@pytest.fixture()
def store(dburl, tmp_path):
    s = ObjectStore(dburl, str(tmp_path / "blobs"), b"test-secret")
    s.install()
    s.create_bucket("receipts")
    return s


def blob_files(store):
    out = []
    for root, _, files in os.walk(store.blob_dir):
        if os.path.basename(root) != "tmp":
            out += files
    return sorted(out)
