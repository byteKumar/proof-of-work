"""Save the public docs pages listed in audit/urls.txt with plain GETs, one request a second.

usage: python3 audit/download.py .cache/live
       python3 audit/download.py .cache/live --mirror DIR   (copy from a saved folder instead of the network)

Each page is saved under its path below /app-services/, with / written as __
(for example monitoring__log-streaming.html)."""
import os, sys, time, shutil, argparse, urllib.request

UA = {'User-Agent': 'Mozilla/5.0 (docs page check; one request a second)'}
PREFIX = 'https://docs.couchbase.com/app-services/'


def save_name(url):
    assert url.startswith(PREFIX), url
    return url[len(PREFIX):].replace('/', '__')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('out')
    ap.add_argument('--mirror', help='read files from this folder instead of fetching')
    a = ap.parse_args()
    here = os.path.dirname(os.path.abspath(__file__))
    urls = [u.strip() for u in open(os.path.join(here, 'urls.txt')) if u.strip()]
    os.makedirs(a.out, exist_ok=True)
    for i, url in enumerate(urls):
        name = save_name(url)
        dst = os.path.join(a.out, name)
        if a.mirror:
            shutil.copyfile(os.path.join(a.mirror, name), dst)
        else:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                open(dst, 'wb').write(r.read())
            time.sleep(1)
        print(f'{i+1}/{len(urls)} {name}')


if __name__ == '__main__':
    main()
