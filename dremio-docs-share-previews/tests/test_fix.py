"""Tests for fix/fix_meta.py.

usage: python3 tests/test_fix.py PAGES_DIR   (the folder download.py saved)

Runs the fixer over every saved page and checks the result, then runs small
hand-written pages in the form a Docusaurus server sends (relative URLs,
self-closing tags, other attribute orders). Each check is also run on the
unfixed page, where it has to fail: a check that can't fail checks nothing."""
import os, sys, re
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'fix'))
from fix_meta import fix_page, BROKEN_IMAGE
from meta import get, summary

IMG = 'https://docs.dremio.com/images/Dremio-Logo_Narwhal-Only.png'
passed = failed = 0


def ok(cond, msg):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print('FAIL', msg)


def page_is_good(page):
    """True when the share image and the descriptions are fixed."""
    for k in ('og:image', 'twitter:image'):
        v = get(page, k)
        if v is None or v.endswith(BROKEN_IMAGE):
            return False
    for k in ('description', 'og:description'):
        v = get(page, k)
        if v is None or v.startswith('Categories') or v.startswith('# '):
            return False
    return True


def outside_content(page):
    return re.sub(r'content\s*=\s*("[^"]*"|\'[^\']*\')', '', page)


def run_saved(d):
    names = sorted(n for n in os.listdir(d) if n.endswith('.html'))
    ok(len(names) > 0, 'no saved pages in ' + d)
    for n in names:
        page = open(os.path.join(d, n), encoding='utf-8', newline='').read()
        fixed, edits = fix_page(page, IMG)
        ok(not page_is_good(page), f'{n}: known-bad original passed the check')
        ok(page_is_good(fixed), f'{n}: fixed page still bad')
        ok(edits == 4, f'{n}: expected 4 tag edits, got {edits}')
        ok(outside_content(page) == outside_content(fixed), f'{n}: bytes changed outside content values')
        ok(fix_page(fixed, IMG)[0] == fixed, f'{n}: second run changed the page')
        if n != 'home.html':
            ok(get(fixed, 'description') == summary(page), f'{n}: description is not the page summary')
            ok(get(fixed, 'og:description') == get(fixed, 'description'), f'{n}: og:description differs')
        else:
            ok(get(fixed, 'description') == 'Dremio Enterprise Documentation', 'home: heading not cleaned')
    return len(names)


SERVER_FORM = '''<!doctype html><html><head><meta charset="UTF-8">
<meta data-rh="true" property="og:image" content="https://docs.dremio.com/img/docusaurus-social-card.jpg"/>
<meta content='https://docs.dremio.com/img/docusaurus-social-card.jpg' name='twitter:image' data-rh="true"/>
<meta data-rh="true" name="description" content="Categories: Math"/>
<meta data-rh="true" property="og:description" content="Categories: Math"/>
<link data-rh="true" rel="canonical" href="https://docs.dremio.com/current/reference/sql/sql-functions/functions/ABS/"/>
</head><body><article><div class="theme-doc-markdown markdown"><p><strong>Categories</strong>: <a href="/current/x/">Math</a></p>
<header><h1>ABS</h1></header>
<p>Computes the absolute value of a <code>NUMERIC</code> expression. The return type matches the input type.</p>
</div></article></body></html>'''


def run_fixtures():
    fixed, n = fix_page(SERVER_FORM, IMG)
    ok(n == 4, f'server form: expected 4 edits, got {n}')
    ok(page_is_good(fixed), 'server form: not fixed')
    ok(get(fixed, 'description') == 'Computes the absolute value of a NUMERIC expression.', 'server form: wrong summary: %r' % get(fixed, 'description'))
    ok(fixed.count('/>') == SERVER_FORM.count('/>'), 'server form: self-closing tags lost')
    ok(outside_content(fixed) == outside_content(SERVER_FORM), 'server form: bytes changed outside content values')
    # no --image: images are left alone, descriptions still fixed
    f2, _ = fix_page(SERVER_FORM, None)
    ok(get(f2, 'og:image').endswith(BROKEN_IMAGE), 'no --image: og:image was changed')
    ok(get(f2, 'description').startswith('Computes'), 'no --image: description not fixed')
    # page that doesn't look as expected: no summary paragraph -> descriptions kept
    odd = SERVER_FORM.replace('<header><h1>ABS</h1></header>', '<h1>ABS</h1>')
    f3, _ = fix_page(odd, IMG)
    ok(get(f3, 'description') == 'Categories: Math', 'odd page: description was guessed')
    # a good description is never touched
    good = SERVER_FORM.replace('content="Categories: Math"', 'content="Returns the absolute value."')
    f4, n4 = fix_page(good, None)
    ok(n4 == 0 and f4 == good, 'good page: changed')
    # quotes in the summary are escaped inside the attribute
    q = SERVER_FORM.replace('Computes the absolute value', 'Returns "x" & y')
    f5, _ = fix_page(q, IMG)
    ok('content="Returns &quot;x&quot; &amp; y' in f5, 'escaping: quotes or & not escaped')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    n = run_saved(sys.argv[1])
    run_fixtures()
    print(f'{n} saved pages, {passed} checks passed, {failed} failed')
    sys.exit(1 if failed else 0)
