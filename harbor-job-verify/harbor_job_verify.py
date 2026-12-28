"""Read-only integrity check for a local Harbor job directory.

A prototype of the command proposed in harbor-framework/harbor#5047:

    python harbor_job_verify.py PATH          # human-readable report
    python harbor_job_verify.py PATH --json   # stable JSON for CI

It parses every file with Harbor's own pydantic models (JobConfig, JobResult,
JobLock, TrialConfig, TrialResult, TrialLock, ArtifactManifestEntry), so a file
passes here only if Harbor itself can load it. It never writes, moves or
deletes anything.

Exit codes: 0 no errors (warnings allowed), 1 at least one error,
2 PATH is not a Harbor job directory or Harbor is not installed.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

try:
    from pydantic import ValidationError

    from harbor.models.job.config import JobConfig
    from harbor.models.job.lock import JobLock, TrialLock
    from harbor.models.job.result import JobResult
    from harbor.models.trial.artifact_manifest import ArtifactManifestEntry
    from harbor.models.trial.config import TrialConfig
    from harbor.models.trial.result import TrialResult
except ImportError as exc:  # pragma: no cover - exercised by hand
    print(f"harbor is not installed ({exc}); run: pip install harbor", file=sys.stderr)
    sys.exit(2)

REPORT_VERSION = 1


@dataclass(frozen=True)
class Finding:
    severity: str  # "error" or "warning"
    code: str
    path: str  # relative to the job directory, "." for the job itself
    message: str


def _short(exc: Exception) -> str:
    """One line from a parse error, without pydantic's URL footer."""
    if isinstance(exc, ValidationError):
        first = exc.errors()[0]
        loc = ".".join(str(p) for p in first.get("loc", ())) or "(root)"
        return f"{exc.error_count()} validation error(s); first at {loc}: {first.get('msg')}"
    return f"{type(exc).__name__}: {exc}".splitlines()[0]


def _load(path: Path, model, rel: str, label: str, findings: list[Finding],
          missing_code: str, missing_msg: str, severity: str = "error"):
    """Parse one JSON file with a Harbor model. Return the model or None."""
    if not path.is_file():
        findings.append(Finding(severity, missing_code, rel, missing_msg))
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        findings.append(Finding(severity, f"{label}_UNREADABLE", rel, _short(exc)))
        return None
    if not text.strip():
        findings.append(Finding(severity, f"{label}_EMPTY", rel, "file is empty"))
        return None
    try:
        return model.model_validate_json(text)
    except (ValidationError, ValueError) as exc:
        findings.append(Finding(severity, f"{label}_INVALID", rel, _short(exc)))
        return None


def _check_manifest(trial_dir: Path, rel: str, findings: list[Finding]) -> None:
    manifest = trial_dir / "artifacts" / "manifest.json"
    if not manifest.is_file():
        return  # optional; regrade reports it if it needs one
    mrel = f"{rel}/artifacts/manifest.json"
    try:
        raw = json.loads(manifest.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            raise ValueError("expected a JSON list of entries")
        entries = [ArtifactManifestEntry.model_validate(item) for item in raw]
    except (OSError, UnicodeDecodeError, ValueError, ValidationError) as exc:
        findings.append(Finding("error", "MANIFEST_INVALID", mrel,
                                f"{_short(exc)} (harbor job regrade refuses this trial)"))
        return
    for i, entry in enumerate(entries):
        dest = getattr(entry, "destination", None)
        status = getattr(entry, "status", None)
        if status == "ok" and dest and not (trial_dir / dest).exists():
            findings.append(Finding("warning", "MANIFEST_DESTINATION_MISSING", mrel,
                                    f"entry {i} is status ok but {dest} does not exist"))


def verify(job_dir: Path) -> dict:
    """Return the report for one job directory. Reads only."""
    job_dir = Path(job_dir)
    findings: list[Finding] = []

    job_config = _load(job_dir / "config.json", JobConfig, "config.json", "JOB_CONFIG",
                       findings, "JOB_CONFIG_MISSING",
                       "no config.json: harbor job resume cannot start")
    job_result = _load(job_dir / "result.json", JobResult, "result.json", "JOB_RESULT",
                       findings, "JOB_RESULT_MISSING",
                       "no result.json: the job never wrote its summary")
    _load(job_dir / "lock.json", JobLock, "lock.json", "JOB_LOCK", findings,
          "JOB_LOCK_MISSING", "no lock.json: resolved inputs were not recorded",
          severity="warning")

    trials: dict[str, TrialResult] = {}
    ids: Counter = Counter()
    id_dirs: dict[str, list[str]] = {}

    for trial_dir in sorted(p for p in job_dir.iterdir() if p.is_dir()):
        rel = trial_dir.name
        result_path = trial_dir / "result.json"
        if not result_path.exists():
            # Job._maybe_init_existing_job() calls shutil.rmtree() on this.
            kind = "trial directory" if (trial_dir / "config.json").exists() else "directory"
            findings.append(Finding(
                "error", "RESUME_WOULD_DELETE", rel,
                f"{kind} has no result.json; harbor job resume deletes it with everything inside"))
            continue

        result = _load(result_path, TrialResult, f"{rel}/result.json", "TRIAL_RESULT",
                       findings, "TRIAL_RESULT_MISSING", "no result.json")
        if result is None:
            findings[-1] = Finding(findings[-1].severity, findings[-1].code, findings[-1].path,
                                   findings[-1].message + "; resume skips this trial")
            continue

        config = _load(trial_dir / "config.json", TrialConfig, f"{rel}/config.json",
                       "TRIAL_CONFIG", findings, "TRIAL_CONFIG_MISSING",
                       "result.json exists but config.json does not; harbor job resume stops "
                       "with FileNotFoundError")
        if (trial_dir / "lock.json").exists():
            _load(trial_dir / "lock.json", TrialLock, f"{rel}/lock.json", "TRIAL_LOCK",
                  findings, "TRIAL_LOCK_MISSING", "", severity="warning")

        if result.trial_name != trial_dir.name:
            findings.append(Finding("error", "TRIAL_NAME_MISMATCH", f"{rel}/result.json",
                                    f"result.json says trial_name {result.trial_name!r}, "
                                    f"directory is {trial_dir.name!r}"))
        if config is not None and result.config != config:
            changed = sorted(
                k for k in TrialConfig.model_fields
                if getattr(result.config, k, None) != getattr(config, k, None))
            findings.append(Finding("error", "TRIAL_CONFIG_MISMATCH", f"{rel}/config.json",
                                    "config.json differs from the config recorded in "
                                    f"result.json (fields: {', '.join(changed) or 'unknown'})"))
        if result.finished_at is None:
            findings.append(Finding("warning", "TRIAL_UNFINISHED", f"{rel}/result.json",
                                    "finished_at is empty: the trial did not finish"))

        trials[trial_dir.name] = result
        ids[str(result.id)] += 1
        id_dirs.setdefault(str(result.id), []).append(trial_dir.name)
        _check_manifest(trial_dir, rel, findings)

    for trial_id, n in sorted(ids.items()):
        if n > 1:
            findings.append(Finding("error", "DUPLICATE_TRIAL_ID", ".",
                                    f"trial id {trial_id} appears in {n} directories: "
                                    f"{', '.join(sorted(id_dirs[trial_id]))}"))

    counts = {
        "trial_directories": sum(1 for p in job_dir.iterdir() if p.is_dir()),
        "trials_loaded": len(trials),
        "trials_finished": sum(1 for r in trials.values() if r.finished_at is not None),
        "trials_with_exception": sum(1 for r in trials.values() if r.exception_info is not None),
    }

    if job_result is not None:
        stats = job_result.stats
        # With retries, a retired attempt can be counted without a directory of its own.
        sev = "warning" if stats.n_retries else "error"
        expected = {
            "n_total_trials": (job_result.n_total_trials, counts["trials_loaded"]),
            "stats.n_completed_trials": (stats.n_completed_trials, counts["trials_finished"]),
            "stats.n_errored_trials": (stats.n_errored_trials, counts["trials_with_exception"]),
        }
        for field, (recorded, found) in expected.items():
            if recorded != found:
                findings.append(Finding(sev, "COUNT_MISMATCH", "result.json",
                                        f"{field} is {recorded} but {found} found on disk"))
        for eval_key, ev in sorted(stats.evals.items()):
            named = set()
            for buckets in ev.reward_stats.values():
                for names in buckets.values():
                    named.update(names)
            for names in ev.exception_stats.values():
                named.update(names)
            for name in sorted(named - set(trials)):
                findings.append(Finding("error", "EVAL_TRIAL_MISSING", "result.json",
                                        f"stats.evals[{eval_key!r}] lists trial {name!r}, "
                                        "which has no loadable trial directory"))

    findings.sort(key=lambda f: (f.severity != "error", f.path, f.code, f.message))
    n_err = sum(f.severity == "error" for f in findings)
    return {
        "report_version": REPORT_VERSION,
        "job_dir": str(job_dir),
        "job_name": job_config.job_name if job_config is not None else None,
        "ok": n_err == 0,
        "counts": counts,
        "summary": {"errors": n_err, "warnings": len(findings) - n_err},
        "findings": [asdict(f) for f in findings],
    }


def _print_text(report: dict) -> None:
    s = report["summary"]
    c = report["counts"]
    print(f"Job: {report['job_dir']}")
    print(f"Trials: {c['trials_loaded']} loaded of {c['trial_directories']} directories, "
          f"{c['trials_finished']} finished, {c['trials_with_exception']} with an exception")
    for f in report["findings"]:
        print(f"  {f['severity'].upper():7} {f['code']:28} {f['path']}: {f['message']}")
    verdict = "OK" if report["ok"] else "PROBLEMS FOUND"
    print(f"{verdict}: {s['errors']} error(s), {s['warnings']} warning(s)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path, help="job directory (jobs/<job-name>)")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)

    if not args.path.is_dir():
        print(f"{args.path} is not a directory", file=sys.stderr)
        return 2
    if not any((args.path / n).exists() for n in ("config.json", "result.json", "lock.json")):
        print(f"{args.path} does not look like a Harbor job directory "
              "(no config.json, result.json or lock.json)", file=sys.stderr)
        return 2

    report = verify(args.path)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        _print_text(report)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
