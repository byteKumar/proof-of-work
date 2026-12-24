"""Tests for fix/fix_links.py and audit/linklib.py.

usage: python3 tests/test_fix.py .cache/live .cache/fixed
Runs a small known-bad sample first (it must be caught and fixed, or the run fails),
then checks every saved bundle."""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'audit')); sys.path.insert(0, os.path.join(HERE, '..', 'fix'))
from linklib import SITE, LINK, iter_links, classify, load_sitemap_urls, sitemap_raw_urls, norm
from fix_links import Fixer

failures = 0; checks = 0
def ok(cond, msg):
    global failures, checks
    checks += 1
    if not cond:
        failures += 1; print('FAIL', msg)

# 1. Known-bad sample: every bad link here must be flagged and fixed exactly.
SITEMAP = """<urlset><url><loc>https://motherduck.com/docs/key-tasks/dives/</loc></url>
<url><loc>https://motherduck.com/docs/getting-started/sample-data-queries/datasets/</loc></url>
<url><loc>https://motherduck.com/docs/getting-started/sample-data-queries/hacker-news/</loc></url>
<url><loc>https://motherduck.com/docs/key-tasks/sharing-data/</loc></url>
<url><loc>https://motherduck.com/docs/key-tasks/sharing-data/secure-views/</loc></url></urlset>"""
BUNDLE_URL = SITE + '/docs/getting-started/sample-data-queries/llms-full.txt'
SAMPLE = """Source: https://motherduck.com/docs/getting-started/sample-data-queries/hacker-news

See [Dives](/key-tasks/dives/) and [datasets](./datasets.mdx) and [Schema](#schema).
Sharing: [overview](/key-tasks/sharing-data/sharing-data.mdx), [views](../../key-tasks/sharing-data/secure-views.md#setup).
Keep: [ext](https://duckdb.org/docs/), [img](./img/a.png), [gone](/no/such/page/).
```sql
-- [not a link](/key-tasks/dives/)
SELECT 1;
```
Source: https://motherduck.com/docs/key-tasks/sharing-data/sharing-data
Back to [secure views](./secure-views.md).
"""
EXPECT = {
    '/key-tasks/dives/': 'https://motherduck.com/docs/key-tasks/dives/',
    './datasets.mdx': 'https://motherduck.com/docs/getting-started/sample-data-queries/datasets/',
    '#schema': 'https://motherduck.com/docs/getting-started/sample-data-queries/hacker-news/#schema',
    '/key-tasks/sharing-data/sharing-data.mdx': 'https://motherduck.com/docs/key-tasks/sharing-data/',
    '../../key-tasks/sharing-data/secure-views.md#setup': 'https://motherduck.com/docs/key-tasks/sharing-data/secure-views/#setup',
    './secure-views.md': 'https://motherduck.com/docs/key-tasks/sharing-data/secure-views/',
}
sm = load_sitemap_urls(SITEMAP)
flagged = {t for _, _, _, t, _ in iter_links(SAMPLE) if classify(t, BUNDLE_URL, sm)[2] == 'dead'}
for t in ['/key-tasks/dives/', './datasets.mdx', '/key-tasks/sharing-data/sharing-data.mdx', '/no/such/page/', './secure-views.md']:
    ok(t in flagged, f'audit must flag known-bad link {t}')
ok('https://duckdb.org/docs/' not in flagged, 'external link must not be flagged')
fx = Fixer(sitemap_raw_urls(SITEMAP))
fixed, st = fx.fix_text(SAMPLE)
got = {}
for k, v in zip([m.group(1) for m in LINK.finditer(SAMPLE)], [m.group(1) for m in LINK.finditer(fixed)]):
    got.setdefault(k, v)  # first occurrence; the fenced copy comes later
for k, v in EXPECT.items():
    ok(got.get(k) == v, f'sample: {k} -> {got.get(k)} (want {v})')
for k in ['https://duckdb.org/docs/', './img/a.png', '/no/such/page/']:
    ok(got.get(k) == k, f'sample: {k} must stay as is, got {got.get(k)}')
ok('-- [not a link](/key-tasks/dives/)' in fixed, 'code fences must be untouched')
ok('Source: https://motherduck.com/docs/key-tasks/sharing-data\n' in fixed, 'file-path Source line rewritten to the page URL')
ok(fx.fix_text(fixed)[0] == fixed, 'sample: running the fix twice changes nothing')
known_bad_caught = failures == 0
print(f'known-bad sample: {"caught and fixed" if known_bad_caught else "NOT caught"} ({checks} checks)')
if not known_bad_caught:
    sys.exit(1)

# 2. Every saved bundle.
live, out = sys.argv[1], sys.argv[2]
real_sm_raw = sitemap_raw_urls(open(os.path.join(live, 'docs/sitemap.xml')).read())
real_sm = {norm(u) for u in real_sm_raw}
fx = Fixer(real_sm_raw)
n = 0; changed_links = 0
strip = lambda t: LINK.sub('](_)', re.sub(r'^Source: \S+', 'Source: _', t, flags=re.M))
for dp, _, files in os.walk(live):
    for f in files:
        if f not in ('llms.txt', 'llms-full.txt'):
            continue
        n += 1
        rel = os.path.relpath(os.path.join(dp, f), live)
        before = open(os.path.join(live, rel), encoding='utf-8').read()
        after = open(os.path.join(out, rel), encoding='utf-8').read()
        ok(fx.fix_text(before)[0] == after, f'{rel}: fixed copy matches fix_links output')
        ok(strip(before) == strip(after), f'{rel}: only link targets and Source lines differ')
        ok(fx.fix_text(after)[0] == after, f'{rel}: idempotent')
        for b, a2 in zip(LINK.finditer(before), LINK.finditer(after)):
            if b.group(1) != a2.group(1):
                changed_links += 1
                ok(norm(a2.group(1)) in real_sm, f'{rel}: rewritten target {a2.group(1)} is a real page')
print(f'{n} bundles, {changed_links} links rewritten, {checks} checks, {failures} failures')
sys.exit(1 if failures else 0)
