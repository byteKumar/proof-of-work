"""Scan Inngest docs code samples against the current SDKs.

Python blocks: parsed, then every `inngest` import, attribute and keyword argument
is resolved against the installed `inngest` package (pip install inngest==0.5.21).
TypeScript/JavaScript blocks: checked for the APIs the v3-to-v4 migration guide says
were removed (inngest@4.28.1). Pages under reference/typescript/v3/ and */migrations/
are skipped, because they show old APIs on purpose.

Usage: python scan.py [--all] [--root website] [--out results.json]
  default: only the pages in pages.txt; --all: every page under pages/docs
"""
import argparse, ast, importlib, inspect, json, pathlib, re, textwrap

FENCE = re.compile(r"^(\s*)```([A-Za-z]+)\b(.*)$")
PY = {"py", "python"}
TS = {"ts", "typescript", "tsx", "js", "javascript"}


def blocks(root, files):
    for f in files:
        rel = str(f.relative_to(root))
        lines = f.read_text(encoding="utf-8").split("\n")
        i = 0
        while i < len(lines):
            m = FENCE.match(lines[i])
            if m and m.group(2).lower() in PY | TS:
                indent, lang, start, body = m.group(1), m.group(2).lower(), i + 1, []
                i += 1
                while i < len(lines) and not re.match(r"^\s*```\s*$", lines[i]):
                    l = lines[i]
                    body.append(l[len(indent):] if l.startswith(indent) else l.lstrip())
                    i += 1
                code = "\n".join(body)
                if not code.strip().startswith("!snippet"):
                    yield {"file": rel, "line": start + 1, "lang": "python" if lang in PY else "typescript", "code": code}
            i += 1


def skipped(rel):
    return "/reference/typescript/v3/" in "/" + rel or "/migrations/" in rel


def redirected_pages(root):
    """Docs pages that readers never see: redirects.mjs sends their URL elsewhere (308).
    Read as text (the pairs are string literals); nothing from the repository is run."""
    f = root / "redirects.mjs"
    if not f.exists():
        return set()
    pairs = re.findall(r'\[\s*"(/docs[^"]*)"\s*,\s*"([^"]+)"\s*,?\s*\]', f.read_text(encoding="utf-8"))
    out = set()
    for src, _ in pairs:
        base = "pages" + src.rstrip("/")
        out |= {base + ".mdx", base + "/index.mdx"}
    return out


# ---------- Python ----------
def parse_py(code):
    """Parse a sample. Docs often elide bodies with '# ...'; those get a 'pass'."""
    for _ in range(40):
        try:
            return ast.parse(code), None
        except SyntaxError as e:
            if "expected an indented block" in e.msg and e.lineno:
                ln = code.split("\n")
                prev = e.lineno - 2
                while prev >= 0 and not ln[prev].rstrip().endswith(":"):
                    prev -= 1
                ind = len(ln[prev]) - len(ln[prev].lstrip()) + 4
                ln.insert(prev + 1, " " * ind + "pass")
                code = "\n".join(ln)
                continue
            if "unexpected indent" in e.msg:
                code2 = textwrap.dedent(code)
                if code2 != code:
                    code = code2
                    continue
            if "outside async function" in e.msg:
                code = "async def _sample():\n" + textwrap.indent(code, "    ")
                continue
            return None, f"SyntaxError: {e.msg} (sample line {e.lineno})"
    return None, "SyntaxError: could not repair"


def resolve(name):
    parts = name.split(".")
    try:
        obj = importlib.import_module(parts[0])
    except Exception as e:
        return None, f"cannot import {parts[0]}: {e}"
    path = parts[0]
    for p in parts[1:]:
        if hasattr(obj, p):
            obj, path = getattr(obj, p), path + "." + p
            continue
        try:
            obj, path = importlib.import_module(path + "." + p), path + "." + p
            continue
        except ModuleNotFoundError:
            return None, f"No module or attribute named '{path}.{p}'"
    return obj, None


def dotted(n):
    if isinstance(n, ast.Name):
        return n.id
    if isinstance(n, ast.Attribute):
        b = dotted(n.value)
        return b + "." + n.attr if b else None
    return None


SIGNATURE = re.compile(r"^\s*[\w.]+\(\s*\n(\s+\w+\s*:\s*[^\n]+\n)+\s*\)\s*->\s*[^\n]+\s*$")


def check_py(code):
    if SIGNATURE.match(code):
        return []  # a signature listing on a reference page, not meant to run
    tree, err = parse_py(code)
    if tree is None:
        return [err]
    out, aliases = [], {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] == "inngest":
                    _, e = resolve(a.name)
                    if e:
                        out.append(f"import {a.name}: {e}")
                    aliases[a.asname or "inngest"] = a.name if a.asname else "inngest"
        if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == "inngest":
            for a in node.names:
                _, e = resolve(node.module + "." + a.name)
                if e:
                    out.append(f"from {node.module} import {a.name}: {e}")
                else:
                    aliases[a.asname or a.name] = node.module + "." + a.name
    for node in ast.walk(tree):
        if isinstance(node, (ast.Attribute, ast.Call)):
            target = node.func if isinstance(node, ast.Call) else node
            d = dotted(target)
            if not d or d.split(".")[0] not in aliases:
                continue
            full = aliases[d.split(".")[0]] + d[len(d.split(".")[0]):]
            obj, e = resolve(full)
            if e:
                out.append(f"{full}: {e}")
                continue
            if isinstance(node, ast.Call):
                try:
                    if inspect.isclass(obj) and hasattr(obj, "model_fields"):
                        params, varkw = set(obj.model_fields), False
                    else:
                        sig = inspect.signature(obj)
                        params = set(sig.parameters)
                        varkw = any(p.kind == p.VAR_KEYWORD for p in sig.parameters.values())
                except (TypeError, ValueError):
                    continue
                for kw in node.keywords:
                    if kw.arg and kw.arg not in params and not varkw:
                        out.append(f"{full}() has no keyword '{kw.arg}'")
    return sorted(set(out))


# ---------- TypeScript ----------
def call_args(code, name):
    for m in re.finditer(r"(?<![\w.])" + re.escape(name) + r"\(", code):
        j, depth, args, cur, quote = m.end(), 0, [], "", None
        while j < len(code):
            ch = code[j]
            if quote:
                cur += ch
                if ch == "\\":
                    cur += code[j + 1:j + 2]
                    j += 2
                    continue
                if ch == quote:
                    quote = None
            elif ch in "\"'`":
                quote, cur = ch, cur + ch
            elif ch in "([{":
                depth, cur = depth + 1, cur + ch
            elif ch in ")]}":
                if depth == 0:
                    args.append(cur)
                    break
                depth, cur = depth - 1, cur + ch
            elif ch == "," and depth == 0:
                args.append(cur)
                cur = ""
            else:
                cur += ch
            j += 1
        yield [a for a in args if a.strip()]


def check_ts(code):
    out = []
    for args in call_args(code, "inngest.createFunction"):
        if len(args) >= 3:
            out.append("createFunction(options, trigger, handler): v4 takes (options, handler) with the trigger in options.triggers")
    if re.search(r"\bevent\.user\b", code):
        out.append("event.user was removed in v4 (fields move into event.data)")
    if re.search(r"new\s+EventSchemas\s*\(", code):
        out.append("EventSchemas was removed in v4")
    if re.search(r"\bserveHost\b", code):
        out.append("serveHost was renamed serveOrigin in v4")
    if re.search(r"\blogLevel\s*:", code):
        out.append("logLevel option was removed in v4")
    if re.search(r"streaming\s*:\s*[\"'](allow|force)[\"']", code):
        out.append("streaming is a boolean in v4")
    if "rewriteGatewayEndpoint" in code:
        out.append("rewriteGatewayEndpoint was removed in v4")
    for args in call_args(code, "step.invoke"):
        if len(args) >= 2 and re.search(r"function\s*:\s*[\"'`]", args[1]):
            out.append("step.invoke no longer accepts a string function ID in v4")
    for args in call_args(code, "inngest.send"):
        if len(args) == 2 and re.match(r"\s*[\"'`]", args[0]):
            out.append('inngest.send("name", payload) two-argument form')
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(pathlib.Path(__file__).parent / "website"))
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    root = pathlib.Path(a.root)
    if a.all:
        files = sorted((root / "pages/docs").rglob("*.mdx"))
    else:
        names = [l.strip() for l in open(pathlib.Path(__file__).parent / "pages.txt") if l.strip()]
        files = [root / n for n in names]
    gone = redirected_pages(root)
    files = [f for f in files if not skipped(str(f.relative_to(root)))]
    redirected = [f for f in files if str(f.relative_to(root)) in gone]
    files = [f for f in files if str(f.relative_to(root)) not in gone]
    findings, counts, pages = [], {"python": 0, "typescript": 0}, set()
    for b in blocks(root, files):
        counts[b["lang"]] += 1
        pages.add(b["file"])
        problems = check_py(b["code"]) if b["lang"] == "python" else check_ts(b["code"])
        for p in problems:
            findings.append({"file": b["file"], "line": b["line"], "lang": b["lang"], "problem": p})
    broken = sorted({(f["file"], f["line"]) for f in findings})
    res = {
        "inngest_python": importlib.import_module("inngest")._internal.const.VERSION,
        "redirects_file": (root / "redirects.mjs").exists(),
        "redirected_pages_skipped": len(redirected),
        "pages_scanned": len(pages),
        "blocks_scanned": counts,
        "broken_blocks": len(broken),
        "broken_pages": len({f for f, _ in broken}),
        "findings": findings,
    }
    print(json.dumps({k: v for k, v in res.items() if k != "findings"}, indent=1))
    for f in findings:
        print(f"  {f['file']}:{f['line']} [{f['lang']}] {f['problem']}")
    if a.out:
        json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
