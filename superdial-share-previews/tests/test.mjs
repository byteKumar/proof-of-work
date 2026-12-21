// node tests/test.mjs <live-html-dir> [fixed-html-out-dir]
import fs from 'node:fs'; import path from 'node:path'; import assert from 'node:assert/strict';
import { addShareTags, DEFAULT_IMAGE } from '../fix/share-tags.mjs';
const dir = process.argv[2], outDir = process.argv[3];
if (outDir) fs.mkdirSync(outDir, { recursive: true });
let checks = 0, pages = 0;
const ok = (c, m) => { assert.ok(c, m); checks++; };
for (const f of fs.readdirSync(dir).filter((x) => x.endsWith('.html')).sort()) {
  const html = fs.readFileSync(path.join(dir, f), 'utf8');
  const name = f.slice(0, -5);
  const isFor = name.startsWith('for_');
  const canon = html.match(/<link href="([^"]+)" rel="canonical"\s*\/?>/)[1];
  const pathname = new URL(canon).pathname;
  const out = addShareTags(html, { pathname });
  if (!isFor) { ok(out === html, name + ': non-/for page must be byte-identical'); }
  else {
    pages++;
    const m = out.match(/<meta content="[^"]*" property="og:title">[\s\S]*?name="twitter:card">/);
    ok(m, name + ': block inserted');
    ok(out.replace(m[0], '') === html, name + ': removing the block gives back the original, byte for byte');
    ok(out.includes(`property="og:url">`) && out.includes(`<meta content="${canon}" property="og:url">`), name + ': og:url equals canonical');
    const title = html.match(/<title>(.*?)<\/title>/)[1];
    ok(out.includes(`<meta content="${title.replace(/&amp;/g, '&').replace(/&/g, '&amp;')}" property="og:title">`), name + ': og:title equals <title>');
    ok(out.includes(`property="og:image"`) && out.includes(DEFAULT_IMAGE), name + ': image set');
    ok((out.match(/property="og:title"/g) || []).length === 1, name + ': exactly one og:title');
    ok(addShareTags(out, { pathname }) === out, name + ': running twice changes nothing');
    ok(out.length - html.length < 1500, name + ': page grows by under 1.5 KB');
  }
  if (outDir) fs.writeFileSync(path.join(outDir, f), out);
}
// edge cases
ok(addShareTags('<html><head></head></html>', { pathname: '/for/x' }) === '<html><head></head></html>', 'page without title/description is left alone');
ok(addShareTags('<head><title>t</title><meta content="d" name="description"><link href="https://x/for/y" rel="canonical"></head>', { pathname: '/blog/y' }).includes('og:') === false, 'other paths untouched');
console.log(`${pages} /for pages and ${checks} checks passed`);
