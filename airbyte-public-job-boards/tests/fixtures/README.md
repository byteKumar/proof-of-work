# Fixtures

Real responses from the three public APIs, recorded on 2026-12-21 with plain GETs.

| File | Request | Records |
|---|---|---|
| `greenhouse_databricks.json` | `GET boards-api.greenhouse.io/v1/boards/databricks/jobs` | 739 (`meta.total` 739) |
| `lever_leverdemo-8_skip0.json` | `GET api.lever.co/v0/postings/leverdemo-8?mode=json&skip=0&limit=100` | 100 |
| `lever_leverdemo-8_skip100.json` | same, `skip=100` | 100 |
| `lever_past_end.json` | same, `skip=100000` (Lever's answer past the last page) | 0 |
| `lever_not_found.json` | body Lever returns with a 404 for an unknown site | – |
| `ashby_airbyte.json` | `GET api.ashbyhq.com/posting-api/job-board/airbyte?includeCompensation=true` | 10 |

`leverdemo-8` is Lever's own demo board. It has more than 200 postings; the tests stop it at 200 by
serving the real past-the-end answer at `skip=200`, which is enough to prove the paging logic.
Lever and Ashby description fields were dropped to keep the repo small. `scripts/record_fixtures.py`
re-records everything.
