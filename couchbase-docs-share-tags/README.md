# Couchbase docs: no share-preview tags on any App Services page, with a patch for docs-ui

I was looking at the Capella docs on docs.couchbase.com and noticed that the page `<head>` has a title, a description and a canonical link, but no Open Graph or Twitter card tags at all. Those are the tags Slack, Teams, LinkedIn and X read when someone pastes a link, so a shared docs link gives them nothing to build a preview from and each app guesses. I read all 55 pages listed in the App Services sitemap (`sitemap-app-services.xml`) and none of them has a single `og:` or `twitter:` tag. The tags come from one template in the open-source [couchbase/docs-ui](https://github.com/couchbase/docs-ui) repo, so I wrote a small patch for it (15 lines in that template and a 6-line helper) and tested it against all 55 saved pages.

I'm not affiliated with Couchbase. Everything here came from public, logged-out pages and the public docs-ui repository. Details are under **Method** below.

## What I found (live pages, Dec 27 2026)

| Check | Before | With the patch |
| --- | --- | --- |
| Pages with no `og:` tag at all | 55 of 55 | 0 of 55 |
| Pages with no `twitter:card` | 55 of 55 | 0 of 55 |
| Pages whose `og:url` is not the canonical URL (missing) | 55 of 55 | 0 of 55 |
| Pages with a meta description that no `og:description` carries | 45 of 55 | 0 of 55 |
| Pages with no meta description at all | 10 of 55 | 10 of 55 (content, see below) |

Full results: [audit/REPORT.md](audit/REPORT.md), [audit/results.json](audit/results.json). With the patch: [audit/after/REPORT.md](audit/after/REPORT.md). Every tag in the `<head>` of the Log Streaming page: [evidence/head-tags-log-streaming.txt](evidence/head-tags-log-streaming.txt).

![The App Services Log Streaming page on docs.couchbase.com](evidence/log-streaming-page.png)

This isn't only App Services. The tags are written by `src/partials/head-meta.hbs` in docs-ui, which every docs.couchbase.com page uses, and that file has no `og:` or `twitter:` line at commit `6c920df` (Dec 26 2026). I also fetched the Couchbase Server introduction page and it has none either.

## The patch

[`fix/docs-ui-share-tags.patch`](fix/docs-ui-share-tags.patch), against couchbase/docs-ui `6c920df250e335ed24adb077002352350be1d180`. It adds these lines to `head-meta.hbs`, right after the existing description tag, plus one small helper (`src/helpers/og-text.js`):

| Tag | Value | When |
| --- | --- | --- |
| `og:title` | the page title, without " \| Couchbase Docs" | always (page title, or the layout's default title) |
| `og:description` | the same text as the existing meta description | only when the page has one |
| `og:url` | the canonical URL the page already declares | only when there is one |
| `og:type` | `article` for docs pages, `website` otherwise | always |
| `og:site_name` | the site title, "Couchbase Docs" | when the site has a title |
| `twitter:card` | `summary` | always |

How it stays safe:

- It only adds tags. Nothing that is there today changes, and the test checks that the meta description is the same before and after.
- It reuses values the page already has (title, description, canonical URL), so there's nothing new to keep in sync.
- A tag with no value is left out instead of written empty: no description means no `og:description`, no canonical means no `og:url`.
- `og-text` strips markup from the title and escapes double quotes, so a title like ``Use `xattrs` in filters`` or one with a `"` in it can't break the attribute. Entities that Asciidoctor already wrote (`&amp;`) are kept as they are.
- It sets no `og:image`. The repo has logos (203x47 and 180x40 pixels) but no image sized for a preview card, and picking one is a decision for the docs team. `twitter:card` is `summary` for the same reason; switch it to `summary_large_image` once there is a card image.

## Check it yourself

```
python3 audit/download.py .cache/live                                   # saves the 55 pages, one request a second
python3 audit/audit.py .cache/live --out .cache/before                  # counts before
python3 tests/test_audit.py                                             # the audit flags 5 known-bad pages
git clone https://github.com/couchbase/docs-ui.git .cache/docs-ui
git -C .cache/docs-ui checkout 6c920df250e335ed24adb077002352350be1d180
git -C .cache/docs-ui apply ../../fix/docs-ui-share-tags.patch
(cd tests && npm install)
node tests/test_partial.js .cache/docs-ui .cache/live                   # 55 pages, 440 checks
node tests/make_after.js .cache/docs-ui .cache/live .cache/after
python3 audit/audit.py .cache/after --out .cache/after-report           # counts with the patch
```

Needs Python 3 and Node.js; the only package is `handlebars`. The saved HTML isn't committed, so the first command downloads it; the URLs are in [audit/urls.txt](audit/urls.txt).

`tests/test_partial.js` renders the real `head-meta.hbs` from the patched checkout with Handlebars, once per saved page, using that page's own title, description and canonical URL, and checks every new tag. It then runs the same checks on the unpatched file (`git show 6c920df:src/partials/head-meta.hbs`), where every page has to fail; it does (320 of 440 checks), so the "0 failed" isn't from checks that test nothing. Three extra titles cover markup, a double quote and an entity. `tests/make_after.js` puts the rendered tags into each saved page and checks that removing them gives back the original bytes.

## For the docs team (needs a person)

- Pick a share image (a 1200x630 card with the Couchbase Docs name works well in Slack and LinkedIn) and add `og:image` plus `twitter:card` = `summary_large_image`.
- 10 of the 55 App Services pages have no `:description:` attribute, so search engines and previews have no summary for them: `connect-apps-to-endpoint`, `cors-configuration-for-app-services`, `delta-sync`, `import-filters`, `resync` (App Endpoints), `migrate-sync-metadata`, the three REST API references (`rest_api_admin`, `rest_api_metric`, `rest_api_public`) and `create-app-role`. The full list is in [audit/REPORT.md](audit/REPORT.md).

## Also noticed, not fixed here

- 52 of the 55 pages have two `<h1>` elements. The first is "For AI agents:" inside a block that is hidden (`display:none`, `aria-hidden="true"`), so visitors and screen readers don't see it. Crawlers that read the raw HTML still list it as the page's first level-1 heading. A `<p>` or `<strong>` there would keep the note without competing with the page title.

## Method

Read-only. I fetched `robots.txt` (which allows these pages for all crawlers), `sitemap.xml`, `sitemap-app-services.xml` and the 55 pages it lists, with plain GETs through a batch fetcher set to one page at a time (it briefly ran up to three at once; the 55 pages took about 100 seconds). The audit reads only the tags in `<head>`; the saved copies came from a fetcher that runs the page, and `tests/test_audit.py` also runs the audit on hand-written pages in the forms a server can send (single quotes, other attribute order, `/>`). No forms, no login, no security testing. The saved HTML isn't committed. Before publishing I fetched four pages again (three App Services pages and the Couchbase Server introduction) and none had an `og:` or `twitter:` tag.

## About me

Chaman Kumar. MS in Computer Science at Northeastern (December 2026), two years as a software engineer at AKQA, and SDE intern on Amazon Redshift in 2026. [GitHub](https://github.com/bytekumar) · [LinkedIn](https://www.linkedin.com/in/chamankumar5)

Built by Chaman Kumar with AI-assisted tooling. The patch follows docs-ui's MPL-2.0 licence; everything else here is MIT licensed.
