"""Compile every TypeScript sample on the live docs pages with tsc, against inngest@4.28.1.

Each sample becomes its own module after a prelude that creates the client. To keep
only errors that come from the SDK or the sample itself:
  - names the docs leave undefined (callLLM, db, ...) are declared `any`, found from
    tsc's own "Cannot find name" errors;
  - imports of the reader's own files ("./client") are dropped, except that the
    client name comes from the prelude; other packages that aren't installed
    (openai, next, ...) become `any` modules;
  - samples tsc cannot parse (fragments with "..." placeholders, JSX) are counted
    as not compilable and left out.
Reports every sample that still has errors.

Usage: python compile_all.py [--root ../../check/website] [--all]
"""
import argparse, collections, json, pathlib, re, shutil, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "check"))
import scan  # noqa: E402

PRELUDE = 'import { Inngest } from "inngest";\nconst inngest = new Inngest({ id: "docs-check" });\n'
NOISE = {"TS2304", "TS2307", "TS7006", "TS7031", "TS7005", "TS7034", "TS2580", "TS2552", "TS2451", "TS2300"}
SDK_PKGS = ("inngest",)
# Names the handler receives from the SDK. A sample that uses one without taking it
# from the handler arguments is a real bug, so these are never declared.
HANDLER_NAMES = {"step", "event", "events", "attempt", "group", "runId", "logger"}


def tsc(dirpath):
    cfg = {"compilerOptions": {"noEmit": True, "strict": True, "noImplicitAny": False, "target": "es2022",
                                "module": "nodenext", "moduleResolution": "nodenext", "skipLibCheck": True,
                                "types": [], "lib": ["es2023", "dom"], "allowJs": False},
           "include": ["*.ts"]}
    (dirpath / "tsconfig.json").write_text(json.dumps(cfg))
    r = subprocess.run([str(HERE / "node_modules/.bin/tsc"), "-p", str(dirpath)], capture_output=True, text=True, cwd=HERE)
    errs = collections.defaultdict(list)
    for line in r.stdout.splitlines():
        m = re.match(r"^(\S+?\.ts)\((\d+),(\d+)\): error (TS\d+): (.*)$", line)
        if m:
            errs[pathlib.Path(m.group(1)).name].append((int(m.group(2)), m.group(4), m.group(5)))
    return errs


def prepare(code):
    """Turn a sample into a module: drop relative imports, keep the names they bring in."""
    names, keep = [], []
    for line in code.split("\n"):
        m = re.match(r'^\s*import\s+(type\s+)?(.*?)\s+from\s+["\'](\.[^"\']*)["\'];?\s*$', line)
        if m:
            spec = m.group(2)
            for part in re.findall(r"\{([^}]*)\}", spec):
                for n in part.split(","):
                    n = n.strip().split(" as ")[-1].strip()
                    if n and n != "inngest" and not n.startswith("type "):
                        names.append(n)
            default = re.match(r"^\s*([A-Za-z_$][\w$]*)\s*(,|$)", spec)
            if default and default.group(1) != "inngest":
                names.append(default.group(1))
            star = re.search(r"\*\s+as\s+([\w$]+)", spec)
            if star:
                names.append(star.group(1))
            continue
        keep.append(line)
    body = "\n".join(keep)
    if re.search(r"^\s*(export\s+)?const\s+inngest\s*=", body, re.M):
        prelude = 'import { Inngest } from "inngest";\n'
    else:
        prelude = PRELUDE
    if re.search(r'^\s*import\s+\{[^}]*\bInngest\b[^}]*\}\s+from\s+["\']inngest["\']', body, re.M):
        prelude = prelude.replace('import { Inngest } from "inngest";\n', "")
    return prelude, sorted(set(names)), body


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(HERE.parent.parent / "check" / "website"))
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--out", default=str(HERE / "compile_all_results.json"))
    a = ap.parse_args()
    root = pathlib.Path(a.root)
    if a.all:
        files = sorted((root / "pages/docs").rglob("*.mdx"))
    else:
        files = [root / l.strip() for l in open(HERE.parent.parent / "check" / "pages.txt") if l.strip()]
    gone = scan.redirected_pages(root)
    files = [f for f in files if not scan.skipped(str(f.relative_to(root))) and str(f.relative_to(root)) not in gone]
    samples = [b for b in scan.blocks(root, files) if b["lang"] == "typescript"]
    work = HERE / "cases" / "all"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    items = {}
    for i, b in enumerate(samples):
        prelude, names, body = prepare(b["code"])
        items[f"s{i:04d}.ts"] = {"b": b, "prelude": prelude, "declared": set(names), "modules": set(), "body": body}

    def write(name, it):
        decl = "".join(f"declare const {n}: any;\n" for n in sorted(it["declared"]))
        mods = "".join(f'declare module "{m}";\n' for m in sorted(it["modules"]))
        (work / name).write_text(it["prelude"] + decl + it["body"] + "\nexport {};\n")
        if mods:
            (work / (name[:-3] + ".mods.d.ts")).write_text(mods)

    for n, it in items.items():
        write(n, it)
    # Pass 0: tsc skips type checking for the whole program while any file has a
    # syntax error, so fragments that don't parse are set aside first.
    unparsable_names = set()
    for _ in range(3):
        bad = {n for n, e in tsc(work).items() if any(c.startswith("TS1") for _, c, _ in e)}
        if not bad:
            break
        for n in bad:
            unparsable_names.add(n)
            (work / n).unlink()
            mods = work / (n[:-3] + ".mods.d.ts")
            if mods.exists():
                mods.unlink()
    total = len(items)
    for n in unparsable_names:
        items.pop(n)
    for rnd in range(6):
        errs = tsc(work)
        changed = False
        for n, it in items.items():
            for _, code, msg in errs.get(n, []):
                m = re.search(r"Cannot find name '([\w$]+)'", msg) or re.search(r"Did you mean '[\w$]+'\?", msg) and re.search(r"Cannot find name '([\w$]+)'", msg)
                if code in ("TS2304", "TS2552") and m and m.group(1) not in it["declared"] and m.group(1) not in HANDLER_NAMES:
                    it["declared"].add(m.group(1)); changed = True
                mm = re.search(r"Cannot find module '([^']+)'", msg)
                if code == "TS2307" and mm and not mm.group(1).startswith(".") and mm.group(1) not in it["modules"] and not mm.group(1).startswith(SDK_PKGS):
                    it["modules"].add(mm.group(1)); changed = True
        if not changed:
            break
        for n, it in items.items():
            write(n, it)
    errs = tsc(work)
    report, unparsable, clean = [], len(unparsable_names), 0
    for n, it in items.items():
        e = errs.get(n, [])
        if any(code.startswith("TS1") for _, code, _ in e):
            unparsable += 1
            continue
        real = [(l, c, m) for l, c, m in e if c not in NOISE
                or (c in ("TS2304", "TS2552") and re.search(r"Cannot find name '(%s)'" % "|".join(HANDLER_NAMES), m))]
        if not real:
            clean += 1
            continue
        report.append({"file": it["b"]["file"], "line": it["b"]["line"], "case": n,
                       "errors": [f"{c}: {m}" for _, c, m in real]})
    res = {"samples": total, "compiled_clean": clean, "not_parsable_as_a_program": unparsable,
           "with_errors": len(report), "pages_with_errors": len({r["file"] for r in report}), "report": report}
    json.dump(res, open(a.out, "w"), indent=1)
    print(json.dumps({k: v for k, v in res.items() if k != "report"}, indent=1))
    for r in report:
        print(f"{r['file']}:{r['line']} ({r['case']})")
        for e in r["errors"][:3]:
            print("    " + e[:180])


if __name__ == "__main__":
    main()
