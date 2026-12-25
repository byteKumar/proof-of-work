# Walkthrough (for Chaman)

## What's wrong, in one paragraph
Cockroach Labs' job pages are one Next.js page, `/careers/jobs/`, that reads `?gh_jid=<id>` and shows that job inside Greenhouse's embedded iframe. The page's `<head>` never changes with the job: every job page says `<title>Careers | Cockroach Labs</title>` and `<link rel="canonical" href=".../careers/jobs/">`. A canonical tag tells Google "this URL is a copy of that one, index that one instead", so all seven jobs fold into the job list. The job text lives in the iframe, and the iframe's own document has `<meta name="robots" content="noindex">`. Greenhouse's hosted link redirects back to the company page. Net: no page Google could show in its job search, and every shared link previews as the general careers page.

## How the fix works
`fix/job_meta.mjs` takes the HTML, the URL and the Greenhouse job record and does string surgery on `<head>` only:
1. Checks the path is `/careers/jobs/` and `gh_jid` is digits matching the job record's id.
2. Replaces the generic `<title>` and the job-list canonical. Both must appear exactly once with today's values, or the page is returned untouched.
3. Replaces `og:title`, `og:url`, `twitter:title` where they still hold the generic values.
4. Builds `JobPosting` JSON-LD from the API record (title, decoded HTML description, first-published date, locations) and inserts it before `</head>`, escaping `<` as `\u003c` so the JSON can't close the script tag.
`fix/worker.mjs` is the Cloudflare Worker wrapper: pass the request to the origin, fetch the job JSON from `boards-api.greenhouse.io` with a 10-minute edge cache, apply the function, drop the stale `content-length`, and return the origin response on any error.

## Key design choices
- **Edge worker, not their code.** I don't have their repo. A Worker on one route needs no deploy of the site and can be removed in a minute. The README also says how to do it in their own metadata function, which is the better long-term home.
- **Match exact current values.** If they fix the page themselves, the worker becomes a no-op instead of fighting them.
- **Greenhouse API as the source of truth.** It's public, no key, and it's what their own embed reads, so titles can't drift.
- **Leave out what's ambiguous.** "Global" isn't an address, the Talent Community isn't a job, and employment type isn't in the data, so none of those are guessed.
- **Tests that can fail.** Each check runs first on the unfixed page and must fail there (a known-bad sample), then on the fixed page and must pass. Body bytes after `</head>` are compared exactly.

## Numbers you can quote
7 job pages; 7 of 7 had the job-list canonical and generic title; 0 had JobPosting. After: 7 distinct titles and canonicals, 6 valid JobPostings (the 7th is the Talent Community). 86 checks in `tests/test.mjs`, 7 in `tests/worker_test.mjs`.

## Questions an interviewer might ask
1. **Why does the canonical tag matter so much?** It's a strong hint to Google that the page duplicates another URL. With all seven pointing at `/careers/jobs/`, Google keeps one page and drops the job URLs, so there's nothing for job search to show.
2. **Couldn't Google read the job from the iframe?** Google can render iframes, but the content is attributed to the iframe's URL, and that document says `noindex`. The hosted Greenhouse URL redirects to the company page, so there's no indexable copy anywhere.
3. **Why regex instead of an HTML parser?** The edit is five known tags in `<head>`, matched exactly with a count check. A parser would re-serialize the page and risk changing bytes elsewhere; the test proves everything after `</head>` is identical. On Cloudflare you could also use `HTMLRewriter`, which streams.
4. **What happens when a job closes?** The Greenhouse API returns 404 for that id, the worker returns the origin page untouched, and the page goes back to today's behavior. Adding `validThrough` would need a close date Greenhouse doesn't publish.
5. **How would you know it worked in production?** Rich Results Test on a job URL, then Search Console's Job postings report and the URL Inspection tool to confirm Google picked the job URL as canonical.

## If they ask how to extend it
- Add `baseSalary` from Greenhouse's `pay_transparency` ranges.
- Generate a sitemap of job URLs from the same API.
- Move the logic into the Next.js `generateMetadata` for the jobs page and delete the worker.
