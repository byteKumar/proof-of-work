"""Shared helpers: read and rewrite the head tags of a built Docusaurus page.

Works on the HTML exactly as the server sends it: attributes in any order,
single or double quotes, with or without a closing "/>"."""
import re, html

TAG = re.compile(r'<meta\b[^>]*>', re.I)
ATTR = re.compile(r'([\w:-]+)\s*=\s*("([^"]*)"|\'([^\']*)\')')


def attrs(tag):
    return {m.group(1).lower(): (m.group(3) if m.group(3) is not None else m.group(4)) for m in ATTR.finditer(tag)}


def head_of(page):
    end = page.lower().find('</head>')
    return page[:end] if end >= 0 else ''


def metas(page):
    """[(start, end, key, content)] for name=/property= meta tags inside <head>."""
    out = []
    h = head_of(page)
    for m in TAG.finditer(h):
        a = attrs(m.group(0))
        key = a.get('property') or a.get('name')
        if key and 'content' in a:
            out.append((m.start(), m.end(), key.lower(), html.unescape(a['content'])))
    return out


def get(page, key):
    vals = [c for _, _, k, c in metas(page) if k == key]
    return vals[0] if vals else None


def summary(page):
    """First sentence of the paragraph right after the page's <h1> header, or None.

    Docusaurus takes the first paragraph of the Markdown as the description. On the
    function pages that paragraph is the "Categories: ..." line above the title, so
    the real one-line summary is the first <p> after </header>."""
    i = page.find('theme-doc-markdown')
    if i < 0:
        return None
    j = page.find('</header>', i)
    if j < 0:
        return None
    m = re.match(r'\s*<p>(.*?)</p>', page[j + len('</header>'):], re.S)
    if not m:
        return None
    text = html.unescape(re.sub(r'<[^>]+>', '', m.group(1)))
    text = re.sub(r'\s+', ' ', text).strip()
    if not text or text.startswith('Categories'):
        return None
    s = re.match(r'(.+?[.!?])(\s|$)', text)
    text = s.group(1) if s else text
    if len(text) > 160:
        text = text[:157].rsplit(' ', 1)[0] + '...'
    return text
