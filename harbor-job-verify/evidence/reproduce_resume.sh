#!/usr/bin/env bash
# Shows what `harbor job resume` does with the two cases the verifier flags.
# Needs: pip install harbor==0.31.0, Docker running, and git. The job's
# config points at ./tasks, so the two example tasks are copied from a Harbor
# checkout (set HARBOR_SRC to one, or the script clones it).
# Works on copies; the fixture is not touched.
set -u
HERE="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)"
if [ -z "${HARBOR_SRC:-}" ]; then
  HARBOR_SRC="$WORK/harbor-src"
  git clone -q https://github.com/harbor-framework/harbor.git "$HARBOR_SRC"
  git -C "$HARBOR_SRC" checkout -q 40e942491c849dadf9316b6e8ea66e7735ab33ad
fi
mkdir "$WORK/tasks"
cp -r "$HARBOR_SRC/examples/tasks/hello-alpine" "$HARBOR_SRC/examples/tasks/hello-world" "$WORK/tasks/"
cd "$WORK"
cp -r "$HERE/tests/fixtures/sample-job" "$WORK/A"
cp -r "$HERE/tests/fixtures/sample-job" "$WORK/B"

echo "== Case A: a notes/ folder inside the job directory"
mkdir "$WORK/A/notes"; echo "my analysis" > "$WORK/A/notes/findings.md"
python "$HERE/harbor_job_verify.py" "$WORK/A"
harbor job resume -p "$WORK/A" > "$WORK/A.log" 2>&1; echo "harbor job resume exit: $?"
ls "$WORK/A/notes" 2>/dev/null || echo "notes/ after resume: gone"

echo
echo "== Case B: a trial with result.json but no config.json"
rm "$WORK/B/hello-world__2by48yC/config.json"
python "$HERE/harbor_job_verify.py" "$WORK/B"
harbor job resume -p "$WORK/B" > "$WORK/B.log" 2>&1; echo "harbor job resume exit: $?"
grep -o "FileNotFoundError.*" "$WORK/B.log" | head -1
rm -rf "$WORK"
