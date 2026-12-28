"""Tests for harbor_job_verify.py.

Every test copies tests/fixtures/sample-job (a real job written by
`harbor run` 0.31.0 with the oracle agent, paths shortened to /work),
breaks one thing in the copy, and checks the report.

Run: python -m unittest discover -s tests -v
"""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FIXTURE = HERE / "fixtures" / "sample-job"
sys.path.insert(0, str(ROOT))

import harbor_job_verify as hv  # noqa: E402

TRIAL = "hello-world__2by48yC"
OTHER = "hello-alpine__TgC2fvC"


def tree_digest(root: Path) -> str:
    """Hash of every path, mode and byte under root."""
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        h.update(str(p.relative_to(root)).encode())
        h.update(oct(p.stat().st_mode).encode())
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


def codes(report):
    return sorted(f["code"] for f in report["findings"])


class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.job = self.tmp / "sample-job"
        shutil.copytree(FIXTURE, self.job)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    # --- a complete job passes -------------------------------------------
    def test_complete_job_passes(self):
        r = hv.verify(self.job)
        self.assertTrue(r["ok"])
        self.assertEqual(r["findings"], [])
        self.assertEqual(r["counts"], {"trial_directories": 4, "trials_loaded": 4,
                                       "trials_finished": 4, "trials_with_exception": 2})

    # --- missing, empty, malformed files ---------------------------------
    def test_missing_job_result(self):
        (self.job / "result.json").unlink()
        self.assertIn("JOB_RESULT_MISSING", codes(hv.verify(self.job)))

    def test_empty_job_config(self):
        (self.job / "config.json").write_text("")
        r = hv.verify(self.job)
        self.assertIn("JOB_CONFIG_EMPTY", codes(r))
        self.assertFalse(r["ok"])

    def test_malformed_job_lock_is_warning(self):
        (self.job / "lock.json").write_text("{not json")
        r = hv.verify(self.job)
        self.assertIn("JOB_LOCK_INVALID", codes(r))
        self.assertTrue(r["ok"])  # warning only

    def test_truncated_trial_result(self):
        p = self.job / TRIAL / "result.json"
        p.write_text(p.read_text()[:200])
        r = hv.verify(self.job)
        self.assertIn("TRIAL_RESULT_INVALID", codes(r))
        self.assertIn("resume skips this trial", r["findings"][0]["message"] + "".join(
            f["message"] for f in r["findings"]))

    def test_trial_result_wrong_type(self):
        p = self.job / TRIAL / "result.json"
        d = json.loads(p.read_text())
        d["started_at"] = "not a date"
        p.write_text(json.dumps(d))
        self.assertIn("TRIAL_RESULT_INVALID", codes(hv.verify(self.job)))

    # --- what harbor job resume would do ---------------------------------
    def test_stray_directory_would_be_deleted(self):
        (self.job / "notes").mkdir()
        (self.job / "notes" / "findings.md").write_text("my analysis\n")
        r = hv.verify(self.job)
        hit = [f for f in r["findings"] if f["code"] == "RESUME_WOULD_DELETE"]
        self.assertEqual([f["path"] for f in hit], ["notes"])

    def test_trial_without_result_would_be_deleted(self):
        (self.job / TRIAL / "result.json").unlink()
        r = hv.verify(self.job)
        self.assertIn("RESUME_WOULD_DELETE", codes(r))
        self.assertIn("trial directory", r["findings"][0]["message"])

    def test_missing_trial_config(self):
        (self.job / TRIAL / "config.json").unlink()
        self.assertEqual(codes(hv.verify(self.job)), ["TRIAL_CONFIG_MISSING"])

    # --- metadata that does not match ------------------------------------
    def test_renamed_trial_directory(self):
        (self.job / TRIAL).rename(self.job / "hello-world__renamed")
        c = codes(hv.verify(self.job))
        self.assertIn("TRIAL_NAME_MISMATCH", c)
        self.assertIn("EVAL_TRIAL_MISSING", c)

    def test_config_differs_from_result(self):
        p = self.job / TRIAL / "config.json"
        d = json.loads(p.read_text())
        d["timeout_multiplier"] = 3.0
        p.write_text(json.dumps(d))
        r = hv.verify(self.job)
        hit = [f for f in r["findings"] if f["code"] == "TRIAL_CONFIG_MISMATCH"]
        self.assertEqual(len(hit), 1)
        self.assertIn("timeout_multiplier", hit[0]["message"])

    def test_duplicate_trial_id(self):
        src = json.loads((self.job / OTHER / "result.json").read_text())
        p = self.job / TRIAL / "result.json"
        d = json.loads(p.read_text())
        d["id"] = src["id"]
        p.write_text(json.dumps(d))
        self.assertIn("DUPLICATE_TRIAL_ID", codes(hv.verify(self.job)))

    def test_unfinished_trial_is_warning(self):
        p = self.job / TRIAL / "result.json"
        d = json.loads(p.read_text())
        d["finished_at"] = None
        p.write_text(json.dumps(d))
        r = hv.verify(self.job)
        self.assertIn("TRIAL_UNFINISHED", codes(r))
        self.assertIn("COUNT_MISMATCH", codes(r))  # n_completed_trials 4 vs 3

    # --- counts -----------------------------------------------------------
    def test_count_mismatch(self):
        p = self.job / "result.json"
        d = json.loads(p.read_text())
        d["n_total_trials"] = 5
        p.write_text(json.dumps(d))
        r = hv.verify(self.job)
        msgs = [f["message"] for f in r["findings"] if f["code"] == "COUNT_MISMATCH"]
        self.assertEqual(msgs, ["n_total_trials is 5 but 4 found on disk"])

    def test_errored_count_mismatch(self):
        p = self.job / "result.json"
        d = json.loads(p.read_text())
        d["stats"]["n_errored_trials"] = 0
        p.write_text(json.dumps(d))
        self.assertIn("COUNT_MISMATCH", codes(hv.verify(self.job)))

    # --- artifact manifests ----------------------------------------------
    def test_malformed_manifest(self):
        (self.job / TRIAL / "artifacts" / "manifest.json").write_text('{"source": 1}')
        self.assertIn("MANIFEST_INVALID", codes(hv.verify(self.job)))

    def test_manifest_destination_missing(self):
        shutil.rmtree(self.job / TRIAL / "artifacts" / "logs")
        self.assertIn("MANIFEST_DESTINATION_MISSING", codes(hv.verify(self.job)))

    # --- read-only, stable output, exit codes ----------------------------
    def test_directory_unchanged(self):
        (self.job / "notes").mkdir()
        (self.job / TRIAL / "config.json").unlink()
        before = tree_digest(self.job)
        hv.verify(self.job)
        self.assertEqual(before, tree_digest(self.job))

    def test_json_is_stable(self):
        (self.job / "notes").mkdir()
        out1 = self._cli("--json")
        out2 = self._cli("--json")
        self.assertEqual(out1.returncode, 1)
        self.assertEqual(out1.stdout, out2.stdout)
        report = json.loads(out1.stdout)
        self.assertEqual(sorted(report), ["counts", "findings", "job_dir", "job_name",
                                          "ok", "report_version", "summary"])
        self.assertEqual(sorted(report["findings"][0]),
                         ["code", "message", "path", "severity"])

    def test_exit_codes(self):
        self.assertEqual(self._cli().returncode, 0)
        (self.job / TRIAL / "config.json").unlink()
        self.assertEqual(self._cli().returncode, 1)
        empty = self.tmp / "empty"
        empty.mkdir()
        self.assertEqual(self._cli(path=empty).returncode, 2)

    def _cli(self, *args, path=None):
        return subprocess.run(
            [sys.executable, str(ROOT / "harbor_job_verify.py"), str(path or self.job), *args],
            capture_output=True, text=True)


if __name__ == "__main__":
    unittest.main()
