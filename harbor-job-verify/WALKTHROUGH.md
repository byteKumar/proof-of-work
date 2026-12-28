# Walkthrough (for Chaman, read before any Manifest call)

## What it is
A single Python file that checks a Harbor job directory (`jobs/<job-name>/`) and reports anything that would make `harbor job resume`, `regrade` or `upload` go wrong. It's a prototype of the command proposed in harbor-framework/harbor#5047. It only reads.

## How a Harbor job directory looks
```
jobs/<job>/
  config.json   JobConfig: what was asked for
  lock.json     JobLock: the resolved inputs (task digests, agent versions)
  result.json   JobResult: counts and per-agent/dataset stats
  job.log
  <task>__<id>/          one folder per trial
    config.json  TrialConfig
    lock.json    TrialLock
    result.json  TrialResult (embeds its own copy of the config)
    agent/ verifier/ artifacts/manifest.json trial.log
```

## How it works
1. Load the three job files with Harbor's own pydantic models. Missing, empty, unreadable and invalid each get their own code.
2. For every sub-folder: no `result.json` means resume will `rmtree` it, so that's the most important error. Otherwise parse `result.json`, `config.json` and `lock.json`, then compare: folder name vs `trial_name`, `config.json` vs the config embedded in `result.json` (and name the fields that differ), and collect trial ids to find duplicates.
3. Check `artifacts/manifest.json` with `ArtifactManifestEntry`, and that `ok` entries point at something that exists.
4. Compare the job's recorded counts (`n_total_trials`, `n_completed_trials`, `n_errored_trials`) with what's on disk, and check that every trial named in `stats.evals` exists.
5. Sort findings (errors first, then path, code) and print text or JSON. Exit 0/1/2.

## Design choices
- **Harbor's models, not my own schema.** If Harbor changes a field, the check follows it. The downside: it needs `harbor` installed, and it's pinned to 0.31.0 so tests are repeatable.
- **Error vs warning.** Error = Harbor will lose data, crash or miscount. Warning = suspicious but Harbor copes (no lock file, unfinished trial, count mismatch when retries happened).
- **Deterministic output.** Sorted findings and `sort_keys` JSON so CI can diff two runs.
- **Real fixture.** The test job came from a real `harbor run` with the oracle agent, not hand-written JSON, so the clean case is what Harbor actually writes. The trials errored or scored 0 because the sandbox had no internet; the check doesn't care about rewards.
- **Each test breaks exactly one thing** in a temp copy and checks the code that comes back, so every rule is shown to fire at least once.

## How I found the two resume cases
Reading `Job._maybe_init_existing_job()` in `src/harbor/job.py`: it loops over sub-folders, `shutil.rmtree`s any without `result.json`, wraps reading `result.json` in try/except, but reads the trial `config.json` with no try/except. Both were then run with `harbor job resume` on copies (`evidence/resume-repro.txt`).

## Questions they might ask
1. **Why not just make resume safer instead?** Both are worth doing. Resume could skip folders that don't look like trials (no `config.json`) and fall back to the config inside `result.json`, the way regrade already does. A verify command is still useful before upload or sharing, and in CI.
2. **How would this become a real CLI command?** Add `verify` to the `job` Typer app in `src/harbor/cli/jobs.py`, reuse `TrialPaths` for file names, and keep `verify()` returning a plain dict so `--json` is just `json.dumps`.
3. **Why is a count mismatch only a warning when there are retries?** A retried attempt can be retired and counted without keeping its own folder; I haven't confirmed how Harbor stores those, so I didn't want false errors.
4. **How do you know it's read-only?** It only calls `read_text` and `exists`/`is_dir`. `test_directory_unchanged` hashes every path, mode and byte before and after.
5. **What's missing?** Multi-step trials (`steps/<name>/`), per-step manifests, and trajectory validation (#3537). Those would be the next three checks.

## If they ask how to extend it
- `--strict` to turn warnings into errors for CI.
- `--fix-plan` that prints (but never runs) what to move out before a resume.
- Check multi-step trials and step manifests with `TrialPaths.step_*` paths.
