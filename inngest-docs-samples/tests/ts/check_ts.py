"""Type-check every TypeScript block that fix.patch changes, before and after, with tsc
against inngest@4.28.1 (tests/ts/package.json).

Same rules as compile_all.py: a prelude creates the client; helper names the docs
leave undefined (callLLM, sendSlackMessage, ...) are declared `any` from tsc's own
"Cannot find name" errors, but names the SDK hands the function (step, event,
attempt, ...) never are. Passes when every original block has at least one error and
every fixed block compiles with none.
"""
import json, pathlib, re, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import cases  # noqa: E402
from compile_all import HANDLER_NAMES, prepare  # noqa: E402

TSC = [str(HERE / "node_modules/.bin/tsc"), "--noEmit", "--strict", "--noImplicitAny", "false",
       "--target", "es2022", "--module", "nodenext", "--moduleResolution", "nodenext",
       "--skipLibCheck", "--lib", "es2023,dom"]
OUT = HERE / "cases"


def compile_sample(name, code):
    prelude, declared, body = prepare(code)
    declared = list(declared)
    for _ in range(6):
        path = OUT / f"{name}.ts"
        path.write_text(prelude + "".join(f"declare const {n}: any;\n" for n in declared) + body + "\nexport {};\n")
        r = subprocess.run(TSC + [str(path)], capture_output=True, text=True, cwd=HERE)
        if r.returncode != 0 and not re.search(r"\.ts\(\d+,\d+\): error", r.stdout):
            raise SystemExit("tsc did not run: " + (r.stdout + r.stderr)[:300])
        errs = [re.sub(r"^.*?: error ", "", l) for l in r.stdout.splitlines() if ": error TS" in l]
        missing = sorted({m.group(1) for e in errs for m in [re.search(r"Cannot find name '([\w$]+)'", e)]
                          if m and m.group(1) not in HANDLER_NAMES and m.group(1) not in declared})
        if not missing:
            return errs, declared
        declared += missing
    return errs, declared


def main():
    OUT.mkdir(exist_ok=True)
    results = []
    for rel, idx, line, before, after in cases.changed_ts_blocks():
        name = pathlib.Path(rel).stem + f"-{idx}"
        b_errs, b_decl = compile_sample(name + ".before", before)
        a_errs, a_decl = compile_sample(name + ".after", after)
        ok = bool(b_errs) and not a_errs
        results.append({"page": rel, "line": line, "before_errors": b_errs, "after_errors": a_errs,
                        "helpers_declared_any": sorted(set(b_decl) | set(a_decl)), "pass": ok})
        print(f"{'PASS' if ok else 'FAIL'} {rel}:{line}")
        for e in b_errs:
            print(f"   before: {e[:160]}")
        print(f"   after:  {len(a_errs)} errors" + "".join(f"\n           {e[:160]}" for e in a_errs))
    (HERE / "ts_results.json").write_text(json.dumps(results, indent=1))
    n = sum(r["pass"] for r in results)
    print(f"{n} of {len(results)} changed TypeScript blocks: fail before, compile after")
    sys.exit(0 if results and n == len(results) else 1)


if __name__ == "__main__":
    main()
