# Object storage that commits with your rows (a ParadeDB "coming soon" prototype)

ParadeDB's home page lists **Object Storage** as *Coming Soon* for ParadeDB Cloud: "Keep the files your app depends on alongside its data" (checked on paradedb.com, December 22, 2026). This folder is my small, working take on what that could mean when the files really sit next to the data: the file's record is a Postgres row, so it is written in the same transaction as the application rows that use it.

I'm not affiliated with ParadeDB. Nothing here uses their code, their service or an account: it's plain Python and stock PostgreSQL 16.

## What it does

- **One transaction for the file and the row.** `store.put(..., conn=conn)` writes the object row on the caller's connection. If the request fails and rolls back, the object row is gone too, and the bytes are cleaned up by `gc()`.
- **Foreign keys to files.** An app table can say `receipt uuid REFERENCES storage.objects(id)`. Postgres then refuses to delete a file an invoice still needs (HTTP 409 in the server).
- **Files are queryable rows.** Key, size, SHA-256, content type and a `jsonb` metadata column can be joined and filtered with SQL.
- **Content-addressed bytes.** Blobs are stored once per SHA-256 under `blobs/<aa>/<sha256>`, written to a temp file, fsynced, then renamed into place.
- **Garbage collection without a grace period.** Every `put` holds a shared advisory lock until its transaction ends; `gc()` takes the same lock exclusively, so it waits for in-flight uploads, then deletes only blobs no committed row references.
- **A small HTTP API** (standard library only): `PUT/GET/HEAD/DELETE /o/<bucket>/<key>`, prefix listing with keyset pagination, `ETag`/`If-None-Match`, and HMAC-signed, expiring GET URLs from `POST /sign/<bucket>/<key>`.

## Run it

You need Python 3.10+ and a Postgres 13+ you can `CREATE DATABASE` on. Docker is the quickest:

```bash
docker run -d --name pg -e POSTGRES_PASSWORD=pw -p 5432:5432 postgres:16
export DATABASE_URL="postgresql://postgres:pw@localhost:5432/postgres"

python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
pytest -q                          # 13 tests, each in a fresh throwaway database
python examples/invoices_demo.py   # the four points above, printed step by step
```

HTTP server:

```bash
export PGOBJECTS_SECRET=change-me
python -m pgobjects.server --db "$DATABASE_URL" --blobs ./blobs --port 8080
curl -X PUT -H "Authorization: Bearer change-me" -H "Content-Type: text/plain" \
     --data-binary "hello" http://127.0.0.1:8080/o/receipts/hello.txt   # bucket must exist
```

Create the tables and a bucket first (the server also creates the tables on start):

```bash
python -c "from pgobjects import ObjectStore as S; s=S('$DATABASE_URL','./blobs',b'x'); s.install(); s.create_bucket('receipts')"
```

## What was verified (December 22, 2026)

- `pytest -q`: 13 passed on PostgreSQL 16.16 (Ubuntu), Python 3.13, from a fresh clone with the commands above.
- Covered: round trip and SHA-256, overwrite keeps the object id and GC removes the old bytes, identical content stored once, rollback leaves no row and GC removes the bytes, foreign key blocks delete, prefix listing where `%` is literal, keyset pagination, GC blocking while an upload transaction is open, size limit, signed URL expiry and tampering, and the HTTP lifecycle (201, 200, 304, HEAD, list, 204, 404, 401, 403, 409).
- `examples/invoices_demo.py` output is in `examples/demo-output.txt`.

## Limits (honest list)

- Blobs are on local disk. A real version would put them in S3 or similar behind the same interface; the locking and GC logic would stay the same.
- No multipart upload, byte ranges or per-bucket permissions. The bearer token is a single shared secret.
- `gc()` holds an exclusive lock while it scans, so uploads pause during a sweep. Fine at this size; a large store would sweep in batches.
- Not tested with ParadeDB's `pg_search` extension. The obvious next step there is a BM25 index over object keys and metadata, but I haven't measured anything with it.

Built by Chaman Kumar with AI-assisted tooling. See [WALKTHROUGH.md](WALKTHROUGH.md) for how it works.

## About me

I'm finishing an MS in Computer Science at Northeastern (December 2026). Last summer I was an SDE intern on Amazon Redshift, where I built a predicate layer on PostgreSQL's analyzer and executor. [GitHub](https://github.com/byteKumar) · [LinkedIn](https://www.linkedin.com/in/chamankumar5)
