#!/usr/bin/env python3
"""Audit saved public SuperDial pages for share-preview and head-tag problems.
Usage: python3 audit.py --html-dir DIR [--out OUT]
Reads saved HTML only; makes no network requests (see README, Method, for how pages were fetched)."""
import argparse, glob, json, os, re, html
def tag(h, pat):
    return re.findall(pat, h, re.S | re.I)
def meta_content(h, key):
    out = []
    for m in re.finditer(r'<meta\b[^>]*>', h, re.I):
        t = m.group(0)
        if re.search(r'(?:property|name)\s*=\s*["\']%s["\']' % re.escape(key), t, re.I):
            c = re.search(r'content\s*=\s*"([^"]*)"|content\s*=\s*\'([^\']*)\'', t, re.I)
            out.append(html.unescape((c.group(1) or c.group(2) or '')) if c else '')
    return out
def audit_page(h):
    r = {}
    title = tag(h, r'<title[^>]*>(.*?)</title>')
    r['title'] = html.unescape(title[0]).strip() if title else None
    can = tag(h, r'<link\b[^>]*rel="canonical"[^>]*>')
    r['canonical'] = bool(can)
    desc = meta_content(h, 'description')
    r['meta_description'] = bool(desc and desc[0].strip())
    for k in ('og:title', 'og:description', 'og:image', 'og:url', 'twitter:card'):
        v = meta_content(h, k)
        r[k.replace(':', '_')] = bool(v and v[0].strip())
    r['h1_count'] = len(re.findall(r'<h1\b', h, re.I))
    r['noindex'] = any('noindex' in c.lower() for c in meta_content(h, 'robots'))
    body = re.sub(r'<script.*?</script>|<style.*?</style>', '', h, flags=re.S | re.I)
    r['img_no_alt_attr'] = len(re.findall(r'<img\b(?![^>]*\balt\s*=)[^>]*>', body, re.I))
    r['visible_template_leftovers'] = len(re.findall(r'\{\{.*?\}\}|lorem ipsum', re.sub(r'<[^>]+>', ' ', body), re.I))
    return r
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--html-dir', required=True)
    ap.add_argument('--out', default=None)
    a = ap.parse_args()
    pages = {}
    for f in sorted(glob.glob(os.path.join(a.html_dir, '*.html'))):
        pages[os.path.basename(f)[:-5]] = audit_page(open(f, encoding='utf-8').read())
    groups = {'for': [k for k in pages if k.startswith('for_')], 'other': [k for k in pages if not k.startswith('for_')]}
    summary = {}
    for g, keys in groups.items():
        n = len(keys)
        s = {'pages': n}
        for field in ('og_title', 'og_description', 'og_image', 'og_url', 'twitter_card', 'meta_description', 'canonical'):
            s['missing_' + field] = sum(1 for k in keys if not pages[k][field])
        s['no_single_h1'] = sum(1 for k in keys if pages[k]['h1_count'] != 1)
        s['noindex'] = sum(1 for k in keys if pages[k]['noindex'])
        s['img_no_alt_attr'] = sum(pages[k]['img_no_alt_attr'] for k in keys)
        s['template_leftovers'] = sum(pages[k]['visible_template_leftovers'] for k in keys)
        summary[g] = s
    res = {'summary': summary, 'pages': pages}
    print(json.dumps(summary, indent=2))
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        json.dump(res, open(os.path.join(a.out, 'results.json'), 'w'), indent=2)
if __name__ == '__main__':
    main()
