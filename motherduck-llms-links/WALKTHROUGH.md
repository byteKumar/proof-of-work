# Walkthrough (for Chaman, read before any MotherDuck call)

## What this is, in one minute

MotherDuck publishes "llms.txt" bundles: plain-text files that pack many docs pages into one file so an AI agent (Claude, Cursor, their own MCP `ask_docs_question` flow) can read the docs in one fetch. Their `robots.txt` advertises them to agents.

Each bundle is made by concatenating the Markdown source of many pages. The links inside that Markdown were written for Docusaurus, which resolves them at build time when it renders the HTML page: `/key-tasks/dives/` means "docs root + key-tasks/dives", and `./datasets.mdx` means "the file next to this one". In the bundle nobody resolves them, so an agent resolves them the normal way, against the bundle's URL. `/key-tasks/dives/` becomes `https://motherduck.com/key-tasks/dives/` (no `/docs`, so 404), and `./datasets.mdx` becomes `.../sample-data-queries/datasets.mdx` (a file name, not a page, so 404).

Result: 3,023 of 3,741 links to doc pages in the 51 bundles I read lead to a 404. The HTML site is fine.

## How the audit works (`audit/`)

- `linklib.py` walks a bundle line by line, skips fenced code blocks, remembers the last `Source:` line (which page the text came from), and finds every Markdown link `](...)`.
- `classify()` resolves each link with `urljoin(bundle_url, link)`, the same rule a browser or an agent uses, then checks the result against both sitemaps. Full URLs outside `/docs/`, images and external links are not judged. That's deliberate: the main sitemap may not list every marketing page, and sitemaps never list images.
- `audit.py` adds it all up into `results.json` and `REPORT.md`. It makes no network requests.

## How the fix works (`fix/fix_links.py`)

1. Take the page the text came from (the `Source:` line), for example `docs/key-tasks/sharing-data/sharing-overview`.
2. Work out the file the link points to the way Docusaurus does: root links (`/x/y`) are relative to the docs root, and relative links (`./a.md`, `../b.mdx`) are relative to the source file's folder.
3. Turn the file path into a page path: drop `.md`/`.mdx`, and map `folder/folder` and `folder/index` to `folder/` (Docusaurus's rule for a category's index page).
4. Keep the new URL only if it is in `docs/sitemap.xml`, and only if exactly one page matches. Otherwise leave the link as written.

One subtlety: for a relative link I try two folders, because the `Source:` line can't always tell you whether the page was `foo.md` or `foo/index.md`. If the two give different real pages, it's ambiguous and I leave it alone (5 cases today).

## Key design choices

- **Sitemap as the source of truth.** No guessing and no requests: if the sitemap doesn't have the page, the script doesn't invent it.
- **Post-build, not a source change.** It works on the generated files, so they can drop it in today without touching hundreds of Markdown files.
- **Byte-for-byte safety.** The test strips every link target and `Source:` line from before and after and requires the rest to be identical.
- **Known-bad sample first.** The test opens with a small fake bundle full of bad links. If those aren't caught and fixed exactly, the run stops. I also broke the fixer on purpose once (made it do nothing) and confirmed the test failed.

## Five questions they might ask

1. **Why not just fix the generator?** That's the right long-term fix: emit the absolute URL Docusaurus already computes for the HTML. The script is the bridge until then, and the sitemap check works as a CI test after they change the generator too.
2. **How do you know they're really 404s and not redirects?** I fetched five of them: all five returned 404, and the intended `/docs/...` page returned 200 (see `evidence/status-checks.txt`). The other 3,018 are judged by the sitemap. They follow the same patterns, but I didn't fetch each one.
3. **What about anchors like `#schema`?** In a bundle, `#schema` points at the bundle file, not the page. The fix rewrites it to the page URL plus the anchor. It doesn't check that the anchor exists on the page.
4. **Why are 14 still broken?** 10 use a `/documentation/` prefix that isn't a docs path (probably an old path), and 4 are an ambiguous `./index.md`. A person has to decide those.
5. **What would you do next?** Run it in CI on every docs build: fail if any bundle link misses the sitemap. Then check image links against the build output folder, and do the same for the per-page `.md` copies.

## Ways to extend it

- A Node version as a Docusaurus `postBuild` plugin, so it runs inside their existing build.
- Anchor checking: parse heading slugs from the bundle itself and flag `#anchors` that don't exist.
- The SQL side: a parse check of every ```sql block with `duckdb.extract_statements` flagged five samples on the S3 and Azure pages with missing semicolons between statements.
