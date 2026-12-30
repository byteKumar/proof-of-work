"""Save the public blog posts listed in audit/urls.txt with plain GETs, one request a second.

usage: python3 audit/download.py .cache/live
       python3 audit/download.py .cache/live --mirror DIR   (copy from a saved folder instead of the network)

Each page is saved as <slug>.html, byte for byte as the server sent it."""
import argparse, os, shutil, sys, time, urllib.request


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--mirror", help="read <slug>.html files from this folder instead of fetching")
    a = ap.parse_args()
    here = os.path.dirname(os.path.abspath(__file__))
    urls = [u.strip() for u in open(os.path.join(here, "urls.txt")) if u.strip()]
    os.makedirs(a.out, exist_ok=True)
    for i, url in enumerate(urls):
        name = url.rstrip("/").rsplit("/", 1)[1] + ".html"
        dst = os.path.join(a.out, name)
        if a.mirror:
            shutil.copyfile(os.path.join(a.mirror, name), dst)
        else:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (blog structured-data check; one request a second)"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            with open(dst, "wb") as f:
                f.write(data)
            if i + 1 < len(urls):
                time.sleep(1)
        print(f"{i + 1}/{len(urls)} {name}")


if __name__ == "__main__":
    sys.exit(main())
