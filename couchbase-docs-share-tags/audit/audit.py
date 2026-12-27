"""Count share-preview and description tags on saved Couchbase App Services docs pages.

usage: python3 audit/audit.py DIR [--out audit]   (writes results.json and REPORT.md to --out)

Reads only the <head> of each page, as the server sends it: attributes in any order,
single or double quotes, with or without a closing />."""
import os, re, sys, json, html, argparse

SITE_SUFFIX = ' | Couchbase Docs'
OG = ['og:title', 'og:description', 'og:url', 'og:type', 'og:site_name']
TAG_RX = re.compile(r'<(meta|link)\b([^>]*)>', re.I)
TITLE_RX = re.compile(r'<title\b[^>]*>(.*?)</title>', re.I | re.S)
ATTR_RX = re.compile(r'([a-zA-Z:-]+)\s*=\s*("([^"]*)"|\'([^\']*)\')')


def head_tags(doc):
    end = doc.lower().find('</head>')
    head = doc if end < 0 else doc[:end]
    tags = []
    for m in TAG_RX.finditer(head):
        attrs = {k.lower(): (v2 if v2 is not None and q.startswith('"') else v3)
                 for k, q, v2, v3 in ATTR_RX.findall(m.group(2))}
        tags.append((m.group(1).lower(), attrs, None))
    t = TITLE_RX.search(head)
    if t:
        tags.append(('title', {}, t.group(1)))
    return tags


def page_facts(doc):
    f = {'title': None, 'description': None, 'canonical': None, 'og': {}, 'twitter': {}}
    for name, attrs, inner in head_tags(doc):
        if name == 'title' and inner is not None:
            f['title'] = html.unescape(inner.strip())
        elif name == 'link' and attrs.get('rel') == 'canonical':
            f['canonical'] = attrs.get('href')
        elif name == 'meta':
            key = attrs.get('property') or attrs.get('name') or ''
            val = html.unescape(attrs.get('content', ''))
            if key == 'description':
                f['description'] = val
            elif key.startswith('og:'):
                f['og'][key] = val
            elif key.startswith('twitter:'):
                f['twitter'][key] = val
    return f


def check(f):
    """Problems on one page. Each key is a check; True means the problem is present."""
    title = f['title'] or ''
    page_title = title[:-len(SITE_SUFFIX)] if title.endswith(SITE_SUFFIX) else title
    p = {
        'no_og_tags': not f['og'],
        'no_twitter_card': 'twitter:card' not in f['twitter'],
        'no_og_title': 'og:title' not in f['og'],
        'og_title_wrong': 'og:title' in f['og'] and f['og']['og:title'] != page_title,
        'og_url_not_canonical': f['canonical'] is not None and f['og'].get('og:url') != f['canonical'],
        'og_description_differs': f['description'] is not None and f['og'].get('og:description') != f['description'],
        'no_meta_description': f['description'] is None,
    }
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dir')
    ap.add_argument('--out', default=None)
    a = ap.parse_args()
    out = a.out or os.path.dirname(os.path.abspath(__file__))
    pages = sorted(n for n in os.listdir(a.dir) if n.endswith('.html'))
    rows, totals = {}, {}
    for n in pages:
        f = page_facts(open(os.path.join(a.dir, n), encoding='utf-8', newline='').read())
        p = check(f)
        rows[n] = {'facts': f, 'problems': [k for k, v in p.items() if v]}
        for k, v in p.items():
            totals[k] = totals.get(k, 0) + int(v)
    os.makedirs(out, exist_ok=True)
    res = {'pages': len(pages), 'totals': totals, 'pages_detail': rows}
    json.dump(res, open(os.path.join(out, 'results.json'), 'w'), indent=1, sort_keys=True)
    lines = [f'# Audit of {len(pages)} pages in {os.path.basename(os.path.abspath(a.dir))}', '',
             '| Check | Pages with the problem |', '| --- | --- |']
    lines += [f'| `{k}` | {v} of {len(pages)} |' for k, v in totals.items()]
    nod = [n for n, r in rows.items() if 'no_meta_description' in r['problems']]
    lines += ['', f'Pages with no meta description ({len(nod)}):', ''] + [f'- `{n}`' for n in nod]
    open(os.path.join(out, 'REPORT.md'), 'w').write('\n'.join(lines) + '\n')
    for k, v in totals.items():
        print(f'{k}: {v} of {len(pages)}')


if __name__ == '__main__':
    main()
