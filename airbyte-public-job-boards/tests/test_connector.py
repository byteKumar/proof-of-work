"""Offline tests: every HTTP call is answered from responses recorded on 2026-12-21
(see tests/fixtures/README.md). No network, no API keys."""
import json
import sys
from pathlib import Path

import pytest
import requests_mock

from airbyte_cdk.models import SyncMode
from airbyte_cdk.test.catalog_builder import CatalogBuilder
from airbyte_cdk.test.entrypoint_wrapper import read

HERE = Path(__file__).parent
FIX = HERE / "fixtures"
sys.path.insert(0, str(HERE.parent))
from main import build_source  # noqa: E402

GH = "https://boards-api.greenhouse.io/v1/boards/"
LV = "https://api.lever.co/v0/postings/"
AB = "https://api.ashbyhq.com/posting-api/job-board/"

CONFIG = {"greenhouse_boards": ["databricks"], "lever_sites": ["leverdemo-8"], "ashby_boards": ["airbyte"]}


def fixture(name):
    return json.loads((FIX / name).read_text())


def mock_all(m):
    m.get(GH + "databricks/jobs", json=fixture("greenhouse_databricks.json"))
    m.get(AB + "airbyte?includeCompensation=true", json=fixture("ashby_airbyte.json"))
    # Lever pages by skip/limit. Pages 0 and 100 are real recorded pages; the fixture
    # board stops at 200 postings, so skip=200 gets Lever's real past-the-end answer ([]).
    m.get(LV + "leverdemo-8?mode=json&skip=0&limit=100", json=fixture("lever_leverdemo-8_skip0.json"), complete_qs=False)
    m.get(LV + "leverdemo-8?mode=json&limit=100", json=fixture("lever_leverdemo-8_skip0.json"), complete_qs=True)
    m.get(LV + "leverdemo-8?mode=json&skip=100&limit=100", json=fixture("lever_leverdemo-8_skip100.json"), complete_qs=True)
    m.get(LV + "leverdemo-8?mode=json&skip=200&limit=100", json=fixture("lever_past_end.json"), complete_qs=True)


def run(stream, config=CONFIG):
    catalog = CatalogBuilder().with_stream(stream, sync_mode=SyncMode.full_refresh).build()
    source = build_source(config=config, catalog=catalog)
    return read(source, config, catalog)


def records(out):
    return [r.record.data for r in out.records]


def test_greenhouse_reads_every_posting():
    with requests_mock.Mocker() as m:
        mock_all(m)
        out = run("greenhouse_jobs")
    recs = records(out)
    assert len(recs) == fixture("greenhouse_databricks.json")["meta"]["total"] == 739
    assert {r["ats"] for r in recs} == {"greenhouse"}
    assert all(r["posting_id"].startswith("greenhouse:databricks:") for r in recs)
    assert all(r["posting_title"] and r["posting_url"] for r in recs)


def test_lever_follows_pages_until_empty():
    with requests_mock.Mocker() as m:
        mock_all(m)
        out = run("lever_postings")
        skips = [req.qs.get("skip", ["0"])[0] for req in m.request_history]
    recs = records(out)
    assert len(recs) == 200
    assert skips == ["0", "100", "200"]
    assert len({r["posting_id"] for r in recs}) == 200  # no page repeated
    assert all(r["posting_published_at"].endswith("Z") for r in recs)


def test_ashby_reads_airbytes_own_board():
    with requests_mock.Mocker() as m:
        mock_all(m)
        out = run("ashby_postings")
    recs = records(out)
    assert len(recs) == 10
    eng = [r for r in recs if r["posting_department"] == "Engineering"]
    assert len(eng) == 4
    assert all(r["posting_url"].startswith("https://jobs.ashbyhq.com/airbyte/") for r in recs)


def test_common_columns_line_up_across_all_three():
    with requests_mock.Mocker() as m:
        mock_all(m)
        rows = []
        for s in ("greenhouse_jobs", "lever_postings", "ashby_postings"):
            rows += records(run(s))
    assert len(rows) == 739 + 200 + 10
    required = ["ats", "board", "posting_id", "posting_title", "posting_url", "posting_published_at"]
    assert all(r.get(c) for r in rows for c in required)
    # optional columns: a missing value is left out of the record (null in the destination)
    cols = required + ["posting_location", "posting_department"]
    assert len({r["posting_id"] for r in rows}) == len(rows)
    # a template that fails to render must never leak into the data
    assert not [r for r in rows if any("{{" in str(r.get(c)) for c in cols)]


def test_unknown_board_is_a_config_error_not_a_crash():
    with requests_mock.Mocker() as m:
        m.get(LV + "no-such-company", status_code=404, json=fixture("lever_not_found.json"))
        out = run("lever_postings", {"lever_sites": ["no-such-company"]})
    assert not out.records
    errors = [e.trace.error for e in out.errors]
    assert errors and errors[0].failure_type.value == "config_error"
    assert "Job board not found" in errors[0].message


def test_streams_with_no_boards_configured_emit_nothing():
    with requests_mock.Mocker() as m:
        out = run("greenhouse_jobs", {"lever_sites": [], "ashby_boards": []})
        assert not m.request_history
    assert not out.records and not out.errors


def test_check_passes_when_every_ats_has_a_board():
    import logging
    with requests_mock.Mocker() as m:
        mock_all(m)
        status = build_source(config=CONFIG).check(logging.getLogger("test"), CONFIG)
    assert status.status.value == "SUCCEEDED"


def test_known_limit_check_needs_a_board_for_each_ats():
    # Documented in README "Limits": CheckStream treats a stream with no partitions as
    # unavailable, so `check` fails if one of the three lists is empty. `read` is fine.
    import logging
    cfg = {"ashby_boards": ["airbyte"]}
    with requests_mock.Mocker() as m:
        mock_all(m)
        status = build_source(config=cfg).check(logging.getLogger("test"), cfg)
    assert status.status.value == "FAILED"
    assert "no stream slices" in status.message
