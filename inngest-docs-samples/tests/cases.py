"""Pull the code blocks fix.patch changes out of the original and the fixed pages.

Original pages: check/website/ (from check/download.sh). Fixed pages: the same files
with fix.patch applied (check/website-fixed/, from tests/make_fixed.sh). Blocks are
paired by their position among the TypeScript blocks of the same page.
"""
import pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
CHECK = HERE.parent / "check"
sys.path.insert(0, str(CHECK))
import scan  # noqa: E402

BEFORE = CHECK / "website"
AFTER = CHECK / "website-fixed"


def changed_ts_blocks():
    names = [l.strip() for l in open(CHECK / "pages.txt") if l.strip()]
    out = []
    for rel in names:
        b = [x for x in scan.blocks(BEFORE, [BEFORE / rel]) if x["lang"] == "typescript"]
        a = [x for x in scan.blocks(AFTER, [AFTER / rel]) if x["lang"] == "typescript"]
        assert len(a) == len(b), f"{rel}: block count changed"
        for i, (x, y) in enumerate(zip(b, a)):
            if x["code"] != y["code"]:
                out.append((rel, i, x["line"], x["code"], y["code"]))
    return out
