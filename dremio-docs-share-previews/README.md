# Dremio docs: a share image that returns 404, and search snippets that say "Categories: Math"

I was reading the SQL function reference on docs.dremio.com and looked at the page source of the `DATEDIFF` page. Its `og:image` and `twitter:image` both point to `https://docs.dremio.com/img/docusaurus-social-card.jpg`, and that address returns 404. The same tags also showed me a second thing: the page's `description` is "Categories: Date/Time", which is what search engines and link previews show under the title. I read 58 of the 290 function pages listed in `sitemap.xml` (every fifth one, alphabetically) and the docs home page. Every one of them has both problems. I wrote a small post-build script that fixes both, and tested it on all 59 saved pages.

I'm not affiliated with Dremio. Everything here came from public, logged-out pages, read the way a browser reads them. Details are under **Method** below.

## What I found (live pages, Dec 26 2026)

| Problem | Before | After the fix |
| --- | --- | --- |
| `og:image` / `twitter:image` point to a file that returns 404 (the pages ask for a large-image preview, `twitter:card` = `summary_large_image`, so a shared link has no image to show) | 59 of 59 | 0 of 59 |
| `description` and `og:description` are the "Categories: ..." line instead of what the function does | 58 of 58 function pages | 0 of 58 |
| Distinct descriptions across the 58 function pages | 26 | 58 |
| Docs home page description is a Markdown heading: "# Dremio Enterprise Documentation" | 1 of 1 | 0 of 1 |

Some examples of what a search result shows today, and with the fix:

| Page | Today | With the fix |
| --- | --- | --- |
| `ABS` | Categories: Math | Computes the absolute value of a numeric expression. |
| `DATEDIFF` | Categories: Date/Time | Returns the number of days between two DATE or TIMESTAMP values. |
| `ARRAY_CONTAINS` | Categories: Semi-Structured Data | Returns whether a list contains a given value. |

Full results: [audit/REPORT.md](audit/REPORT.md), [audit/results.json](audit/results.json). After the fix: [audit/after/REPORT.md](audit/after/REPORT.md). The head tags of the `DATEDIFF` page: [evidence/head-tags-DATEDIFF.txt](evidence/head-tags-DATEDIFF.txt). The screenshot below is what the image address serves: the docs site's empty 404 page (HTTP 404, `text/html`), not an image.

![What docs.dremio.com/img/docusaurus-social-card.jpg serves](evidence/share-image-404.png)

## Why it happens

Both come from Docusaurus defaults, as far as I can tell from the built pages:

- `img/docusaurus-social-card.jpg` is the `themeConfig.image` value in the Docusaurus starter template. The file isn't on the site any more, but the setting still names it, so every page gets it.
- When a page has no `description` in its front matter, Docusaurus uses the first paragraph of the Markdown. On the function pages the first paragraph is the **Categories** line, which sits above the title, so that line becomes the description.

So the source fix is two small changes: set `themeConfig.image` to an image that exists (ideally a 1200x630 Dremio docs card), and either add `description:` to the function pages' front matter or move the Categories line below the one-line summary.

## The fix in this folder

Without access to the docs source, [`fix/fix_meta.py`](fix/fix_meta.py) does the same thing on the built HTML, as a post-build step over `build/`:

```
python3 fix/fix_meta.py build/ build-fixed/ --image https://docs.dremio.com/<an image that exists>
```

- It points `og:image` and `twitter:image` at `--image` only when they name `/img/docusaurus-social-card.jpg`. Without `--image` it leaves them alone: which image to use is a decision for the team. In my test I used `/images/Dremio-Logo_Narwhal-Only.png`, the docs favicon, only because it exists (it returned 200); a proper card would be better.
- It replaces `description` and `og:description` only when they start with "Categories" or with "# ". On a function page the new value is the first sentence of the paragraph right under the title, with the markup removed and cut at 160 characters. On the home page it drops the "# ".

How it stays safe:

- Only the `content="..."` value of those four tags changes. The test compares every page with the `content` values removed, and they're identical before and after.
- A page that doesn't look as expected (no title header, no summary paragraph under it) keeps its description. A description that is already fine is never touched. Running it twice changes nothing.
- It reads the HTML as the server sends it: attributes in any order, single or double quotes, with or without a closing `/>`. Values are HTML-escaped.

## Check it yourself

```
python3 audit/download.py .cache/live                                   # saves the 59 pages, one request a second, plus the status of the two images
python3 audit/audit.py .cache/live                                      # counts before
python3 tests/test_fix.py .cache/live                                   # 59 pages, 423 checks
python3 fix/fix_meta.py .cache/live .cache/fixed --image https://docs.dremio.com/images/Dremio-Logo_Narwhal-Only.png
cp .cache/live/assets_status.json .cache/fixed/
python3 audit/audit.py .cache/fixed                                     # counts after
```

Needs Python 3, no packages. The saved HTML isn't committed, so the first command downloads it; the URLs are in [audit/urls.txt](audit/urls.txt). Every check in `tests/test_fix.py` also runs on the unfixed page, where it has to fail, and a version of the fixer that does nothing fails 182 checks, so "0 failed" can't come from a checker that checks nothing.

## For the docs team (needs a person)

- Pick the share image. A 1200x630 card with the Dremio docs name would look best in Slack and LinkedIn previews.
- The first sentence is a good description for most function pages, but a few would read better hand-written (for example `ARRAY_AGG`: "Returns an array of the aggregated values.").

## Also noticed, not fixed here

- `LISTAGG`: the second example uses `', '` as the separator, but the result shown under it is separated by `"; "`.
- `LSHIFT`, `TO_DATE` and `TO_TIMESTAMP` each show two of their examples twice. (`ARRAY_MAX` repeats `SELECT ARRAY_MAX(array_col)` too, but there the inputs differ and are given in the text.)
- `docs.dremio.com/current/` and `/26.x/` both publish the full function reference, and each version's pages name themselves as canonical. That's common for versioned docs, but it splits search results between versions.

## Method

Read-only. I fetched `robots.txt` (which allows `/current/`), `sitemap.xml`, 58 function pages (every fifth of the 290 under `/current/reference/sql/sql-functions/functions/`, in alphabetical order), the docs home page and the two image addresses, with plain GETs at about one a second. The saved copies were taken with a fetcher that runs the page; the audit reads only the tags in `<head>` and the article body, and the tests also run on a hand-written page in the form a server sends. No forms, no login, no security testing. The saved HTML isn't committed. Before publishing I fetched three of the pages and the image address again and saw the same values and the same 404.

## About me

Chaman Kumar. MS in Computer Science at Northeastern (December 2026), two years as a software engineer at AKQA, and SDE intern on Amazon Redshift in 2026. [GitHub](https://github.com/bytekumar) · [LinkedIn](https://www.linkedin.com/in/chamankumar5)

Built by Chaman Kumar with AI-assisted tooling. MIT licensed.
