// Saves the audited public pages to a folder so the tests and the audit can run.
// node audit/fetch.mjs [out-dir]   (default .cache/live)
// Plain GET of the URLs in audit/urls.txt, one request per second. Nothing else is sent.
import fs from 'node:fs'; import path from 'node:path';
const here = path.dirname(new URL(import.meta.url).pathname);
const out = process.argv[2] || '.cache/live';
fs.mkdirSync(out, { recursive: true });
const urls = fs.readFileSync(path.join(here, 'urls.txt'), 'utf8').split('\n').map((s) => s.trim()).filter(Boolean);
const nameOf = (u) => {
  const p = new URL(u).pathname.replace(/^\/|\/$/g, '');
  return (p === '' ? 'home' : p.replace(/[\/-]/g, '_')) + '.html';
};
let saved = 0;
for (const u of urls) {
  const r = await fetch(u, { headers: { 'user-agent': 'Mozilla/5.0 (share-preview audit; read-only)' } });
  if (!r.ok) { console.error(`${r.status} ${u}`); process.exitCode = 1; continue; }
  fs.writeFileSync(path.join(out, nameOf(u)), await r.text());
  saved++;
  await new Promise((s) => setTimeout(s, 1000));
}
console.log(`${saved} of ${urls.length} pages saved to ${out}`);
