# Walkthrough (for Chaman, read before any call with Airbyte)

## What it is, in one breath
A declarative (low-code) Airbyte source in one YAML file. Three streams, one per public job-board API (Greenhouse, Lever, Ashby). The user lists board names per ATS; each board becomes a partition; records pass through with eight extra columns that are the same across all three ATSs.

## How a sync runs
1. The CDK reads `manifest.yaml` and builds three `DeclarativeStream`s.
2. For each stream, `ListPartitionRouter` turns the config list (e.g. `greenhouse_boards: ["databricks"]`) into partitions, one per board.
3. `HttpRequester` fills the board into the path and sends a GET. Greenhouse and Ashby return everything in one response; Lever pages with `skip`/`limit`.
4. `DpathExtractor` picks the array (`jobs` for Greenhouse and Ashby, the root for Lever).
5. `AddFields` writes the common columns with Jinja expressions.
6. A 404 goes through `DefaultErrorHandler` → `HttpResponseFilter` → FAIL as `config_error` with a plain message.

## Design choices you should be able to defend
- **Three streams, not one.** Each ATS has a different response shape and paging. One stream would need custom Python; three streams stay pure YAML and stay in the format Connector Builder uses.
- **Keep the raw payload and add columns** instead of mapping to a strict schema. Nothing is lost, and the common columns let a user `UNION` the three tables.
- **`posting_id` = `ats:board:id`.** Raw ids can repeat across ATSs and boards; the prefix makes the primary key unique.
- **`OffsetIncrement` for Lever.** It stops when a page has fewer records than the page size. The test proves three requests for 200 records and no repeated record.
- **Fixtures, not live calls, in tests.** Tests must pass offline and the same every time. The real responses were recorded once (`scripts/record_fixtures.py` re-records them).

## Bugs I hit and fixed while building (good interview story)
- Lever's `createdAt` is epoch milliseconds. My first expression divided by 1000 and called `format_datetime`; it failed inside Jinja, and the CDK wrote the literal template text into the record without an error. I switched to `format_datetime(value, fmt, '%ms')` and added a test that fails if any column contains `{{`.
- `AddFields` drops a field whose value renders to None, so "every record has every column" was false for optional columns. The test now requires the six always-present columns and treats location and department as optional (null in the destination).
- `CheckStream` fails a stream with no partitions, so `check` fails if one ATS list is empty. Left as a documented limit with a test, plus the fix (custom check or unified stream).

## 5 questions they might ask
1. **Why not incremental?** The public APIs have no updated-since filter. You'd still read every posting; you'd only filter after. Full refresh with overwrite is honest about the cost.
2. **How would you handle rate limits?** Add a `DefaultErrorHandler` filter for 429 with `WaitTimeFromHeader` or exponential backoff. Greenhouse and Lever don't publish a limit for these public endpoints, so I'd also cap concurrency per host.
3. **What breaks first at 5,000 boards?** Partition count is fine; the risk is one bad board name failing the whole sync. I'd change 404 from FAIL to IGNORE with a warning per board, and report the bad names.
4. **How do you know the data is right?** Greenhouse returns `meta.total`; the test checks 739 records equals it. For Lever, the paging test checks the requested offsets and that no id repeats.
5. **What would you add next?** Lever EU host, an optional Greenhouse `content=true` toggle for departments and descriptions, and the custom check.

## 3 ways to extend it
- A fourth stream for another public ATS API with the same common columns.
- A dbt model on top that unions the three tables and dedupes by `posting_url`.
- A small "new postings since last sync" view keyed on `posting_id`.
