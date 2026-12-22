# Walkthrough (for Chaman, read before any ParadeDB call)

## The idea in one paragraph
Most apps keep files in S3 and a pointer to them in Postgres. The two can drift: a request uploads the file and then fails, so the file is orphaned; or someone deletes a file that a row still points to. Here the file's record *is* a Postgres row (`storage.objects`), written in the caller's transaction. Postgres then gives you atomicity (file and row commit together), foreign keys (can't delete a file in use) and SQL over file metadata for free. The bytes themselves live in files named by their SHA-256.

## How a write works (`store.put`)
1. `SELECT pg_advisory_xact_lock_shared(K)`: a shared lock held until the transaction ends.
2. Stream the body to `blobs/tmp/<uuid>` in 1 MiB chunks, hashing as it goes, enforcing `max_size`, then `fsync`.
3. `os.replace` it to `blobs/<first two hex>/<sha256>`. Atomic rename; if the same content already exists it's replaced with identical bytes.
4. Upsert the row: `INSERT ... ON CONFLICT (bucket_id, key) DO UPDATE`. Overwriting a key keeps the same object id, so foreign keys keep pointing at "the receipt for invoice 1".

## How GC works (`store.gc`)
`gc()` takes `pg_advisory_lock(K)` exclusively. It can only get it when no transaction holds the shared lock, meaning no upload is between "bytes written" and "row committed". So the set of SHA-256 values it reads from `storage.objects` is exact, and any blob not in it is garbage. That removes the usual "wait 24 hours before deleting" grace period and its clock assumptions. Temp files left at that moment can only come from a crashed process, so they're removed too.

## Design choices you should be able to defend
- **Row is the truth, bytes are a cache of content.** Content addressing makes writes idempotent and dedupes identical files.
- **Delete is just `DELETE` of the row.** The blob goes at the next GC. That keeps delete transactional too.
- **Keyset pagination** (`key > after ORDER BY key COLLATE "C"`) instead of OFFSET, and both sides use the same collation so pages never skip or repeat.
- **Prefix match with `left(key, length(prefix)) = prefix`**, not `LIKE`, so `%` and `_` in keys aren't wildcards (there's a test).
- **Signed URLs** are HMAC-SHA256 over bucket, key and expiry, compared with `hmac.compare_digest`.

## Questions an interviewer might ask
1. *What if the process crashes after writing the blob but before commit?* The transaction aborts, the advisory lock is released, and the next `gc()` deletes the unreferenced blob and any temp file.
2. *Why advisory locks and not a grace period?* A grace period depends on clocks and guesses about how long uploads take. The lock makes GC wait for exactly the uploads that are in flight. Cost: uploads pause while GC runs; for a big store I'd sweep in batches (per SHA prefix) and release the lock between batches.
3. *How would this work with S3 instead of local disk?* Same protocol: PUT to a temp key, then copy to `sha256/<hash>` (or write directly to the content key, since it's idempotent). GC lists by prefix. The lock logic doesn't change.
4. *Why does overwriting keep the same id?* Because apps reference "the object at this key". If you want immutable versions, add a `versions` table keyed by (object_id, sha256) and point rows at a version.
5. *How would ParadeDB's search fit?* Object keys, content type and `metadata` are columns, so a BM25 index from `pg_search` could cover them, and extracted text could live in another column. I haven't tested that here.

## Ways to extend it
- Multipart uploads (parts as rows, final commit concatenates).
- Byte-range GETs and `Content-Disposition`.
- Row-level security on `storage.objects` so per-tenant access uses Postgres roles instead of one bearer secret.
