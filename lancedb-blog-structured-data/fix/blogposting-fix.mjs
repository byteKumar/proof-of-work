// Corrects the BlogPosting JSON-LD on www.lancedb.com/blog/<slug> pages so it
// says what the page itself shows a reader:
//   author        -> the byline on the page (left out when there is none)
//   datePublished -> the date printed under the title
//   url           -> the absolute canonical URL
//   headline/description -> HTML entities decoded
// Only the text inside that one <script type="application/ld+json"> block
// changes. If the page doesn't look as expected, the original HTML is returned
// unchanged. A date that can't be read from the page is left as it was; an
// author that can't be read from the page is left out. HTML entities such as
// &#39; inside headline/description (script text is never entity-decoded by
// browsers or search engines) are decoded.

const LD_OPEN = /<script\b[^>]*\btype\s*=\s*"application\/ld\+json"[^>]*>/gi;
const MONTHS = ["january","february","march","april","may","june","july",
  "august","september","october","november","december"];

export function decodeEntities(s) {
  return s.replace(/&(#x[0-9a-f]+|#[0-9]+|amp|lt|gt|quot|apos|#39|nbsp);/gi, (m, e) => {
    const k = e.toLowerCase();
    if (k[0] === "#") {
      const n = k[1] === "x" ? parseInt(k.slice(2), 16) : parseInt(k.slice(1), 10);
      return Number.isFinite(n) ? String.fromCodePoint(n) : m;
    }
    return { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: "\u00a0" }[k] ?? m;
  });
}

const squash = (s) => decodeEntities(s.replace(/<[^>]*>/g, "")).replace(/\s+/g, " ").trim();

// Tokenize tags (quote-aware) between start and end. Yields {name, closing, raw, start, end}.
function* tags(html, start = 0, end = html.length) {
  let i = start;
  while (i < end) {
    const lt = html.indexOf("<", i);
    if (lt < 0 || lt >= end) return;
    if (html.startsWith("<!--", lt)) { const c = html.indexOf("-->", lt + 4); i = c < 0 ? end : c + 3; continue; }
    let j = lt + 1, q = null;
    while (j < html.length) {
      const ch = html[j];
      if (q) { if (ch === q) q = null; }
      else if (ch === '"' || ch === "'") q = ch;
      else if (ch === ">") break;
      j++;
    }
    const raw = html.slice(lt, j + 1);
    const m = /^<\s*(\/)?\s*([a-zA-Z][a-zA-Z0-9-]*)/.exec(raw);
    if (m) {
      const tag = { name: m[2].toLowerCase(), closing: !!m[1], raw, start: lt, end: j + 1 };
      yield tag;
      if (!tag.closing && (tag.name === "script" || tag.name === "style")) {
        const close = html.toLowerCase().indexOf("</" + tag.name, j + 1);
        i = close < 0 ? end : close; continue;
      }
    }
    i = j + 1;
  }
}

function attr(raw, name) {
  const m = new RegExp("\\s" + name + "\\s*=\\s*(\"([^\"]*)\"|'([^']*)')", "i").exec(raw);
  return m ? decodeEntities(m[2] ?? m[3]) : null;
}
const hasClass = (raw, c) => (attr(raw, "class") || "").split(/\s+/).includes(c);

// Find the element that starts at tag `open` and return [innerStart, innerEnd].
function elementRange(html, open) {
  let depth = 0;
  for (const t of tags(html, open.start)) {
    if (t.name !== open.name) continue;
    if (!t.closing) depth++;
    else if (--depth === 0) return [open.end, t.start];
  }
  return null;
}

function findByClass(html, cls, from = 0, to = html.length, tagName = null) {
  const out = [];
  for (const t of tags(html, from, to)) {
    if (!t.closing && (!tagName || t.name === tagName) && hasClass(t.raw, cls)) out.push(t);
  }
  return out;
}

export function readByline(html) {
  const wrappers = findByClass(html, "blog-post-data_wrapper", 0, html.length, "div");
  if (wrappers.length !== 1) return null;
  const [a, b] = elementRange(html, wrappers[0]) || [];
  if (a === undefined) return null;
  const authors = [], dates = [];
  for (const t of tags(html, a, b)) {
    if (t.closing) continue;
    if (t.name === "a" && /\/author\//.test(attr(t.raw, "href") || "")) {
      const r = elementRange(html, t); if (r) authors.push({ name: squash(html.slice(...r)), url: attr(t.raw, "href") });
    } else if (t.name === "div" && hasClass(t.raw, "t-body-xxsmall")) {
      const r = elementRange(html, t); if (r) dates.push(squash(html.slice(...r)));
    }
  }
  let date = null;
  for (const d of dates) {
    const m = /^([A-Za-z]+) (\d{1,2}), (\d{4})$/.exec(d);
    const mi = m ? MONTHS.indexOf(m[1].toLowerCase()) : -1;
    if (mi >= 0) { date = `${m[3]}-${String(mi + 1).padStart(2, "0")}-${m[2].padStart(2, "0")}`; break; }
  }
  return { authors, date };
}

function canonicalOf(html) {
  for (const t of tags(html)) {
    if (!t.closing && t.name === "link" && (attr(t.raw, "rel") || "").toLowerCase() === "canonical") return attr(t.raw, "href");
  }
  return null;
}

function blogPostingBlock(html) {
  const found = [];
  for (const m of html.matchAll(LD_OPEN)) {
    const start = m.index + m[0].length;
    const end = html.toLowerCase().indexOf("</script", start);
    if (end < 0) return null;
    let obj; try { obj = JSON.parse(html.slice(start, end)); } catch { continue; }
    if (obj && obj["@type"] === "BlogPosting") found.push({ start, end, obj, text: html.slice(start, end) });
  }
  return found.length === 1 ? found[0] : null;   // zero or several: don't guess
}

const person = (name, url, publisher) =>
  name === publisher ? { "@type": "Organization", name } :
  (url ? { "@type": "Person", name, url } : { "@type": "Person", name });

export function fixBlogPostingHtml(html) {
  const block = blogPostingBlock(html);
  if (!block) return { html, changed: false, reason: "no single BlogPosting block" };
  const canonical = canonicalOf(html);
  const m = canonical && /^https:\/\/www\.lancedb\.com\/blog\/([^/?#]+)\/?$/.exec(canonical);
  if (!m) return { html, changed: false, reason: "not a /blog/<slug> page" };
  const slug = m[1].toLowerCase();
  const ld = structuredClone(block.obj);
  const publisher = ld.publisher && ld.publisher.name;
  const byline = readByline(html);
  const notes = [];

  if (byline && byline.authors.length) {
    ld.author = byline.authors.map((a) => person(a.name, a.url, publisher));
    notes.push("author from byline");
  } else if ("author" in ld) {
    // No byline on the page (case studies): the right author is unclear, so
    // leave it out rather than keep a category name.
    delete ld.author;
    notes.push("author removed (no byline on page)");
  }
  if (ld.author && ld.author.length === 1) ld.author = ld.author[0];

  if (byline && byline.date) { ld.datePublished = byline.date; notes.push("datePublished from page"); }
  else notes.push("datePublished left as is (no date on page)");

  for (const k of ["headline", "description"]) {
    if (typeof ld[k] === "string" && decodeEntities(ld[k]) !== ld[k]) { ld[k] = decodeEntities(ld[k]); notes.push(k + " entities decoded"); }
  }
  if (typeof ld.url === "string" && !/^https?:/.test(ld.url)) { ld.url = canonical; notes.push("url made absolute"); }

  let text = JSON.stringify(ld, null, 2).replace(/</g, "\\u003c");   // never close the script early
  text = "\n" + text + "\n";
  if (JSON.stringify(JSON.parse(text)) === JSON.stringify(block.obj)) return { html, changed: false, reason: "already correct" };
  return { html: html.slice(0, block.start) + text + html.slice(block.end), changed: true, notes, range: [block.start, block.end, block.start + text.length] };
}
