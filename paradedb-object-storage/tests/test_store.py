import hashlib
import threading
import time

import psycopg
import pytest

from pgobjects import BadRequest, NotFound
from conftest import blob_files


def test_put_get_roundtrip(store):
    data = b"hello, postgres" * 1000
    info = store.put("receipts", "2026/12/a.txt", data, content_type="text/plain",
                     metadata={"customer": "acme"})
    assert info.size == len(data)
    assert info.sha256 == hashlib.sha256(data).hexdigest()
    assert store.get("receipts", "2026/12/a.txt") == data
    head = store.head("receipts", "2026/12/a.txt")
    assert head.content_type == "text/plain" and head.metadata == {"customer": "acme"}


def test_unknown_bucket_and_key(store):
    with pytest.raises(NotFound):
        store.put("nope", "k", b"x")
    with pytest.raises(NotFound):
        store.head("receipts", "missing")
    with pytest.raises(BadRequest):
        store.create_bucket("Bad_Name")


def test_overwrite_keeps_id_and_gc_removes_old_bytes(store):
    first = store.put("receipts", "k", b"v1")
    second = store.put("receipts", "k", b"v2")
    assert first.id == second.id
    assert store.get("receipts", "k") == b"v2"
    removed = store.gc()
    assert removed == [hashlib.sha256(b"v1").hexdigest()]
    assert blob_files(store) == [hashlib.sha256(b"v2").hexdigest()]


def test_identical_content_is_stored_once(store):
    store.put("receipts", "a", b"same bytes")
    store.put("receipts", "b", b"same bytes")
    assert len(blob_files(store)) == 1
    store.delete("receipts", "a")
    assert store.gc() == []  # still used by "b"
    store.delete("receipts", "b")
    assert len(store.gc()) == 1
    assert blob_files(store) == []


def test_rolled_back_put_leaves_no_row_and_gc_cleans_bytes(store):
    with psycopg.connect(store.conninfo) as conn:
        store.put("receipts", "draft.pdf", b"never committed", conn=conn)
        conn.rollback()
    with pytest.raises(NotFound):
        store.head("receipts", "draft.pdf")
    assert len(blob_files(store)) == 1
    store.gc()
    assert blob_files(store) == []


def test_object_and_app_row_commit_together_and_fk_blocks_delete(store):
    with psycopg.connect(store.conninfo) as conn:
        conn.execute("CREATE TABLE invoices (id int PRIMARY KEY, receipt uuid "
                     "NOT NULL REFERENCES storage.objects(id))")
        conn.commit()
        info = store.put("receipts", "inv-1.pdf", b"%PDF-1.7 ...", conn=conn)
        conn.execute("INSERT INTO invoices VALUES (1, %s)", (info.id,))
        conn.commit()
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        store.delete("receipts", "inv-1.pdf")
    assert store.get("receipts", "inv-1.pdf") == b"%PDF-1.7 ..."
    with psycopg.connect(store.conninfo) as conn:
        row = conn.execute("SELECT o.key, o.size FROM invoices i JOIN storage.objects o "
                           "ON o.id = i.receipt").fetchone()
    assert row == ("inv-1.pdf", 12)


def test_list_prefix_and_keyset_pagination(store):
    for k in ["a/1", "a/2", "a/3", "a%x", "b/1"]:
        store.put("receipts", k, k.encode())
    page1 = store.list("receipts", prefix="a/", limit=2)
    assert [i.key for i in page1] == ["a/1", "a/2"]
    page2 = store.list("receipts", prefix="a/", after=page1[-1].key, limit=2)
    assert [i.key for i in page2] == ["a/3"]
    # % is a literal character in a prefix, not a wildcard
    assert [i.key for i in store.list("receipts", prefix="a%")] == ["a%x"]


def test_gc_waits_for_an_open_put_transaction(store):
    conn = psycopg.connect(store.conninfo)
    store.put("receipts", "slow.bin", b"in flight", conn=conn)  # not committed yet
    result = {}
    t = threading.Thread(target=lambda: result.setdefault("removed", store.gc()))
    t.start()
    time.sleep(0.5)
    assert t.is_alive(), "gc must block while a put transaction is open"
    conn.commit()
    conn.close()
    t.join(5)
    assert result["removed"] == []
    assert store.get("receipts", "slow.bin") == b"in flight"


def test_size_limit(store):
    store.max_size = 10
    with pytest.raises(BadRequest):
        store.put("receipts", "big", b"x" * 11)
    store.gc()
    assert blob_files(store) == []


def test_signed_urls(store):
    exp, sig = store.sign("receipts", "k", expires_in=60, now=1000)
    assert store.verify("receipts", "k", exp, sig, now=1030)
    assert not store.verify("receipts", "k", exp, sig, now=1061)       # expired
    assert not store.verify("receipts", "other", exp, sig, now=1030)   # other key
    assert not store.verify("receipts", "k", exp + 1, sig, now=1030)   # edited expiry
