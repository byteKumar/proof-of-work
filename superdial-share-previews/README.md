# SuperDial customer pages: share previews and a drop-in fix

While reading SuperDial's site I noticed that the 45 pages under `/for/` (one per customer, such as "SuperDial for Gastro Health") carry a title and description but no share-preview tags. The home page, the platform page, the careers page and the blog post I checked all have them. Link-preview crawlers read those tags and don't run JavaScript, so a customer link pasted into LinkedIn, Slack or iMessage has no preview image and no large card on X (I haven't pasted one into those apps; this is from the page source). I audited all 45 and wrote a small edge-worker snippet that adds the tags. It's tested on all 45 saved pages.

I'm not affiliated with SuperDial. Everything here came from public pages, read the way a browser reads them. Details are under **Method** below.

## What I found (live pages, Dec 21 2026)

| Problem | Before | After the fix |
| --- | --- | --- |
| No `og:title`, `og:description`, `og:image` or `og:url` | 45 of 45 | 0 |
| No `twitter:card` (so no large image card on X) | 45 of 45 | 0 |
| Title, meta description and canonical URL present and correct | 45 of 45 | 45 of 45, untouched |

Checked and fine on all 45: one `<h1>`, canonical URL, meta description, no `noindex`, no template leftovers, no images missing `alt`. The same checks on four other pages (home, platform, careers, one blog post) found share tags on all four.

Full results: [audit/REPORT.md](audit/REPORT.md), [audit/results.json](audit/results.json). After the fix: [audit/after/REPORT.md](audit/after/REPORT.md). The head tags of one page before and after: [evidence/head-tags-gastro-health.txt](evidence/head-tags-gastro-health.txt). Page screenshot: [evidence/for-gastro-health.png](evidence/for-gastro-health.png).

## The fix

[`fix/share-tags.mjs`](fix/share-tags.mjs) is one function. On `/for/<customer>` pages only, it inserts one block of tags just before `</head>`:

- `og:title` and `twitter:title` from the page's own `<title>`
- `og:description` and `twitter:description` from the page's own meta description
- `og:url` from the page's own canonical URL
- `og:image` and `twitter:image`: the image your other pages already use (`OG Superdial v2.png`)
- `og:type` website and `twitter:card` summary_large_image

[`fix/worker.mjs`](fix/worker.mjs) wraps it as a Cloudflare Worker for the route `www.superdial.com/for/*`. If the site isn't behind Cloudflare, the function drops into any edge or proxy layer.

How it stays safe:

- It only inserts. Removing the block gives back the original page byte for byte (tested on every page).
- It skips pages that already have `og:` tags, pages outside `/for/`, and pages missing a title, description or canonical URL.
- If anything throws, the worker returns the origin response.

The no-code route is Webflow's own setting: Page Settings, Open Graph Settings, switch on "Use title/description" and set an image, once per page, or once on the template if the pages come from a CMS collection.

## Check it yourself

```
node audit/fetch.mjs .cache/live                     # saves the 49 public pages, one request per second
node tests/test.mjs .cache/live .cache/fixed        # 45 pages, 366 checks
python3 audit/audit.py --html-dir .cache/live        # counts before
python3 audit/audit.py --html-dir .cache/fixed       # counts after
```

Needs Node 18 or newer and Python 3. The saved HTML is not committed, so the first command downloads it: the URLs are listed in [audit/urls.txt](audit/urls.txt). After deploying, paste any `/for/` link into LinkedIn's Post Inspector or opengraph.xyz; it should show the title, description and image.

## For the content team (needs a person)

- The image is the generic site image. A per-customer image (or the customer's name on it) would make these previews more useful.
- Descriptions say "How SuperDial's voice AI agents handle payer calls for <Customer>." Fine as a default, but a sentence about that customer's work would read better in a preview.

## Also noticed, not fixed here

- `og:url` is missing on the four other pages I checked (home, platform, careers, one blog post). Harmless when a canonical URL is set, but easy to add.

## Method

Read-only. I fetched public pages, the sitemap and `robots.txt` (which allows everything except `/archive/` and `/dev/`) at a low rate, the same GET a browser makes. 49 pages in all: the 45 `/for/` pages from `sitemap.xml` and four others for comparison. I didn't submit forms, log in anywhere, or run any security testing. The saved HTML is cached locally and not committed. Before publishing I fetched three of the pages again to confirm nothing had changed.

## About me

Chaman Kumar. MS in Computer Science at Northeastern (December 2026), two years as a software engineer at AKQA, and SDE intern on Amazon Redshift in 2026. [GitHub](https://github.com/bytekumar) · [LinkedIn](https://www.linkedin.com/in/chamankumar5)

Built by Chaman Kumar with AI-assisted tooling. MIT licensed.
