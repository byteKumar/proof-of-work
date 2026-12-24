"""Audit the links inside MotherDuck's docs bundles (llms.txt / llms-full.txt) the way an
AI agent reads them: each link resolved against the bundle's own URL, then checked
against docs/sitemap.xml and the main sitemap.xml (no requests are made here).

usage: python3 audit/audit.py --dir .cache/live [--out audit] [--name REPORT]"""
import argparse, json, os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from linklib import SITE, iter_links, iter_sources, classify, load_sitemap_urls, norm

def bundles(root):
    for dp, _, files in os.walk(root):
        for f in files:
            if f in ('llms.txt', 'llms-full.txt'):
                full = os.path.join(dp, f)
                rel = os.path.relpath(full, root).replace(os.sep, '/')
                yield SITE + '/' + rel, full

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True)
    ap.add_argument('--out', default=None)
    ap.add_argument('--name', default='REPORT')
    a = ap.parse_args()
    sm = load_sitemap_urls(open(os.path.join(a.dir, 'docs/sitemap.xml')).read(),
                           open(os.path.join(a.dir, 'sitemap.xml')).read())
    per_bundle = {}
    totals = collections.Counter()
    by_kind = collections.Counter()
    dead_targets = collections.Counter()
    dead_pages = set()
    src_total = 0; src_dead = []
    examples = {}
    for url, path in sorted(bundles(a.dir)):
        text = open(path, encoding='utf-8').read()
        c = collections.Counter()
        for _, _, _, target, source in iter_links(text):
            kind, resolved, status = classify(target, url, sm)
            c[status] += 1; c['links'] += 1
            totals[status] += 1; totals['links'] += 1
            if status == 'dead':
                by_kind[kind] += 1
                dead_targets[norm(resolved)] += 1
                if source: dead_pages.add(source)
                examples.setdefault(kind, {'bundle': url, 'source': source, 'link': target, 'resolvesTo': resolved})
        for _, s in iter_sources(text):
            src_total += 1
            if norm(s) not in sm:
                src_dead.append({'bundle': url, 'source': s})
        per_bundle[url] = dict(c)
    pages_in_bundles = set()
    for url, path in bundles(a.dir):
        for _, s in iter_sources(open(path, encoding='utf-8').read()):
            pages_in_bundles.add(s)
    res = {
        'bundles': len(per_bundle),
        'links': totals['links'],
        'linksToMotherDuckPages': totals['ok'] + totals['dead'],
        'dead': totals['dead'],
        'ok': totals['ok'],
        'external': totals['external'],
        'assetsNotChecked': totals['asset'],
        'anchors': totals['anchor'],
        'deadByKind': dict(by_kind.most_common()),
        'distinctDeadUrls': len(dead_targets),
        'docPagesWithADeadLink': len(dead_pages),
        'docPagesInBundles': len(pages_in_bundles),
        'sourceLines': src_total,
        'sourceLinesNotInSitemap': len(src_dead),
        'examples': examples,
        'sourceExamples': src_dead[:10],
        'perBundle': per_bundle,
    }
    out = a.out or os.path.dirname(os.path.abspath(__file__))
    os.makedirs(out, exist_ok=True)
    json.dump(res, open(os.path.join(out, 'results.json'), 'w'), indent=1)
    lines = [f"# Links inside MotherDuck's docs bundles ({a.dir})", '',
             f"- Bundles read: {res['bundles']}",
             f"- Links outside code blocks: {res['links']}",
             f"- Links to motherduck.com pages: {res['linksToMotherDuckPages']}",
             f"- **Resolve to a page that isn't on the site (404): {res['dead']}** ({res['distinctDeadUrls']} distinct URLs, on {res['docPagesWithADeadLink']} of {res['docPagesInBundles']} doc pages)",
             f"- Resolve to a real page: {res['ok']}",
             f"- External links (not checked): {res['external']}; images and other files (not checked): {res['assetsNotChecked']}; in-page anchors: {res['anchors']}",
             f"- `Source:` lines: {res['sourceLines']}, of which not a real page: {res['sourceLinesNotInSitemap']}", '',
             '## Dead links by how they are written', '']
    for k, v in res['deadByKind'].items():
        e = examples[k]
        lines.append(f"- {k}: {v} (e.g. `{e['link']}` in {e['bundle']} → {e['resolvesTo']})")
    lines += ['', '## Per bundle (dead / links)', '']
    for u, c in per_bundle.items():
        lines.append(f"- {u}: {c.get('dead',0)} / {c.get('links',0)}")
    open(os.path.join(out, a.name + '.md'), 'w').write('\n'.join(lines) + '\n')
    print(json.dumps({k: res[k] for k in ('bundles','links','linksToMotherDuckPages','dead','ok','distinctDeadUrls','docPagesWithADeadLink','docPagesInBundles','sourceLines','sourceLinesNotInSitemap')}))

if __name__ == '__main__':
    main()
