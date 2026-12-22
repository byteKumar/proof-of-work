"""Files that live and die with the rows that use them.

  DATABASE_URL=... python examples/invoices_demo.py

Creates a throwaway database, then shows four things a separate bucket
(S3 next to Postgres) can't give you without extra code.
"""
import os
import sys
import tempfile
import uuid

import psycopg

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from pgobjects import ObjectStore  # noqa: E402

base = os.environ["DATABASE_URL"]
db = "pgobjects_demo_" + uuid.uuid4().hex[:6]
with psycopg.connect(base, autocommit=True) as c:
    c.execute('CREATE DATABASE "%s"' % db)
url = psycopg.conninfo.make_conninfo(base, dbname=db)

try:
    store = ObjectStore(url, tempfile.mkdtemp(prefix="blobs-"), b"demo-secret")
    store.install()
    store.create_bucket("receipts")
    with psycopg.connect(url) as conn:
        conn.execute("CREATE TABLE invoices (id int PRIMARY KEY, total numeric, "
                     "receipt uuid NOT NULL REFERENCES storage.objects(id))")
        conn.commit()

        print("1. Upload a receipt and insert the invoice in ONE transaction")
        info = store.put("receipts", "2026/inv-1.pdf", b"%PDF-1.7 receipt", conn=conn,
                         content_type="application/pdf", metadata={"vendor": "Acme"})
        conn.execute("INSERT INTO invoices VALUES (1, 42.00, %s)", (info.id,))
        conn.commit()
        print("   committed object", info.id, "size", info.size)

        print("2. A failed request rolls back the file too")
        store.put("receipts", "2026/inv-2.pdf", b"%PDF-1.7 other", conn=conn)
        try:
            conn.execute("INSERT INTO invoices VALUES (1, 10, gen_random_uuid())")  # dup id
        except psycopg.errors.UniqueViolation:
            conn.rollback()
        print("   rows for inv-2.pdf:", len(store.list("receipts", prefix="2026/inv-2")))
        print("   orphan bytes removed by gc:", len(store.gc()))

        print("3. Postgres refuses to delete a file an invoice still needs")
        try:
            store.delete("receipts", "2026/inv-1.pdf")
        except psycopg.errors.ForeignKeyViolation:
            print("   ForeignKeyViolation: delete blocked")

        print("4. Files are just rows, so you can JOIN and filter them")
        rows = conn.execute(
            "SELECT i.id, i.total, o.key, o.size, o.metadata->>'vendor' "
            "FROM invoices i JOIN storage.objects o ON o.id = i.receipt").fetchall()
        for r in rows:
            print("  ", r)
finally:
    with psycopg.connect(base, autocommit=True) as c:
        c.execute('DROP DATABASE "%s" WITH (FORCE)' % db)
