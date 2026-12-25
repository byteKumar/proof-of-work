"""Audit the saved Cockroach Labs job pages: what each page tells search engines and link previews.

usage: python3 audit/audit.py --html-dir .cache/live [--out audit]

Reads jobs_<gh_jid>.html (one per job), jobs_list.html (the job list) and
greenhouse_jobs.json (the public Greenhouse Job Board API listing) from --html-dir.
Only the page's own <head> is read: everything before the first </head>.
Writes REPORT.md and results.json to --out (default: print only)."""
import os, re, json, argparse

LIST_URL = 'https://www.cockroachlabs.com/careers/jobs/'
GENERIC_TITLE = 'Careers | Cockroach Labs'
REQUIRED = ['title', 'description', 'datePosted', 'hiringOrganization']


def attr(tag, name):
    m = re.search(r'\b' + name + r'\s*=\s*("([^"]*)"|\'([^\']*)\')', tag, re.I)
    if not m:
        return None
    return m.group(2) if m.group(2) is not None else m.group(3)


def unescape(s):
    if s is None:
        return None
    return (s.replace('&quot;', '"').replace('&#39;', "'").replace('&#x27;', "'")
             .replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&'))


def head_of(html):
    i = html.lower().find('</head>')
    return html if i < 0 else html[:i]


def read_head(html):
    head = head_of(html)
    titles = re.findall(r'<title[^>]*>(.*?)</title>', head, re.S | re.I)
    canon = [attr(t, 'href') for t in re.findall(r'<link\b[^>]*>', head, re.I)
             if (attr(t, 'rel') or '').lower() == 'canonical']
    metas = re.findall(r'<meta\b[^>]*>', head, re.I)

    def meta(key):
        out = []
        for t in metas:
            if (attr(t, 'property') or attr(t, 'name') or '').lower() == key:
                out.append(unescape(attr(t, 'content')))
        return out

    postings = []
    for body in re.findall(r'<script\b[^>]*type\s*=\s*["\']application/ld\+json["\'][^>]*>(.*?)</script>', head, re.S | re.I):
        try:
            data = json.loads(body)
        except ValueError:
            postings.append({'_unparseable': True})
            continue
        items = data if isinstance(data, list) else data.get('@graph', [data]) if isinstance(data, dict) else []
        for it in items:
            if isinstance(it, dict) and it.get('@type') == 'JobPosting':
                postings.append(it)
    return {
        'title': unescape(titles[0].strip()) if len(titles) == 1 else None,
        'title_count': len(titles),
        'canonical': [unescape(c) for c in canon],
        'og_url': meta('og:url'),
        'og_title': meta('og:title'),
        'twitter_title': meta('twitter:title'),
        'robots': meta('robots'),
        'jobpostings': postings,
    }


def missing_fields(p):
    miss = [f for f in REQUIRED if not p.get(f)]
    if not p.get('jobLocation') and not (p.get('jobLocationType') == 'TELECOMMUTE' and p.get('applicantLocationRequirements')):
        miss.append('jobLocation')
    return miss


def audit(d):
    jobs = {str(j['id']): j for j in json.load(open(os.path.join(d, 'greenhouse_jobs.json')))['jobs']}
    pages = []
    for name in sorted(os.listdir(d)):
        m = re.match(r'jobs_(\d+)\.html$', name)
        if not m:
            continue
        jid = m.group(1)
        h = read_head(open(os.path.join(d, name), encoding='utf-8', errors='replace').read())
        job = jobs.get(jid, {})
        own = f'{LIST_URL}?gh_jid={jid}'
        valid = [p for p in h['jobpostings'] if not p.get('_unparseable') and not missing_fields(p)]
        pages.append({
            'gh_jid': jid,
            'job_title': job.get('title'),
            'page_title': h['title'],
            'canonical': h['canonical'],
            'og_url': h['og_url'],
            'checks': {
                'canonical_is_job_list': h['canonical'] == [LIST_URL],
                'canonical_is_own_url': h['canonical'] == [own],
                'title_is_generic': h['title'] == GENERIC_TITLE,
                'title_names_the_job': bool(job.get('title')) and h['title'] == f"{job['title']} | Cockroach Labs",
                'og_url_is_job_list': h['og_url'] == [LIST_URL],
                'og_title_is_generic': h['og_title'] == [GENERIC_TITLE],
                'no_jobposting': len(h['jobpostings']) == 0,
                'valid_jobposting': len(valid) == 1,
                'noindex_on_page': any('noindex' in (r or '').lower() for r in h['robots']),
            },
        })
    lst = read_head(open(os.path.join(d, 'jobs_list.html'), encoding='utf-8', errors='replace').read())
    n = len(pages)
    count = lambda k: sum(1 for p in pages if p['checks'][k])
    summary = {
        'job_pages': n,
        'jobs_in_api': len(jobs),
        'canonical_is_job_list': count('canonical_is_job_list'),
        'canonical_is_own_url': count('canonical_is_own_url'),
        'title_is_generic': count('title_is_generic'),
        'title_names_the_job': count('title_names_the_job'),
        'og_url_is_job_list': count('og_url_is_job_list'),
        'og_title_is_generic': count('og_title_is_generic'),
        'no_jobposting': count('no_jobposting'),
        'valid_jobposting': count('valid_jobposting'),
        'noindex_on_page': count('noindex_on_page'),
        'distinct_titles': len({p['page_title'] for p in pages}),
        'distinct_canonicals': len({tuple(p['canonical']) for p in pages}),
        'job_list_page': {'title': lst['title'], 'canonical': lst['canonical']},
    }
    return {'summary': summary, 'pages': pages}


def report(r):
    s = r['summary']
    n = s['job_pages']
    lines = ['# Cockroach Labs job pages: audit', '',
             f"{n} job pages read (the public Greenhouse Job Board API lists {s['jobs_in_api']} jobs).", '',
             '| Check | Pages |', '| --- | --- |',
             f"| Canonical URL points to the job list (`/careers/jobs/`) | {s['canonical_is_job_list']} of {n} |",
             f"| Canonical URL is the page's own address (`?gh_jid=`) | {s['canonical_is_own_url']} of {n} |",
             f"| `<title>` is the generic \"Careers \\| Cockroach Labs\" | {s['title_is_generic']} of {n} |",
             f"| `<title>` names the job | {s['title_names_the_job']} of {n} |",
             f"| `og:url` points to the job list | {s['og_url_is_job_list']} of {n} |",
             f"| `og:title` is generic | {s['og_title_is_generic']} of {n} |",
             f"| No `JobPosting` structured data | {s['no_jobposting']} of {n} |",
             f"| One valid `JobPosting` (Google's required fields) | {s['valid_jobposting']} of {n} |",
             f"| `noindex` in the page's own head | {s['noindex_on_page']} of {n} |",
             f"| Distinct titles across the {n} pages | {s['distinct_titles']} |",
             f"| Distinct canonical URLs across the {n} pages | {s['distinct_canonicals']} |",
             '', f"Job list page: title \"{s['job_list_page']['title']}\", canonical {s['job_list_page']['canonical']}.", '',
             '| gh_jid | Job | Page title | Canonical |', '| --- | --- | --- | --- |']
    for p in r['pages']:
        cell = lambda v: str(v).replace('|', '\\|')
        lines.append(f"| {p['gh_jid']} | {cell(p['job_title'])} | {cell(p['page_title'])} | {', '.join(p['canonical'])} |")
    return '\n'.join(lines) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--html-dir', required=True)
    ap.add_argument('--out')
    a = ap.parse_args()
    r = audit(a.html_dir)
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        json.dump(r, open(os.path.join(a.out, 'results.json'), 'w'), indent=1)
        open(os.path.join(a.out, 'REPORT.md'), 'w').write(report(r))
    print(json.dumps(r['summary'], indent=1))


if __name__ == '__main__':
    main()
