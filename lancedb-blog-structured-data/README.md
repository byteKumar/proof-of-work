# LanceDB blog: 60 posts whose structured data names a category as the author and a 2026 publish date, with a fix

I opened the page source of LanceDB's post "Lance × DuckDB: SQL for Retrieval on the Multimodal Lakehouse Format". The page shows "Xuanwo • January 12, 2026". The `BlogPosting` block that search engines read says the author is "Search and Retrieval" (the post's category) and the publish date is 2026-12-24. I checked the first 60 posts in `sitemap.xml` (out of 152 blog URLs). Every one names a category as its author. Every post that prints a date gives search engines a different date, always in 2026, even for posts from 2023. Chang She's "Benchmarking Random Access in Lance" (March 14, 2023 on the page) is credited to "Engineering" and dated 2026-12-24.

I'm not affiliated with LanceDB. Everything here came from public pages, read the way a browser reads them. Details are under **Method** below.

## What I found (live pages, Dec 30 2026)

| Problem (60 posts audited) | Before | After the fix |
| --- | --- | --- |
| JSON-LD `author` is a blog category ("Engineering" on 36, "Community" 9, "Case Study" 9, others 6) | 60 of 60 | 0 of 60 |
| JSON-LD `author` differs from the byline on the page (or, with no byline, names someone anyway) | 60 of 60 | 0 of 60 |
| `datePublished` differs from the date printed under the title | 51 of 51 posts that print a date | 0 of 51 |
| Posts dated before 2026 on the page but 2026 in `datePublished` | 37 of 51 | 0 of 51 |
| `datePublished` in December 2026 | 51 of 60 | 7 of 60 (case studies, which print no date, so the fix leaves the date alone) |
| `url` is relative (`/blog/...`) instead of the full address | 60 of 60 | 0 of 60 |
| HTML entities shown literally in the JSON-LD description (for example `Augmetec&#39;s`) | 20 of 60 | 0 of 60 |

Nineteen posts carry the exact same `datePublished`, `2026-12-24T02:30:31.926Z`, and 37 have a `datePublished` later than their own `dateModified`. Together with the author always matching a category, this looks like the post template's JSON-LD is bound to the wrong CMS fields: the category instead of the Authors reference, and the time the item was last published instead of the post's date. Every site publish moves the date again.

Why it matters: search engines read `author` and `datePublished` from this block. Google's article markup documentation describes `author` as the author's name and `datePublished` as when the article was first published. Today the markup says a 2023 benchmark was published in December 2026 by "Engineering", and none of the engineers who wrote these posts are named as authors.

Full results: [audit/REPORT.md](audit/REPORT.md) (one row per post), [audit/results.json](audit/results.json). After the fix: [audit/after/REPORT.md](audit/after/REPORT.md). One post's JSON-LD before and after: [evidence/jsonld-benchmarking-random-access-in-lance.txt](evidence/jsonld-benchmarking-random-access-in-lance.txt).

![Benchmarking Random Access in Lance: the page shows Chang She, March 14, 2023](evidence/benchmarking-random-access-in-lance.png)

## The fix

The real fix is two field bindings in the Webflow post template (see "For the content team"). Until someone makes that change, here is a fix that needs no access to the CMS.

[`fix/blogposting-fix.mjs`](fix/blogposting-fix.mjs) is one function, `fixBlogPostingHtml(html)`. On `www.lancedb.com/blog/<slug>` pages only, it rewrites the one `BlogPosting` JSON-LD block from what the page itself shows:

- `author`: the names in the byline under the title, each with its `/author/` page link. "LanceDB" is marked as an Organization. Case studies have no byline, so `author` is left out rather than guessed.
- `datePublished`: the date printed under the title (for example `2023-03-14`). With no printed date, the value is left as it was.
- `url`: the page's canonical address.
- `headline` and `description`: HTML entities such as `&#39;` decoded. Script text is never entity-decoded, so today these show up literally.

[`fix/worker.mjs`](fix/worker.mjs) wraps it as a Cloudflare Worker that only touches `GET` requests for `/blog/<slug>` that return `200 text/html`. Everything else passes through unchanged.

How it stays safe:

- Only the text inside that one `<script type="application/ld+json">` changes. Every byte before and after it is unchanged (tested on all 60 pages), and every other JSON-LD field (`image`, `publisher`, `dateModified`, `inLanguage`) stays as it was.
- It returns the page untouched if there isn't exactly one `BlogPosting` block, if the block doesn't parse, if the canonical address isn't a blog post, or on any error.
- A `<` in the new values is written as `\u003c`, so a name can't close the script early. Running the fix twice changes nothing.

## Check it yourself

```
python3 audit/download.py .cache/live            # saves the 60 posts in audit/urls.txt, one request a second
node tests/test.mjs .cache/live .cache/fixed     # 60 pages + edge cases
node tests/worker_test.mjs .cache/live           # the Worker with fetch() stubbed
python3 audit/audit.py .cache/live               # counts before
python3 audit/audit.py .cache/fixed              # counts after
```

Needs Python 3 and Node 18 or newer, no packages. The saved HTML isn't committed, so the first command downloads it. The two test commands printed this in my run:

```
60 pages, 974 checks, 0 failures
checks failing on unfixed pages: {"author is not a category":60,"author matches the page":60,"datePublished matches the page":51,"url is absolute":60,"no HTML entities in headline/description":20}
7 checks, 0 failures
```

Every check in `tests/test.mjs` first runs against the unfixed pages and must fail on at least one of them, so a "0 failures" can't come from a check that checks nothing. `audit/audit.py` is a separate reader (Python's `html.parser`), so the before and after counts don't depend on the fix's own parsing. After deploying, Google's Rich Results Test on any post should show the byline's author and the printed date.

## For the content team (needs a person)

- In the Blog Posts template's custom code, bind the JSON-LD `author` to the Authors reference field instead of the Category field, and `datePublished` to the post's own date field instead of the item's published-on time. That fixes all 152 posts and every future one, and the Worker can then be removed.
- Case studies (9 of the 60) show no author or date on the page. If they have one, showing it on the page and in the JSON-LD helps. The page's hidden search index lists the customer as the author for some of them (for example "Augmetec"), so I didn't copy that.
- The blog index's own `Blog` JSON-LD lists 12 older posts (11 dated 2026-03-22 or 2026-03-30, one with no date), not the posts currently shown on the page.

## Also noticed, not fixed here

- `og:type` is `website` on all 60 posts. `article` is the usual value for a post.
- "LanceDB's Geneva: Scalable Feature Engineering" has a second `<h1>` whose text is "An error occurred."
- The category link under the title has `aria-label="categoty"` (51 of the 60 posts).

## Method

Read-only. I read `robots.txt` (which allows everything) and `sitemap.xml`, then fetched the first 60 of the sitemap's 152 `/blog/` URLs with plain GETs through Firecrawl, in three batches of 20 with one request at a time per batch (each batch took about 70 to 80 seconds). The second and third batches overlapped for about a minute, so for that minute two requests ran at once. The audit reads the HTML exactly as the server sent it. I didn't submit any form, log in anywhere, or run any security testing. The saved HTML isn't committed: `audit/download.py` fetches the same pages from `audit/urls.txt`. Before publishing I fetched three of the pages again (two posts and one case study) to confirm nothing had changed.

## About me

Chaman Kumar. MS in Computer Science at Northeastern (December 2026), two years as a software engineer at AKQA, and SDE intern on Amazon Redshift in 2026. [GitHub](https://github.com/bytekumar) · [LinkedIn](https://www.linkedin.com/in/chamankumar5)

Built by Chaman Kumar with AI-assisted tooling. MIT licensed.
