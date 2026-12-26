"""Fix two head-tag problems in built Dremio docs pages, in place or into a copy.

usage: python3 fix/fix_meta.py SRC_DIR OUT_DIR --image https://docs.dremio.com/<an image that exists>

1. og:image and twitter:image name /img/docusaurus-social-card.jpg, which returns 404.
   They are pointed at --image instead. Nothing is guessed: without --image this part is skipped.
2. name="description" and og:description hold the "Categories: ..." line (function pages)
   or a Markdown heading ("# Dremio Enterprise Documentation", home page). They get the
   page's own first sentence (function pages) or the heading text without "# ".

Only the content="..." value of those tags changes. Every other byte of the page is left
as it was, and a page that doesn't look as expected (no head, no summary paragraph) keeps
the tags it has."""
import os, sys, re, html, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from meta import metas, summary

BROKEN_IMAGE = '/img/docusaurus-social-card.jpg'


def set_content(tag, value):
    v = html.escape(value, quote=True)
    return re.sub(r'(content\s*=\s*)("[^"]*"|\'[^\']*\')', lambda m: m.group(1) + '"' + v + '"', tag, count=1)


def new_description(page, current):
    if current.startswith('Categories'):
        return summary(page)
    if current.startswith('# '):
        return current[2:].strip() or None
    return None


def fix_page(page, image=None):
    edits = []
    desc = None
    for s, e, key, content in metas(page):
        new = None
        if key in ('og:image', 'twitter:image') and image and content.endswith(BROKEN_IMAGE):
            new = image
        elif key in ('description', 'og:description', 'twitter:description'):
            if desc is None:
                desc = new_description(page, content) or ''
            if desc and (content.startswith('Categories') or content.startswith('# ')):
                new = desc
        if new is not None and new != content:
            edits.append((s, e, set_content(page[s:e], new)))
    for s, e, t in reversed(edits):
        page = page[:s] + t + page[e:]
    return page, len(edits)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('out')
    ap.add_argument('--image', help='absolute URL of an existing share image')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    total = 0
    for name in sorted(os.listdir(a.src)):
        if not name.endswith('.html'):
            continue
        page = open(os.path.join(a.src, name), encoding='utf-8', newline='').read()
        fixed, n = fix_page(page, a.image)
        open(os.path.join(a.out, name), 'w', encoding='utf-8', newline='').write(fixed)
        total += n
    print(f'{total} tags changed')


if __name__ == '__main__':
    main()
