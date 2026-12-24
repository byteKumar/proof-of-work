"""Shared helpers: read a MotherDuck docs bundle (llms.txt / llms-full.txt) and the
sitemaps, and find every Markdown link outside fenced code blocks."""
import re, posixpath
from urllib.parse import urljoin, urlparse

SITE = "https://motherduck.com"
LINK = re.compile(r'\]\(([^)\s]+)\)')
FENCE = re.compile(r'^\s*(```|~~~)')
SOURCE = re.compile(r'^Source: (\S+)\s*$')
ASSET = re.compile(r'\.(png|jpe?g|gif|svg|webp|mp4|webm|pdf|ico)$', re.I)

def load_sitemap_urls(*xml_texts):
    urls = set()
    for t in xml_texts:
        for u in re.findall(r'<loc>\s*([^<\s]+)\s*</loc>', t):
            urls.add(norm(u))
    return urls

def sitemap_raw_urls(*xml_texts):
    """Sitemap URLs exactly as written (trailing slash kept)."""
    out = []
    for t in xml_texts:
        out += re.findall(r'<loc>\s*([^<\s]+)\s*</loc>', t)
    return out

def norm(u):
    """Compare URLs without fragment, query or trailing slash."""
    p = urlparse(u)
    path = p.path.rstrip('/') or '/'
    return f"{p.scheme}://{p.netloc}{path}"

def iter_links(text):
    """Yield (line_no, start, end, target, source_url) for links outside code fences.
    source_url is the page named by the closest 'Source:' line above, or None."""
    in_fence = False
    source = None
    for i, line in enumerate(text.split('\n')):
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = SOURCE.match(line)
        if m:
            source = m.group(1)
            continue
        for lm in LINK.finditer(line):
            yield i, lm.start(1), lm.end(1), lm.group(1), source

def iter_sources(text):
    in_fence = False
    for i, line in enumerate(text.split('\n')):
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            m = SOURCE.match(line)
            if m:
                yield i, m.group(1)

def classify(target, bundle_url, sitemap):
    """How an agent reading the bundle at bundle_url resolves target, and whether it lands
    on a real page. Returns (kind, resolved_url, status) with status in
    ok | dead | external | asset | anchor."""
    if target.startswith(('mailto:', 'tel:')):
        return 'other', target, 'external'
    resolved = urljoin(bundle_url, target)
    p = urlparse(resolved)
    if target.startswith('#'):
        return 'anchor', resolved, 'anchor'
    if p.netloc not in ('motherduck.com', 'www.motherduck.com'):
        return 'external', resolved, 'external'
    if ASSET.search(p.path) or "useBaseUrl(" in target:
        return 'asset', resolved, 'asset'
    if target.startswith('http'):
        # Full URLs are judged only under /docs/, where docs/sitemap.xml lists every page.
        # Other motherduck.com pages are not checked (the main sitemap may be partial).
        if not p.path.startswith('/docs/'):
            return 'absolute', resolved, 'external'
        kind = 'absolute-docs'
        return kind, resolved, ('ok' if norm(resolved) in sitemap else 'dead')
    if target.startswith('/docs/'):
        kind = 'root-docs'
    elif target.startswith('/'):
        kind = 'root-no-docs'
    else:
        kind = 'relative'
    if re.search(r'\.mdx?($|#)', target):
        kind += '+mdfile'
    return kind, resolved, ('ok' if norm(resolved) in sitemap else 'dead')
