"""Save the public files listed in audit/urls.txt with plain GETs, one request a second.

usage: python3 audit/download.py .cache/live [--base https://motherduck.com]
(--base only changes the host, e.g. to read from a local mirror.)"""
import os, sys, time, argparse, urllib.request
from urllib.parse import urlparse
ap = argparse.ArgumentParser()
ap.add_argument('out'); ap.add_argument('--base', default='https://motherduck.com')
a = ap.parse_args()
here = os.path.dirname(os.path.abspath(__file__))
urls = [u.strip() for u in open(os.path.join(here, 'urls.txt')) if u.strip()]
for i, u in enumerate(urls):
    path = urlparse(u).path
    src = a.base.rstrip('/') + path
    dst = os.path.join(a.out, path.lstrip('/'))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    req = urllib.request.Request(src, headers={'User-Agent': 'Mozilla/5.0 (docs link check; one request a second)'})
    with urllib.request.urlopen(req, timeout=60) as r:
        open(dst, 'wb').write(r.read())
    print(f'{i+1}/{len(urls)} {path}')
    if i + 1 < len(urls):
        time.sleep(1)
