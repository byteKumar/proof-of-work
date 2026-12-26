# Walkthrough (for Chaman, read before any Dremio call)

## What this is
An audit of Dremio's public docs site (docs.dremio.com, built with Docusaurus 3.5.2) and a post-build script that fixes two head-tag problems on every page:
1. `og:image` and `twitter:image` name `/img/docusaurus-social-card.jpg`, which returns 404. Link previews (Slack, LinkedIn, X) have no image to show.
2. `description` / `og:description` on the SQL function pages is the "Categories: Math"-style line, because Docusaurus takes the first Markdown paragraph as the description, and the Categories line sits above the title. Search snippets and previews show that line instead of what the function does.

Numbers (all from `audit/results.json` of the Dec 26 run): 59 pages read (58 of 290 function pages, every fifth alphabetically, plus the docs home). Broken image on 59 of 59. Category-line description on 58 of 58. Only 26 distinct descriptions across 58 pages before, 58 after.

## How it works
- `audit/download.py`: plain GETs, one a second, of the URLs in `audit/urls.txt`; also records the HTTP status of the share image (404) and of the replacement image used in the example (200).
- `fix/meta.py`: parses `<meta>` tags in `<head>` with a regex that accepts any attribute order, either quote style and `/>`. `summary()` finds the first `<p>` after the `</header>` that wraps the `<h1>` inside `.theme-doc-markdown`, strips tags, takes the first sentence, caps at 160 characters.
- `fix/fix_meta.py`: for each page, collects edits (start, end, new tag) and applies them from the end backwards so offsets stay valid. Only the `content` value is rewritten. Reads and writes with `newline=''` so line endings are untouched.
- `audit/audit.py`: counts problems per page and writes `results.json` and `REPORT.md`; run it on the original pages and on the fixed copies.
- `tests/test_fix.py`: 423 checks over the 59 saved pages plus a hand-written page in server form. Every check also runs on the unfixed page and must fail there; a do-nothing fixer fails 182 checks.

## Design choices
- Post-build HTML rewrite instead of a source patch: I don't have their docs repo. The README names the real source fix (`themeConfig.image`, and `description:` front matter or moving the Categories line).
- No guessing: the image is a required flag, because which image to use is a brand decision. A page without the expected header/summary keeps its description.
- Byte-for-byte safety: the test removes all `content="..."` values and compares the rest of the page.

## Also noticed (in the README, not fixed)
LISTAGG example 2 uses `', '` but shows `; ` in the result. LSHIFT, TO_DATE, TO_TIMESTAMP repeat two examples each. `/current/` and `/26.x/` both self-canonical.

## Questions an interviewer might ask
1. **Why not fix it in Docusaurus config?** That is the right fix, and it's a two-line change: `themeConfig.image` and front matter. The script is for showing the result without their source, and it works as a post-build step until the source change lands.
2. **How do you know Docusaurus picks the first paragraph?** Docusaurus documents that a page with no `description` front matter gets one from the first lines of content. The built pages confirm it: the description equals the Categories line, the first paragraph in `.theme-doc-markdown`.
3. **Why regex and not an HTML parser?** I need to change a few attribute values and leave every other byte alone. A parser re-serializes the document and changes whitespace, quoting and entity encoding. The regex is limited to `<meta>` tags inside `<head>`, and the tests cover attribute order, quotes and self-closing tags.
4. **What if a summary contains quotes or `&`?** It's escaped with `html.escape(quote=True)`; there's a test for it.
5. **How would you stop this coming back?** A CI check on the build output: fail if any page's `og:image` returns non-200 or any description starts with "Categories" or "#". `audit/audit.py` is close to that already.
