// node tests/test.mjs <live_dir> <fixed_dir>
// For every saved page: each check runs on the unfixed page first and must FAIL
// there (so "0 failures" can't come from a check that checks nothing), then the
// fix runs and every check must pass. Also: bytes outside the JSON-LD block are
// unchanged, the fix is idempotent, and edge cases return the page untouched.
import fs from "node:fs"; import path from "node:path";
import { fixBlogPostingHtml, readByline, decodeEntities } from "../fix/blogposting-fix.mjs";

const [liveDir, fixedDir] = process.argv.slice(2);
if (!liveDir || !fixedDir) { console.error("usage: node tests/test.mjs <live_dir> <fixed_dir>"); process.exit(2); }
fs.mkdirSync(fixedDir, { recursive: true });
let checks = 0, failures = 0;
const ok = (cond, msg) => { checks++; if (!cond) { failures++; console.log("FAIL " + msg); } };

const CATEGORIES = ["announcement","applications","autonomous vehicles","case study","community","curation",
  "engineering","feature engineering","fintech","gaming","newsletter","physical ai","search and retrieval","training"];

function blogPosting(html) {
  const out = [];
  for (const m of html.matchAll(/<script\b[^>]*type="application\/ld\+json"[^>]*>([\s\S]*?)<\/script>/gi)) {
    try { const o = JSON.parse(m[1]); if (o["@type"] === "BlogPosting") out.push(o); } catch {}
  }
  return out.length === 1 ? out[0] : null;
}
const names = (a) => (Array.isArray(a) ? a : a ? [a] : []).map((x) => x.name);

// Each check returns true when the page is right.
function checksFor(html) {
  const ld = blogPosting(html); const by = readByline(html);
  const n = names(ld?.author);
  return {
    "author is not a category": n.every((x) => !CATEGORIES.includes(x.toLowerCase())),
    "author matches the page": by && by.authors.length ? JSON.stringify(n.sort()) === JSON.stringify(by.authors.map((a) => a.name).sort()) : n.length === 0,
    "datePublished matches the page": !(by && by.date) || (ld?.datePublished || "").slice(0, 10) === by.date,
    "url is absolute": /^https:\/\//.test(ld?.url || ""),
    "no HTML entities in headline/description": ["headline", "description"].every((k) => typeof ld?.[k] !== "string" || decodeEntities(ld[k]) === ld[k]),
  };
}

const files = fs.readdirSync(liveDir).filter((f) => f.endsWith(".html")).sort();
const failedBefore = {};
for (const f of files) {
  const html = fs.readFileSync(path.join(liveDir, f), "utf8");
  const before = checksFor(html);
  for (const [k, v] of Object.entries(before)) if (!v) failedBefore[k] = (failedBefore[k] || 0) + 1;
  const r = fixBlogPostingHtml(html);
  fs.writeFileSync(path.join(fixedDir, f), r.html, "utf8");
  ok(r.changed, `${f}: fix changed nothing (${r.reason})`);
  if (!r.changed) continue;
  const after = checksFor(r.html);
  for (const [k, v] of Object.entries(after)) ok(v, `${f}: after fix, "${k}" fails`);
  const [s, e, e2] = r.range;
  ok(r.html.slice(0, s) === html.slice(0, s), `${f}: bytes before the JSON-LD block changed`);
  ok(r.html.slice(e2) === html.slice(e), `${f}: bytes after the JSON-LD block changed`);
  ok(Buffer.byteLength(r.html.slice(0, s)) + Buffer.byteLength(r.html.slice(e2)) === Buffer.byteLength(html) - Buffer.byteLength(html.slice(s, e)), `${f}: byte count outside block`);
  ok(!fixBlogPostingHtml(r.html).changed, `${f}: second run changed the page again`);
  const ldBefore = blogPosting(html), ldAfter = blogPosting(r.html);
  for (const k of Object.keys(ldBefore)) {
    if (["author", "datePublished", "url", "headline", "description"].includes(k)) continue;
    ok(JSON.stringify(ldBefore[k]) === JSON.stringify(ldAfter[k]), `${f}: unrelated field ${k} changed`);
  }
}
// Known-bad sample: every check must have failed on at least one unfixed page.
for (const k of Object.keys(checksFor(""))) ok((failedBefore[k] || 0) > 0, `check "${k}" never failed on the unfixed pages`);

// Edge cases (small hand-written pages, not LanceDB's HTML).
const head = (ld, canon = "https://www.lancedb.com/blog/x") =>
  `<html><head><link href="${canon}" rel="canonical"><script type="application/ld+json">${ld}</script></head><body>` +
  `<div class="blog-post-data_wrapper"><div><a href="https://www.lancedb.com/author/a-b" class="t-body-xxsmall">A &amp; B &lt;/script&gt;</a></div><div>•</div><div class="t-body-xxsmall">May 5, 2024</div></div></body></html>`;
const good = JSON.stringify({ "@type": "BlogPosting", headline: "H &#39;x&#39;", url: "/blog/x", datePublished: "2026-12-24T00:00:00Z", author: { "@type": "Person", name: "Engineering" }, publisher: { name: "LanceDB" } });
let r = fixBlogPostingHtml(head(good));
ok(r.changed && blogPosting(r.html)?.datePublished === "2024-05-05", "edge: date from page");
ok(names(blogPosting(r.html)?.author)[0] === "A & B </script>", "edge: entities in byline decoded");
ok((r.html.match(/<\/script>/gi) || []).length === 1, "edge: a '</script>' in a byline name can't close the script early");
ok(blogPosting(r.html)?.headline === "H 'x'", "edge: entities in headline decoded");
ok(!fixBlogPostingHtml(head("{not json")).changed, "edge: unparseable JSON-LD left alone");
ok(!fixBlogPostingHtml(head(good, "https://www.lancedb.com/pricing")).changed, "edge: non-blog page left alone");
ok(!fixBlogPostingHtml(head(good).replace("</head>", `<script type="application/ld+json">${good}</script></head>`)).changed, "edge: two BlogPosting blocks left alone");
ok(!fixBlogPostingHtml("<html><body>no structured data</body></html>").changed, "edge: page without JSON-LD left alone");
const noDate = head(good).replace('<div class="t-body-xxsmall">May 5, 2024</div>', "");
ok(blogPosting(fixBlogPostingHtml(noDate).html)?.datePublished === "2026-12-24T00:00:00Z", "edge: no date on page -> date left as is");

console.log(`${files.length} pages, ${checks} checks, ${failures} failures`);
console.log("checks failing on unfixed pages: " + JSON.stringify(failedBefore));
process.exit(failures ? 1 : 0);
