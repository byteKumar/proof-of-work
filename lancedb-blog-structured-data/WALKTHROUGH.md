# Walkthrough: LanceDB blog structured data

For Chaman, before any call about this piece.

## What it is, in plain words

Every LanceDB blog post carries a hidden block of JSON (`<script type="application/ld+json">`, type `BlogPosting`) that search engines read to learn the post's author and publish date. On LanceDB's site that block is filled from the wrong CMS fields. The author is the post's category ("Engineering", "Community", "Case Study"), and the date is the last time the post was published in Webflow, not the date printed on the page. So all 60 posts I checked name a category as the author, and all 51 posts that print a date give search engines a different one. 37 of them are 2023 to 2025 posts that claim a 2026 date.

## How I found and measured it

1. Opened one post's served HTML and compared the JSON-LD with the byline ("Xuanwo • January 12, 2026" vs author "Search and Retrieval", date 2026-12-24).
2. Read `robots.txt` (allows all) and `sitemap.xml` (152 `/blog/` URLs) and saved the first 60 posts as served.
3. `audit/audit.py` (Python `html.parser`, no regex over tags) reads, for each page: the byline names (`/author/` links inside `div.blog-post-data_wrapper`), the printed date (the `div.t-body-xxsmall` in the same wrapper), the categories, and the `BlogPosting` JSON. It counts mismatches and writes `results.json` and `REPORT.md`.
4. Clues that it's a field-binding problem: the author always equals a category name; 19 posts share one timestamp to the millisecond (`2026-12-24T02:30:31.926Z`), which matches a bulk publish; 37 posts have `datePublished` later than `dateModified`.

## The fix and the design choices

- `fix/blogposting-fix.mjs`, `fixBlogPostingHtml(html)`, rewrites only the inside of that one script block. It takes the author and date from what the page shows a reader, because structured data should describe what is on the page.
- Ambiguity rule: when the page doesn't show a value, don't invent one. Case studies have no byline, so `author` is removed rather than guessed (their hidden search index names the customer company, which isn't the author). No printed date means the date is left alone.
- Safety rule: return the page unchanged on anything unexpected (zero or two `BlogPosting` blocks, bad JSON, a non-blog canonical address, any exception in the Worker).
- Byte safety: the tests check that every byte before and after the block is identical, and that a second run changes nothing.
- `<` is written as `\u003c` in the JSON, so text like `</script>` in a name can't end the script tag early.
- The Worker (`fix/worker.mjs`) is the no-CMS-access option. The real fix is rebinding two fields in the Webflow template, which is the first item in the README's content-team list.

## Tests

- `tests/test.mjs`: on every saved page, each of 5 checks runs on the unfixed page first (each must fail somewhere), then on the fixed page (all must pass). Plus byte checks, idempotency, unchanged unrelated fields, and 9 edge-case checks on small hand-written pages.
- `tests/worker_test.mjs`: the Worker with `fetch` stubbed: rewrites blog HTML, passes through other paths, HEAD, JSON, 404 and unexpected pages, keeps headers and drops a stale `content-length`.
- The Python audit is a separate reader, so the before and after counts don't depend on the fix's own parser.

## Five questions you might get

1. **Why not just fix it in Webflow?** That's the right long-term fix, and the README says so first. The Worker helps only if marketing can't change the template right away. It is under 200 lines, has no dependencies, and is easy to remove.
2. **How do you parse HTML in a Worker without a DOM?** A small quote-aware tag scanner that finds the one wrapper `div` and counts nesting to its matching close. Script and style contents are skipped. It's checked by an independent Python parser and by the byte-for-byte tests. With more time I'd move it to Cloudflare's streaming `HTMLRewriter`.
3. **Why a date-only `datePublished`?** The page prints only a date. ISO 8601 dates without a time are valid in schema.org, and adding a time would be making one up.
4. **What if a post has two authors?** The byline lists both, and the fix writes an array of two `Person` objects. The test compares the sorted name lists.
5. **Is the Worker a performance risk?** It buffers only blog HTML (about 400 KB) and does one linear scan. Everything else passes through as a stream. A Webflow template fix has no runtime cost at all, which is another reason to prefer it.
