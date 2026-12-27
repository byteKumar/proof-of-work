'use strict'
// usage: node tests/test_partial.js DOCS_UI_CHECKOUT SAVED_PAGES_DIR
// For every saved page, renders head-meta.hbs from the patched checkout and checks the new tags.
// The same checks then run on the unpatched partial (git show <base>:src/partials/head-meta.hbs),
// where every page has to fail: a "0 failed" that also passes the unpatched partial would mean the
// checks test nothing.
const fs = require('fs')
const path = require('path')
const { execFileSync } = require('child_process')
const { makeRenderer, contextFor } = require('./render')
const { readHead } = require('./facts')

const BASE = '6c920df250e335ed24adb077002352350be1d180'
const [checkout, dir] = process.argv.slice(2)
if (!checkout || !dir) { console.error('usage: node tests/test_partial.js DOCS_UI_CHECKOUT SAVED_PAGES_DIR'); process.exit(2) }

function checksFor (facts, rendered) {
  const got = readHead(rendered + '</head>')
  const c = []
  const ok = (name, pass) => c.push({ name, pass: !!pass })
  ok('og:title is the page title', got.og['og:title'] === facts.title)
  ok('og:url is the canonical URL', facts.canonical ? got.og['og:url'] === facts.canonical : !('og:url' in got.og))
  ok('og:description is the meta description', facts.description !== null ? got.og['og:description'] === facts.description : !('og:description' in got.og))
  ok('og:type is article', got.og['og:type'] === 'article')
  ok('og:site_name is Couchbase Docs', got.og['og:site_name'] === 'Couchbase Docs')
  ok('twitter:card is summary', got.twitter['twitter:card'] === 'summary')
  ok('no og:image (left to the docs team)', !('og:image' in got.og))
  ok('meta description unchanged', got.description === facts.description)
  return c
}

function run (render, label) {
  const pages = fs.readdirSync(dir).filter((n) => n.endsWith('.html')).sort()
  let checks = 0; let failed = 0; const failedPages = new Set()
  for (const n of pages) {
    const facts = readHead(fs.readFileSync(path.join(dir, n), 'utf8'))
    for (const c of checksFor(facts, render(contextFor(facts)))) {
      checks++
      if (!c.pass) { failed++; failedPages.add(n) }
    }
  }
  console.log(`${label}: ${pages.length} pages, ${checks} checks, ${failed} failed, ${failedPages.size} pages with a failure`)
  return { pages: pages.length, checks, failed, failedPages: failedPages.size }
}

// Edge cases a real title can have: markup, a double quote, an entity, no description, no canonical.
function edgeCases (render) {
  const cases = [
    { title: 'Use <code>xattrs</code> in filters', want: 'Use xattrs in filters' },
    { title: 'The "sync" function', want: 'The "sync" function' },
    { title: 'Users &amp; Roles', want: 'Users & Roles' },
  ]
  let failed = 0
  for (const k of cases) {
    const out = render(contextFor({ title: k.title, description: null, canonical: null }))
    const got = readHead(out + '</head>')
    const tagCount = (out.match(/property="og:title"/g) || []).length
    if (got.og['og:title'] !== k.want || tagCount !== 1) { failed++; console.log('  edge case failed:', k.title, '->', got.og['og:title']) }
    if ('og:description' in got.og || 'og:url' in got.og) { failed++; console.log('  edge case wrote a tag with no value:', k.title) }
  }
  console.log(`edge cases: ${cases.length} titles, ${failed} failed`)
  return failed
}

const patched = run(makeRenderer(checkout), 'patched partial')
const edge = edgeCases(makeRenderer(checkout))
const baseSource = execFileSync('git', ['-C', checkout, 'show', `${BASE}:src/partials/head-meta.hbs`], { encoding: 'utf8' })
const unpatched = run(makeRenderer(checkout, { headMetaSource: baseSource }), 'unpatched partial (must fail)')

const good = patched.failed === 0 && edge === 0 && unpatched.failedPages === unpatched.pages
console.log(good ? 'PASS' : 'FAIL')
process.exit(good ? 0 : 1)
