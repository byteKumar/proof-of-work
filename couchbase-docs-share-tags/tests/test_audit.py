"""Known-good and known-bad pages for audit/audit.py, written the way a server may send them
(single quotes, attributes in another order, a closing />). The audit has to flag every bad one.

usage: python3 tests/test_audit.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'audit'))
import audit

HEAD = ("<!DOCTYPE html><html><head><meta charset='utf-8'/>"
        "<meta content='About Things.' name='description'/>"
        "<title>About Things | Couchbase Docs</title>"
        "<link href='https://docs.couchbase.com/app-services/x.html' rel='canonical'/>{extra}</head><body></body></html>")
GOOD = ("<meta content='About Things' property='og:title'/>"
        "<meta property='og:url' content='https://docs.couchbase.com/app-services/x.html'/>"
        "<meta property='og:description' content='About Things.'/>"
        "<meta name='twitter:card' content='summary'/>")
BAD = {
    'no_og_tags': '',
    'og_title_wrong': GOOD.replace("content='About Things' property", "content='Couchbase Docs' property"),
    'og_url_not_canonical': GOOD.replace("app-services/x.html'/><meta property='og:desc", "app-services/y.html'/><meta property='og:desc"),
    'og_description_differs': GOOD.replace("content='About Things.'/><meta name='twitter", "content='Other.'/><meta name='twitter"),
    'no_twitter_card': GOOD.replace("<meta name='twitter:card' content='summary'/>", ''),
}

failed = 0
good = audit.check(audit.page_facts(HEAD.format(extra=GOOD)))
if any(good.values()):
    failed += 1
    print('good page flagged:', [k for k, v in good.items() if v])
for want, extra in BAD.items():
    assert extra != GOOD or want == 'no_og_tags'
    got = audit.check(audit.page_facts(HEAD.format(extra=extra)))
    if not got[want]:
        failed += 1
        print('missed:', want)
print(f'audit self-test: 1 good page, {len(BAD)} bad pages, {failed} failed')
sys.exit(1 if failed else 0)
