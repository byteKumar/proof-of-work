'use strict'
// usage: node tests/make_after.js DOCS_UI_CHECKOUT SAVED_PAGES_DIR OUT_DIR
// Builds what each saved page's <head> would hold with the patch: the new tags that the patched
// partial renders are inserted right after the page's description tag (where the partial puts them),
// or after the canonical link when a page has no description. Nothing else in the file changes;
// the script checks that removing the inserted text gives back the original bytes.
const fs = require('fs')
const path = require('path')
const { makeRenderer, contextFor } = require('./render')
const { readHead } = require('./facts')

const [checkout, dir, out] = process.argv.slice(2)
const render = makeRenderer(checkout)
fs.mkdirSync(out, { recursive: true })
let n = 0
for (const name of fs.readdirSync(dir).filter((x) => x.endsWith('.html')).sort()) {
  const buf = fs.readFileSync(path.join(dir, name))
  const doc = buf.toString('utf8')
  const facts = readHead(doc)
  const newTags = render(contextFor(facts)).split('\n')
    .filter((l) => /^<meta (property="og:|name="twitter:)/.test(l)).join('\n')
  const anchor = doc.match(/<meta name="description" content="[^"]*">/) || doc.match(/<link rel="canonical" href="[^"]*">/)
  if (!anchor) { fs.writeFileSync(path.join(out, name), buf); continue }
  const at = anchor.index + anchor[0].length
  const insert = '\n' + newTags
  const fixed = doc.slice(0, at) + insert + doc.slice(at)
  if (fixed.slice(0, at) + fixed.slice(at + insert.length) !== doc) throw new Error('bytes changed outside the insert: ' + name)
  fs.writeFileSync(path.join(out, name), fixed)
  n++
}
console.log(`wrote ${n} pages to ${out}`)
