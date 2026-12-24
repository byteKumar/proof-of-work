# MotherDuck docs bundles for AI agents: 3,023 links that lead to a 404, and a fix

MotherDuck's `robots.txt` points AI agents at the docs bundles (`/docs/llms-full.txt` and the per-section `llms-full.txt` files), and each bundle tells the agent to use them. I read 51 of these bundles (the root, top-level and section ones) the way an agent does and followed their links. Most links to other doc pages don't work from inside a bundle: they keep the form they had in the page's source file (`/key-tasks/dives/`, `./datasets.mdx`, `../sharing-data.md`), so read from the bundle's own URL they point at pages that don't exist. The HTML docs pages are fine. Only the bundles are affected.

I wrote a small post-build script that rewrites those links to the real page URLs, using only the bundle and `docs/sitemap.xml`. I tested it on all 51 saved bundles.

I'm not affiliated with MotherDuck. Everything here came from public files, fetched the way a browser fetches them. Details are under **Method** below.

## What I found (live files, Dec 24 2026)

| | Before | After the fix |
| --- | --- | --- |
| Links to MotherDuck doc pages that resolve to a 404 | 3,023 of 3,741 | 14 of 4,064 |
| Distinct 404 URLs | 550 | 6 |
| Doc pages (of 436 in the bundles) with at least one such link | 335 | 9 |
| `Source:` lines that name a file path instead of the page (e.g. `.../integrations/integrations`, `.../index`) | 49 of 442 | 0 |
| In-page anchors (`#schema`) that point at the bundle instead of the page | 323 | 0 |

How the 3,023 are written: 2,636 start with `/` but leave out `/docs` (`/key-tasks/dives/`), 277 are relative paths (`./datasets.mdx`, `../../sql-reference/...`), and 110 start with `/` and end in `.md` or `.mdx`.

I checked five of them by hand (list and status codes in [evidence/status-checks.txt](evidence/status-checks.txt)). All five return 404. The page they meant returns 200. Screenshot of one: [evidence/key-tasks-dives-404.png](evidence/key-tasks-dives-404.png), where the "Dives" link in the sample-datasets bundle leads.

Full results: [audit/REPORT.md](audit/REPORT.md), [audit/results.json](audit/results.json). After the fix: [audit/after/REPORT.md](audit/after/REPORT.md).

## The fix

[`fix/fix_links.py`](fix/fix_links.py) runs after the docs build, over the folder that holds the generated `llms.txt` / `llms-full.txt` files:

```
python3 fix/fix_links.py build/ build-fixed/ --sitemap build/docs/sitemap.xml
```

For each link it works out which page the author meant, from the `Source:` line above it (the page the text came from), then keeps the result only if that URL is in `docs/sitemap.xml`. `/key-tasks/dives/` becomes `https://motherduck.com/docs/key-tasks/dives/`. `./datasets.mdx` under the Hacker News page becomes `https://motherduck.com/docs/getting-started/sample-data-queries/datasets/`, and `#schema` becomes that page's URL plus `#schema`.

How it stays safe:

- Only the target inside `](...)` changes, and only when exactly one real page matches. Everything else stays byte for byte (tested on every bundle).
- Links in code blocks, full URLs, images and other files are never touched.
- A link that matches no page, or more than one, is left as written and counted (15 of them today).
- Running it twice changes nothing.

The better long-term fix is in whatever generates the bundles: write each link as the absolute URL Docusaurus already computes for the HTML page. The HTML for CREATE SHARE, for example, has full `https://motherduck.com/docs/...` links. Until then, this script is one extra build step and needs no changes to the docs source.

## Check it yourself

```
python3 audit/download.py .cache/live                   # saves the 54 public files in audit/urls.txt, one request a second
python3 audit/audit.py --dir .cache/live                # before: 3023 dead links
python3 fix/fix_links.py .cache/live .cache/fixed       # rewrites links in all 51 bundles
python3 audit/audit.py --dir .cache/fixed --out audit/after   # after: 14
python3 tests/test_fix.py .cache/live .cache/fixed      # 3653 checks, 0 failures
```

Needs Python 3.9 or newer, standard library only. The saved files are not committed, so the first command downloads them. The test starts with a small known-bad sample that must be caught and fixed, or the run stops.

## For the docs team (needs a person)

- 10 links are written with a `/documentation/` prefix (for example `/documentation/troubleshooting/error_messages.md` on the Go driver page, and `/documentation/sql-reference/motherduck-sql-reference/create-secret.md` on the S3 secrets troubleshooting page). The script leaves them alone because `/documentation/` isn't a docs path. Someone should check what they were meant to point to.
- `./index.md#global-options` on the CLI `dive` page matches more than one page, so it's left as written.

## Also noticed, not fixed here

- On the Amazon S3 integration page, four multi-statement SQL samples have no semicolons between the statements (for example `ATTACH 'md:'` followed by `CREATE SECRET ...`), so pasting one as a script gives a syntax error. The Azure page has one more like it.
- 259 image links in the bundles (`./img/...`, `/img/...`) weren't checked. Sitemaps don't list images.
- The per-page Markdown copies (`<page>.md`) weren't checked.

## Method

Read-only. I fetched public files with plain GETs, one at a time (about one a second): 51 of the 94 bundles listed in `docs/sitemap.xml` (the root, the top-level and the section bundles; the other 43 cover subsections of those sections, so I skipped them), both sitemaps and `robots.txt` (which allows everything except two video paths), plus seven URLs to confirm status codes. With the careers page and the three re-checks before publishing, that's 65 requests in all. The link check itself makes no requests: it compares each link with the sitemaps. I didn't log in, sign up, submit forms or run any security testing. The saved files are not committed. Before publishing I fetched three bundles again to confirm the problem was still live.

## About me

Chaman Kumar. MS in Computer Science at Northeastern (December 2026), two years as a software engineer at AKQA, and SDE intern on Amazon Redshift in 2026, where I built a predicate layer on PostgreSQL's analyzer and executor. [GitHub](https://github.com/bytekumar) · [LinkedIn](https://www.linkedin.com/in/chamankumar5)

Built by Chaman Kumar with AI-assisted tooling. MIT licensed.
