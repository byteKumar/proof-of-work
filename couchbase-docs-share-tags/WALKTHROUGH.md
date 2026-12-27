# Walkthrough: Couchbase docs share-preview tags

For Chaman, before any Couchbase call. One page.

## What it is

docs.couchbase.com is built with Antora. Antora turns AsciiDoc pages into HTML, and the page frame (header, nav, the `<head>` tags) comes from a "UI bundle". Couchbase's UI bundle is open source: github.com/couchbase/docs-ui. Its `src/partials/head-meta.hbs` writes the description, keywords, Algolia `docsearch:` tags and so on. It writes no Open Graph (`og:`) or Twitter card tags. Those are the tags Slack, Teams, LinkedIn and X read to build a link preview. So all 55 App Services pages (and, from the same template, the rest of the site) have none.

The patch adds six tags to that template, all built from values the page already has: `og:title` (page title), `og:description` (meta description), `og:url` (canonical URL), `og:type`, `og:site_name`, and `twitter:card: summary`. It adds one helper, `og-text`, that strips HTML from the title and escapes `"`.

## How it was checked

1. `audit/audit.py` reads the `<head>` of each saved page and counts problems. Before: 55 of 55 pages with no `og:` tag.
2. `tests/test_partial.js` loads the patched `head-meta.hbs` with the real Handlebars library, renders it once per page with that page's title, description and canonical URL, and checks each tag. 440 checks, 0 failed.
3. The same test renders the unpatched file from git (`6c920df`). Every page fails there (320 checks). That proves the checks can fail.
4. `tests/make_after.js` inserts the rendered tags into each saved page and verifies no other byte changed; the audit on those pages shows 0 of 55.
5. `tests/test_audit.py` feeds the audit five hand-written bad pages; it must flag each one.

## Design choices

- **Reuse, don't invent.** Every value already exists on the page, so nothing new can drift out of sync.
- **Leave out, don't write empty.** `{{#with}}` blocks skip a tag when its value is missing.
- **No og:image.** There is no image of the right size in the repo, and choosing a brand image is the docs team's call. `twitter:card` is `summary` (small card) until there is one.
- **Triple braces for the title.** Antora's page title is HTML (Asciidoctor already escaped `&` as `&amp;`). Double braces would escape it again (`&amp;amp;`). So the helper strips tags and escapes only `"`, and the template uses `{{{ }}}`. The description uses `{{ }}`, the same as the existing description tag.

## Questions an interviewer might ask

1. **Why does this matter if Google already shows the title and description?** Google uses `<title>` and the meta description. Chat and social apps read `og:` tags first; without them each app falls back to its own guess, which differs by app. Docs links get shared in Slack and support threads all the time.
2. **Why patch the template instead of a post-build script?** The template is public and is the single place every page's head comes from. One change fixes every page on every future build. A post-build rewrite would be a workaround for a site whose source you can't change.
3. **How did you make sure the test isn't passing by accident?** It runs against the unpatched template, where all 55 pages must fail, and against three edge-case titles. A checker that checks nothing would pass the unpatched file too.
4. **What would you do next?** Add a share image with the docs team, switch to `summary_large_image`, and add `:description:` to the 10 pages that have none. Then open the PR on docs-ui with the test.
5. **Why only 55 pages?** The audit rules cap a site at 60 pages and one request a second. The App Services sitemap has exactly 55, and the template is shared, so the finding carries to the whole site (checked on one Couchbase Server page too).
