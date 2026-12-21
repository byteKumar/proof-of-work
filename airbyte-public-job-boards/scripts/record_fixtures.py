"""Re-record the test fixtures from the live public APIs (plain GETs, one per second).

    python scripts/record_fixtures.py

Writes tests/fixtures/*.json. Lever and Ashby description fields are dropped to keep
the files small; the connector passes them through unchanged in a real sync.
"""
import json
import time
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
LEVER_DROP = {"description", "descriptionPlain", "descriptionBody", "descriptionBodyPlain",
              "additional", "additionalPlain", "lists", "opening", "openingPlain"}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "public-job-boards-fixture-recorder"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    time.sleep(1)
    return data


def main():
    gh = get("https://boards-api.greenhouse.io/v1/boards/databricks/jobs")
    (OUT / "greenhouse_databricks.json").write_text(json.dumps(gh))
    for skip in (0, 100):
        page = get(f"https://api.lever.co/v0/postings/leverdemo-8?mode=json&skip={skip}&limit=100")
        page = [{k: v for k, v in p.items() if k not in LEVER_DROP} for p in page]
        (OUT / f"lever_leverdemo-8_skip{skip}.json").write_text(json.dumps(page, indent=1))
    (OUT / "lever_past_end.json").write_text(json.dumps(get(
        "https://api.lever.co/v0/postings/leverdemo-8?mode=json&skip=100000&limit=100")) + "\n")
    ab = get("https://api.ashbyhq.com/posting-api/job-board/airbyte?includeCompensation=true")
    ab["jobs"] = [{k: v for k, v in j.items() if k not in ("descriptionHtml", "descriptionPlain")} for j in ab["jobs"]]
    (OUT / "ashby_airbyte.json").write_text(json.dumps(ab, indent=1))
    print("recorded:", sorted(p.name for p in OUT.glob("*.json")))
    print("Counts change as boards change; update the numbers in tests/test_connector.py to match.")


if __name__ == "__main__":
    main()
