"""Save the public docs pages listed in audit/urls.txt with plain GETs, one request a second.

usage: python3 audit/download.py .cache/live
       python3 audit/download.py .cache/live --mirror DIR   (copy from a saved folder instead of the network)

Each function page is saved as <FUNCTION>.html (ABS.html, ROUND.html ...) and the
docs home page as home.html. The share-preview image every page names, and the existing image the fix
example uses, are also requested once each, and its HTTP status is written to assets_status.json."""
import os, sys, re, json, time, shutil, argparse, urllib.request, urllib.error

UA = {'User-Agent': 'Mozilla/5.0 (docs page check; one request a second)'}
IMAGES = ['https://docs.dremio.com/img/docusaurus-social-card.jpg',  # what every page names
          'https://docs.dremio.com/images/Dremio-Logo_Narwhal-Only.png']  # image the fix example points to


def save_name(url):
    last = url.rstrip('/').split('/')[-1]
    return 'home.html' if last == 'current' else last + '.html'


def status(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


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
    if a.mirror:
        shutil.copyfile(os.path.join(a.mirror, 'assets_status.json'), os.path.join(a.out, 'assets_status.json'))
    else:
        json.dump({u: status(u) for u in IMAGES}, open(os.path.join(a.out, 'assets_status.json'), 'w'), indent=1)
    print('assets_status.json', open(os.path.join(a.out, 'assets_status.json')).read().strip())


if __name__ == '__main__':
    main()
