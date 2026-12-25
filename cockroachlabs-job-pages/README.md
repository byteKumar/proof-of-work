# Cockroach Labs job pages: one page in search, seven roles, and a drop-in fix

I was reading Cockroach Labs' open roles, and when I opened the page source of the Storage role I saw its `<title>` was "Careers | Cockroach Labs" and its canonical URL was the job list, not the job. I checked the other six. All seven job pages (`/careers/jobs/?gh_jid=<id>`) tell search engines they're the same page as `/careers/jobs/`, none of them has `JobPosting` structured data, and the job's own text sits inside the Greenhouse application frame, whose page is marked `noindex`. The Greenhouse-hosted link for a role redirects to the same page (I checked `job-boards.greenhouse.io/cockroachlabs/jobs/8328236`). So as far as I can tell, Google has no job page of yours it can put in its job search. I wrote a small edge-worker fix that gives each job page its own title, canonical URL, share tags and `JobPosting` data, and tested it on all seven saved pages.

I'm not affiliated with Cockroach Labs. Everything here came from public pages, read the way a browser reads them. Details are under **Method** below.

## What I found (live pages, Dec 25 2026)

| Problem | Before | After the fix |
| --- | --- | --- |
| Canonical URL points to the job list instead of the job | 7 of 7 | 0 of 7 |
| `<title>` is "Careers \| Cockroach Labs" instead of the job title | 7 of 7 | 0 of 7 |
| `og:url` and `og:title` point to the job list (so a shared link previews as the careers page) | 7 of 7 | 0 of 7 |
| No `JobPosting` structured data | 7 of 7 | 1 of 7 (the Talent Community entry, which isn't a job) |
| One valid `JobPosting` with Google's required fields | 0 of 7 | 6 of 6 real jobs |
| Distinct titles / canonical URLs across the 7 pages | 1 / 1 | 7 / 7 |

The job list page itself (`/careers/jobs/`) is left exactly as it is.

Full results: [audit/REPORT.md](audit/REPORT.md), [audit/results.json](audit/results.json). After the fix: [audit/after/REPORT.md](audit/after/REPORT.md). The head tags of one page before and after: [evidence/head-tags-8328236.txt](evidence/head-tags-8328236.txt). Screenshot of that page: [evidence/job-page-8328236.png](evidence/job-page-8328236.png).

![Member of Technical Staff (Storage) job page](evidence/job-page-8328236.png)

## The fix

[`fix/job_meta.mjs`](fix/job_meta.mjs) is one function, `fixJobPage(html, url, job)`. On `/careers/jobs/?gh_jid=<id>` only, with that job's record from Greenhouse's public Job Board API, it:

- sets `<title>`, `og:title` and `twitter:title` to the job title followed by " | Cockroach Labs" (for example "Member of Technical Staff (Storage) | Cockroach Labs")
- sets the canonical URL and `og:url` to the page's own address, `https://www.cockroachlabs.com/careers/jobs/?gh_jid=<id>`
- adds one `JobPosting` block before `</head>`: title, the full description, `datePosted` (first published date), Cockroach Labs as `hiringOrganization`, the job id, and the locations parsed from Greenhouse's location text (offices as addresses; "Remote, United States" as `TELECOMMUTE` limited to the US)

[`fix/worker.mjs`](fix/worker.mjs) wraps it as a Cloudflare Worker for the route `www.cockroachlabs.com/careers/jobs/*`. It fetches the job from `boards-api.greenhouse.io/v1/boards/cockroachlabs/jobs/<id>` (cached 10 minutes), so new roles are covered without any change. If the site's own code is easier to change, the same idea is a few lines in the jobs page's metadata function: read `gh_jid`, look the job up, and return its title and canonical URL.

How it stays safe:

- It edits five tags in `<head>` and adds one `<script>`. Everything after `</head>` is byte-for-byte unchanged (tested on every page).
- It changes a tag only when it still holds today's generic value, and returns the page untouched if the title or canonical isn't there exactly once, if the page already has `JobPosting` data, if the job record doesn't match the `gh_jid`, or on any error.
- It leaves a value out rather than guess: a location it can't read clearly (such as "Global") means no `JobPosting` for that page. Running it twice changes nothing.

## Check it yourself

```
python3 audit/download.py .cache/live                   # saves the 8 pages and the Greenhouse API listing, one request a second
node tests/test.mjs .cache/live .cache/fixed            # 7 job pages, 86 checks
node tests/worker_test.mjs .cache/live                   # the Worker with fetch() stubbed: 7 checks
python3 audit/audit.py --html-dir .cache/live            # counts before
python3 audit/audit.py --html-dir .cache/fixed           # counts after
```

Needs Python 3 and Node 18 or newer, no packages. The saved HTML isn't committed, so the first command downloads it; the URLs are in [audit/urls.txt](audit/urls.txt). Every check in `tests/test.mjs` first runs against the unfixed page and must fail there, so a "0 failures" can't come from a checker that checks nothing. After deploying, Google's Rich Results Test on any job URL should show a valid Job posting.

## For the content team (needs a person)

- Five of the seven Greenhouse posts publish a pay range. Adding it as `baseSalary` would help these roles in Google's job search; I left it out because the ranges have their own wording per role.
- Greenhouse doesn't say whether a role is full-time, so `employmentType` is left out. If they all are, it's one line to add.
- "Join our Talent Community!" is a general application, not a job, so it gets a proper title and canonical URL but no `JobPosting` (Google's guidelines exclude these).

## Also noticed, not fixed here

- Greenhouse lists each job at `/careers/job/?gh_jid=<id>` (singular), which redirects to `/careers/jobs/?gh_jid=<id>`. Pointing Greenhouse at the final address saves a hop.
- `sitemap.xml` lists `/careers/job/` and `/careers/jobs/` but none of the job pages.
- The breadcrumb structured data on job pages names its last item "Careers | Cockroach Labs".

## Method

Read-only. I fetched the seven job pages, the job list, `robots.txt` (which allows `/careers/`) and `sitemap.xml` with plain GETs, a few seconds apart, plus the public Greenhouse Job Board API for the same seven jobs. The saved copies were taken with a fetcher that runs the page, so they also contain the Greenhouse frame; the audit reads only the page's own `<head>` (everything before the first `</head>`), and the tests also run on a copy written with self-closing tags the way servers often send them. I didn't open or submit the application form, log in anywhere, or run any security testing. The saved HTML isn't committed. In my run the API file was assembled from the Job Board API listing (titles, locations, dates) and the descriptions on the saved pages; `download.py` fetches the API's own copy. Before publishing I fetched three of the pages again to confirm nothing had changed.

## About me

Chaman Kumar. MS in Computer Science at Northeastern (December 2026), two years as a software engineer at AKQA, and SDE intern on Amazon Redshift in 2026. [GitHub](https://github.com/bytekumar) · [LinkedIn](https://www.linkedin.com/in/chamankumar5)

Built by Chaman Kumar with AI-assisted tooling. MIT licensed.
