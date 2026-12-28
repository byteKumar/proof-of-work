# `harbor job verify`: a read-only check of a Harbor job directory (prototype)

Issue [harbor-framework/harbor#5047](https://github.com/harbor-framework/harbor/issues/5047), opened December 28, 2026, asks for a small read-only command that checks a local job before it is resumed, regraded, uploaded or shared. It is in the Backlog with no linked pull request. This folder is my working prototype of it, written as one file you can run next to Harbor today: `harbor_job_verify.py`.

I'm not affiliated with Harbor or Manifest. Nothing here uses an account, an API key or a hosted service: it reads files on disk with Harbor's own models.

## Why it matters

While reading `Job._maybe_init_existing_job()` in Harbor 0.31.0, I tested two cases on copies of a real job directory:

| What is in the job directory | What `harbor job resume` does | What this check says first |
|---|---|---|
| A folder with no `result.json` (here: `notes/findings.md`) | Deletes it, with everything inside (`shutil.rmtree`), and exits 0 | `ERROR RESUME_WOULD_DELETE notes` |
| A trial with `result.json` but no `config.json` | Stops with `FileNotFoundError` | `ERROR TRIAL_CONFIG_MISSING hello-world__2by48yC/config.json` |

The first case is the problem in [#4784](https://github.com/harbor-framework/harbor/issues/4784). The full output is in [`evidence/resume-repro.txt`](evidence/resume-repro.txt), and [`evidence/reproduce_resume.sh`](evidence/reproduce_resume.sh) runs it again.

## What it checks

Every file is parsed with the model Harbor itself uses to load it, so a file passes only if Harbor can read it.

| Code | Severity | Meaning |
|---|---|---|
| `JOB_CONFIG_*`, `JOB_RESULT_*` (`MISSING`, `EMPTY`, `UNREADABLE`, `INVALID`) | error | job `config.json` / `result.json` can't be loaded as `JobConfig` / `JobResult` |
| `JOB_LOCK_*` | warning | job `lock.json` missing or not a valid `JobLock` |
| `RESUME_WOULD_DELETE` | error | a sub-directory with no `result.json`; resume deletes it |
| `TRIAL_RESULT_*` (`EMPTY`, `UNREADABLE`, `INVALID`) | error | trial `result.json` is not a valid `TrialResult`; resume skips the trial |
| `TRIAL_CONFIG_MISSING` / `_INVALID` | error | resume reads this file without a fallback and stops |
| `TRIAL_LOCK_*` | warning | trial `lock.json` present but not a valid `TrialLock` |
| `TRIAL_NAME_MISMATCH` | error | `trial_name` in `result.json` differs from the directory name |
| `TRIAL_CONFIG_MISMATCH` | error | `config.json` differs from the config embedded in `result.json` (names the fields) |
| `DUPLICATE_TRIAL_ID` | error | the same trial `id` in more than one directory |
| `TRIAL_UNFINISHED` | warning | `finished_at` is empty |
| `COUNT_MISMATCH` | error (warning if `n_retries` > 0) | `n_total_trials`, `stats.n_completed_trials` or `stats.n_errored_trials` disagree with the trials on disk |
| `EVAL_TRIAL_MISSING` | error | `stats.evals` names a trial that has no loadable directory |
| `MANIFEST_INVALID` | error | `artifacts/manifest.json` is not a list of `ArtifactManifestEntry` (regrade refuses such a trial) |
| `MANIFEST_DESTINATION_MISSING` | warning | an entry with status `ok` whose destination is not on disk |

It only reports. It opens files for reading and never writes, moves or deletes anything; a test hashes the whole directory before and after to check that.

## Run it

Python 3.12+ (Harbor's own requirement):

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt                      # harbor==0.31.0

python harbor_job_verify.py tests/fixtures/sample-job          # OK: 0 error(s), 0 warning(s)
python harbor_job_verify.py tests/fixtures/sample-job --json   # same report as JSON
python -m unittest discover -s tests -v                        # 20 tests
```

Exit codes: `0` no errors (warnings allowed), `1` at least one error, `2` the path is not a Harbor job directory. The JSON report has a `report_version`, findings sorted errors first and then by path, and keys in a fixed order, so the same directory always gives the same bytes.

Example on a job with a stray folder and a missing trial config:

```
Job: sample-job
Trials: 4 loaded of 5 directories, 4 finished, 2 with an exception
  ERROR   TRIAL_CONFIG_MISSING         hello-world__2by48yC/config.json: result.json exists but config.json does not; harbor job resume stops with FileNotFoundError
  ERROR   RESUME_WOULD_DELETE          notes: directory has no result.json; harbor job resume deletes it with everything inside
PROBLEMS FOUND: 2 error(s), 0 warning(s)
```

## What was verified

- `tests/fixtures/sample-job` is a real job: `harbor run -p tasks -a oracle -k 2 -n 2` with Harbor 0.31.0 on its `hello-alpine` and `hello-world` example tasks. The sandbox it ran in had no internet access, so the two `hello-alpine` trials stopped at the image build (DNS lookup error) and the two `hello-world` verifiers scored 0 (they download `uv`). That doesn't matter here: the check is about whether the files are complete and consistent, not about rewards. Absolute paths in the files were shortened to `/work`, and empty folders hold a `.gitkeep` so git keeps them.
- The clean fixture gives 0 findings. Each of the 19 other tests breaks one thing in a copy (truncated JSON, wrong field type, renamed trial folder, duplicate id, edited config, wrong counts, bad manifest, stray folder) and checks that the right code comes back.
- The two resume cases above were run with `harbor job resume` 0.31.0 on copies of the fixture.

## Limits

- It is a standalone script, not a patch to Harbor's CLI. As a real `harbor job verify` it would sit in `src/harbor/cli/jobs.py` and could reuse `TrialPaths`.
- It checks the top-level trial files. Multi-step trials (`steps/<name>/...`) and per-step manifests are not checked yet.
- Count checks assume one directory per trial. With retries, a mismatch is a warning, because I haven't confirmed how retired attempts are stored.
- It doesn't check trajectories ([#3537](https://github.com/harbor-framework/harbor/issues/3537) covers that).

Built by Chaman Kumar with AI-assisted tooling.

About me: MS CS at Northeastern (December 2026), previously an SDE intern on Amazon Redshift and a software engineer at AKQA. [GitHub](https://github.com/byteKumar) · [LinkedIn](https://www.linkedin.com/in/chamankumar5)
