# Public job boards source for Airbyte (Greenhouse, Lever, Ashby), no API key

A low-code Airbyte source, one `manifest.yaml`, that reads open job postings from the three public job board APIs most tech companies use: the Greenhouse Job Board API, the Lever Postings API and the Ashby Posting API. None of them needs an account or a key. Each record keeps the full API payload and adds the same eight columns on all three, so postings from different ATSs land in one shape.

Not affiliated with Airbyte, Greenhouse, Lever or Ashby. It reads only public, logged-out endpoints that companies' own careers pages call.

## Why

I run a job board of my own, FreshRoles, which reads company career pages several times a day, so I know these three APIs well. When I looked at Airbyte's catalog on 2026-12-21, the Greenhouse, Lever and Ashby connectors all read the private recruiting APIs: Greenhouse needs Harvest v3 credentials, Lever an API key or OAuth, Ashby an API key. That is the right design for a company syncing its own candidates. It leaves out the other use: anyone who wants the public openings of many companies (job boards, labor-market research, sales teams tracking who is hiring) has no key for those companies and doesn't need one. This connector covers that case.

## What it does

| Stream | Endpoint | Paging | Config |
|---|---|---|---|
| `greenhouse_jobs` | `GET boards-api.greenhouse.io/v1/boards/{board}/jobs` | none (one response per board) | `greenhouse_boards` |
| `lever_postings` | `GET api.lever.co/v0/postings/{site}?mode=json` | `skip`/`limit`, stops on a short page | `lever_sites`, `lever_page_size` |
| `ashby_postings` | `GET api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true` | none | `ashby_boards` |

Each board is one partition (`ListPartitionRouter`). Common columns added to every record:
`ats`, `board`, `posting_id` (`<ats>:<board>:<id>`, unique across all three), `posting_title`, `posting_location`, `posting_department`, `posting_url`, `posting_published_at`. Lever's `createdAt` (epoch milliseconds) becomes an ISO timestamp. An unknown board name (HTTP 404) fails as a config error with a plain message instead of a stack trace.

## Run it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q tests                                   # offline, 8 tests
python main.py spec
python main.py read --config sample_config.json --catalog configured_catalog.json   # live, no key
```

`manifest.yaml` uses the same declarative format as Airbyte's Connector Builder, so it should import there; I have not tried that import.

## What was verified

- All 8 tests pass offline against responses I recorded from the live APIs on 2026-12-21 (`tests/fixtures/README.md` lists each request): 739 Databricks postings from Greenhouse (equal to the API's own `meta.total`), 200 postings from Lever's demo board across three requests (`skip=0`, `100`, `200`, with the third getting Lever's real past-the-end answer), and the 10 postings on Airbyte's own Ashby board, 4 of them in Engineering.
- 949 records in total, every `posting_id` unique, no unrendered template text in any column (a test checks this, because a Jinja expression that fails to render is written into the record as literal text instead of raising).
- `python main.py spec` and `python main.py discover --config sample_config.json` run through the CDK's own entrypoint; `check` is covered by two tests (see Limits).

## Limits

- The live `read` was not run from the machine that built this: its network blocks these three hosts, so the fixtures were recorded through a fetch service with plain GETs. Run the `read` command above to see it live.
- `check` tries all three streams, and the CDK's `CheckStream` counts a stream with no boards as unavailable, so `check` fails when one of the three lists is empty (a test pins this). A custom check that skips empty lists, or one unified stream, would fix it.
- Full refresh only. The public APIs have no "updated since" filter, so incremental sync would mean reading everything and filtering, which saves nothing on the source side.
- Greenhouse's list endpoint has no department unless `content=true` is added, which also returns every description; I left it off to keep syncs light, so `posting_department` is empty for Greenhouse.
- Lever boards on its EU data center (`api.eu.lever.co`) are not covered yet.

## Method

Read-only. Plain GETs to public, logged-out endpoints, at most one request a second while recording. No account, no key, no form submitted, no scanning or load testing.

## About

Built by Chaman Kumar with AI-assisted tooling. MS Computer Science at Northeastern (December 2026); SDE intern on Amazon Redshift in 2026; earlier a software engineering co-op at Hydrow and a software engineer at AKQA. [GitHub](https://github.com/byteKumar) · [LinkedIn](https://www.linkedin.com/in/chamankumar5)
