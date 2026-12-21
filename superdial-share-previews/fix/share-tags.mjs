// Adds Open Graph and Twitter share tags to SuperDial /for/<customer> pages.
// Pure string function: inserts one block just before </head> and changes nothing else.
// Returns the original HTML untouched when the page does not look as expected.
export const DEFAULT_IMAGE =
  'https://cdn.prod.website-files.com/6a295c5ee7351e54c6d2a237/6a66f67df4c11ba71463b5e3_OG%20Superdial%20v2.png';

const esc = (s) => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const unesc = (s) => s.replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');

function metaContent(html, key) {
  for (const m of html.matchAll(/<meta\b[^>]*>/gi)) {
    const t = m[0];
    if (new RegExp('(?:property|name)\\s*=\\s*["\']' + key.replace(/[:]/g, '\\:') + '["\']', 'i').test(t)) {
      const c = t.match(/content\s*=\s*"([^"]*)"/i);
      if (c) return unesc(c[1]);
    }
  }
  return null;
}

export function addShareTags(html, { pathname, image = DEFAULT_IMAGE } = {}) {
  if (!/^\/for\/[^/]+\/?$/.test(pathname || '')) return html;          // customer pages only
  if (/property\s*=\s*["']og:/i.test(html)) return html;                // never double up
  const title = (html.match(/<title[^>]*>([\s\S]*?)<\/title>/i) || [])[1];
  const description = metaContent(html, 'description');
  const canon = (html.match(/<link\b[^>]*rel\s*=\s*"canonical"[^>]*>/i) || [''])[0].match(/href\s*=\s*"([^"]+)"/i);
  const idx = html.indexOf('</head>');
  if (!title || !description || !canon || idx < 0) return html;        // ambiguous: leave the page alone
  const t = esc(unesc(title.trim())), d = esc(description), u = esc(canon[1]), i = esc(image);
  const block =
    `<meta content="${t}" property="og:title">` +
    `<meta content="${d}" property="og:description">` +
    `<meta content="${u}" property="og:url">` +
    `<meta content="${i}" property="og:image">` +
    `<meta content="website" property="og:type">` +
    `<meta content="${t}" name="twitter:title">` +
    `<meta content="${d}" name="twitter:description">` +
    `<meta content="${i}" name="twitter:image">` +
    `<meta content="summary_large_image" name="twitter:card">`;
  return html.slice(0, idx) + block + html.slice(idx);
}
