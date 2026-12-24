"""Rewrite the links inside MotherDuck's docs bundles (llms.txt / llms-full.txt) to the
real page URLs, using only the bundle itself and docs/sitemap.xml.

Why: each bundle concatenates many doc pages, but the links keep the form they had in
the page's source file ("/key-tasks/dives/", "./datasets.mdx", "../sharing-data.md").
Read from the bundle's own URL, those resolve to pages that don't exist.

How it stays safe:
- Only the target inside "](...)" changes, and only when exactly one real page (a URL
  listed in the sitemap) matches. Everything else is left byte for byte.
- Links inside fenced code blocks, full URLs, mailto:, images and other files are never
  touched. A link that matches no page, or more than one, is left as it was and counted.
- "Source:" lines that name a file path (".../sharing-data/sharing-data",
  ".../index") are rewritten to the page URL, again only on an exact sitemap match.

usage (post-build step, no source changes needed):
  python3 fix/fix_links.py IN_DIR OUT_DIR [--sitemap IN_DIR/docs/sitemap.xml]
"""
import os, re, sys, json, posixpath, shutil, argparse
from urllib.parse import urlparse
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'audit'))
from linklib import SITE, LINK, FENCE, SOURCE, ASSET, norm, sitemap_raw_urls

DOCS = '/docs/'

def _doc_path(url):
    """'https://motherduck.com/docs/a/b' -> 'a/b' (None if not under /docs/)."""
    p = urlparse(url).path
    if not p.startswith(DOCS):
        return None
    return p[len(DOCS):].strip('/')

def _candidates(path):
    """File-style path -> page paths to try, most literal first."""
    path = re.sub(r'\.mdx?$', '', path.strip('/'))
    segs = [s for s in path.split('/') if s]
    out = [segs]
    if segs and segs[-1] == 'index':
        out.append(segs[:-1])
    if len(segs) >= 2 and segs[-1] == segs[-2]:
        out.append(segs[:-1])
    return ['/'.join(s) for s in out]

class Fixer:
    def __init__(self, sitemap_urls):
        # norm(url) -> url exactly as the sitemap writes it
        self.pages = {}
        for u in sitemap_urls:
            self.pages.setdefault(norm(u), u)

    def page(self, path):
        hits = set()
        for c in _candidates(path):
            u = self.pages.get(norm(SITE + DOCS + c))
            if u:
                hits.add(u)
        return hits

    def resolve(self, target, source):
        """Return (new_target or None, reason)."""
        if target.startswith(('http://', 'https://', 'mailto:', 'tel:', '//')):
            return None, 'skip'
        path, _, frag = target.partition('#')
        frag = '#' + frag if frag else ''
        if ASSET.search(path) or '(' in target:
            return None, 'skip'
        if path == '':
            if not source:
                return None, 'no-source'
            hits = self.page(_doc_path(source) or '')
            return (hits.pop() + frag, 'fixed') if len(hits) == 1 else (None, 'unresolved')
        if path.startswith(DOCS):
            hits = self.page(path[len(DOCS):])
        elif path.startswith('/'):
            hits = self.page(path)
        else:
            if not source or _doc_path(source) is None:
                return None, 'no-source'
            sp = _doc_path(source)
            bases = {posixpath.dirname(sp), sp}  # page file, or the folder's index file
            hits = set()
            for b in bases:
                joined = posixpath.normpath(posixpath.join(b, path))
                if joined.startswith('..'):
                    continue
                hits |= self.page(joined)
        if len(hits) == 1:
            return hits.pop() + frag, 'fixed'
        return None, ('ambiguous' if hits else 'unresolved')

    def fix_text(self, text):
        stats = {'fixed': 0, 'unresolved': 0, 'ambiguous': 0, 'sourceFixed': 0}
        out = []
        in_fence = False
        source = None
        for line in text.split('\n'):
            if FENCE.match(line):
                in_fence = not in_fence
                out.append(line); continue
            if in_fence:
                out.append(line); continue
            m = SOURCE.match(line)
            if m:
                source = m.group(1)
                if norm(source) not in self.pages and _doc_path(source) is not None:
                    hits = self.page(_doc_path(source))
                    if len(hits) == 1:
                        new = hits.pop()
                        line = line.replace(source, new.rstrip('/'), 1)  # Source lines are written without the slash
                        stats['sourceFixed'] += 1
                out.append(line); continue
            def sub(lm):
                new, why = self.resolve(lm.group(1), source)
                if why in stats:
                    stats[why] += 1
                return '](' + new + ')' if new else lm.group(0)
            out.append(LINK.sub(sub, line))
        return '\n'.join(out), stats

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('in_dir'); ap.add_argument('out_dir')
    ap.add_argument('--sitemap', default=None)
    a = ap.parse_args()
    sm_path = a.sitemap or os.path.join(a.in_dir, 'docs/sitemap.xml')
    fx = Fixer(sitemap_raw_urls(open(sm_path).read()))
    total = {}
    for dp, _, files in os.walk(a.in_dir):
        for f in files:
            src = os.path.join(dp, f)
            dst = os.path.join(a.out_dir, os.path.relpath(src, a.in_dir))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if f in ('llms.txt', 'llms-full.txt'):
                text = open(src, encoding='utf-8').read()
                new, st = fx.fix_text(text)
                open(dst, 'w', encoding='utf-8').write(new)
                for k, v in st.items():
                    total[k] = total.get(k, 0) + v
            else:
                shutil.copyfile(src, dst)
    print(json.dumps(total))

if __name__ == '__main__':
    main()
