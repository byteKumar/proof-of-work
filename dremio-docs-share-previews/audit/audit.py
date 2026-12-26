"""Audit saved Dremio docs pages: share-preview image, search description, headings, examples.

usage: python3 audit/audit.py PAGES_DIR [--out audit/results.json] [--report audit/REPORT.md]

PAGES_DIR holds the pages saved by download.py (or fixed copies from fix/fix_meta.py)
and assets_status.json with the HTTP status of the share image."""
import os, sys, re, json, html, argparse
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'fix'))
from meta import get


def code_blocks(page):
    i, j = page.find('theme-doc-markdown'), page.find('</article>')
    body = page[i:j] if i >= 0 else ''
    out = []
    for pre in re.findall(r'<pre[^>]*>(.*?)</pre>', body, re.S):
        t = re.sub(r'</span><span class="token-line"', '\n<span', pre)
        t = html.unescape(re.sub(r'<[^>]+>', '', re.sub(r'<br\s*/?>', '\n', t)))
        out.append(re.sub(r'\s+', ' ', t).strip())
    return out


def check(name, page, status):
    img = get(page, 'og:image')
    timg = get(page, 'twitter:image')
    desc = get(page, 'description') or ''
    ogd = get(page, 'og:description') or ''
    blocks = code_blocks(page)
    dupes = sorted({b for b in blocks if blocks.count(b) > 1})
    leftovers = sorted({m for b in blocks for m in re.findall(r'(?<![<\w-])[a-z]+-name>', b)})
    i = page.find('theme-doc-markdown')
    h1 = len(re.findall(r'<h1\b', page[i:])) if i >= 0 else len(re.findall(r'<h1\b', page))
    return {
        'page': name,
        'og_image': img, 'og_image_status': status.get(img),
        'twitter_image': timg, 'twitter_image_status': status.get(timg),
        'share_image_broken': bool(img) and status.get(img) == 404 or bool(timg) and status.get(timg) == 404,
        'description': desc, 'og_description': ogd,
        'description_is_category_line': desc.startswith('Categories'),
        'description_is_markdown_heading': desc.startswith('# '),
        'h1_count': h1,
        'duplicate_examples': dupes,
        'broken_placeholders': leftovers,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pages')
    ap.add_argument('--out', default=None)
    ap.add_argument('--report', default=None)
    a = ap.parse_args()
    status = json.load(open(os.path.join(a.pages, 'assets_status.json')))
    rows = []
    for name in sorted(os.listdir(a.pages)):
        if name.endswith('.html'):
            rows.append(check(name[:-5], open(os.path.join(a.pages, name), encoding='utf-8').read(), status))
    if not rows:
        sys.exit('no pages found in ' + a.pages)
    fn = [r for r in rows if r['page'] != 'home']
    descs = [r['description'] for r in fn]
    summary = {
        'pages': len(rows),
        'function_pages': len(fn),
        'share_image_broken': sum(r['share_image_broken'] for r in rows),
        'description_is_category_line': sum(r['description_is_category_line'] for r in rows),
        'description_is_markdown_heading': sum(r['description_is_markdown_heading'] for r in rows),
        'distinct_function_descriptions': len(set(descs)),
        'pages_without_one_h1': sum(r['h1_count'] != 1 for r in rows),
        'pages_with_duplicate_examples': sum(bool(r['duplicate_examples']) for r in rows),
        'pages_with_broken_placeholders': sum(bool(r['broken_placeholders']) for r in rows),
    }
    out = {'summary': summary, 'pages': rows}
    if a.out:
        json.dump(out, open(a.out, 'w'), indent=1)
    print(json.dumps(summary, indent=1))
    if a.report:
        L = ['# Audit report', '', f"{summary['pages']} pages: {summary['function_pages']} SQL function pages and the docs home page.", '',
             '| Check | Pages |', '|---|---|']
        for k, v in summary.items():
            if k not in ('pages', 'function_pages'):
                L.append(f'| {k} | {v} |')
        L += ['', '## Per page', '', '| Page | Share image status | Description | Duplicate examples | Broken placeholders |', '|---|---|---|---|---|']
        for r in rows:
            d = r['description'].replace('|', '\\|')
            L.append(f"| {r['page']} | {r['og_image_status']} | {d} | {len(r['duplicate_examples'])} | {', '.join(r['broken_placeholders'])} |")
        open(a.report, 'w').write('\n'.join(L) + '\n')


if __name__ == '__main__':
    main()
