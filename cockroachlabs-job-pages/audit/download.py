"""Save the public pages listed in audit/urls.txt with plain GETs, one request a second.

usage: python3 audit/download.py .cache/live
       python3 audit/download.py .cache/live --mirror DIR   (copy from a saved folder instead of the network)

Each page is saved under a short name: jobs_list.html for the job list,
jobs_<gh_jid>.html for each job page, and greenhouse_jobs.json for the
public Greenhouse Job Board API listing (titles, locations, dates, descriptions)."""
import os, sys, time, shutil, argparse, urllib.request
from urllib.parse import urlparse, parse_qs


def save_name(url):
    u = urlparse(url)
    if u.netloc == 'boards-api.greenhouse.io':
        return 'greenhouse_jobs.json'
    jid = parse_qs(u.query).get('gh_jid')
    return f'jobs_{jid[0]}.html' if jid else 'jobs_list.html'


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
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (careers page check; one request a second)'})
            with urllib.request.urlopen(req, timeout=60) as r:
                open(dst, 'wb').write(r.read())
            if i + 1 < len(urls):
                time.sleep(1)
        print(f'{i+1}/{len(urls)} {name}')


if __name__ == '__main__':
    main()
