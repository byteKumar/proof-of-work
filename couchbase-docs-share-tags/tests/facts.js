'use strict'
// Reads title, description and canonical from a saved page's <head>, as audit/audit.py does.
const NAMED = { quot: '"', apos: "'", lt: '<', gt: '>', amp: '&' }
const he = (s) => s.replace(/&(#x[0-9a-fA-F]+|#[0-9]+|[a-z]+);/g, (m, e) =>
  e[0] !== '#' ? (NAMED[e] !== undefined ? NAMED[e] : m)
    : String.fromCodePoint(parseInt(e[1] === 'x' ? e.slice(2) : e.slice(1), e[1] === 'x' ? 16 : 10)))
const SUFFIX = ' | Couchbase Docs'

function attrs (s) {
  const out = {}
  for (const m of s.matchAll(/([a-zA-Z:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')/g)) out[m[1].toLowerCase()] = m[2] !== undefined ? m[2] : m[3]
  return out
}

function readHead (doc) {
  const end = doc.toLowerCase().indexOf('</head>')
  const head = end < 0 ? doc : doc.slice(0, end)
  const f = { title: null, description: null, canonical: null, og: {}, twitter: {} }
  const t = head.match(/<title>([\s\S]*?)<\/title>/i)
  if (t) {
    const full = he(t[1].trim())
    f.title = full.endsWith(SUFFIX) ? full.slice(0, -SUFFIX.length) : full
  }
  for (const m of head.matchAll(/<(meta|link)\b([^>]*)>/gi)) {
    const a = attrs(m[2])
    if (m[1].toLowerCase() === 'link' && a.rel === 'canonical') f.canonical = a.href
    if (m[1].toLowerCase() !== 'meta') continue
    const key = a.property || a.name || ''
    const val = he(a.content || '')
    if (key === 'description') f.description = val
    else if (key.startsWith('og:')) f.og[key] = val
    else if (key.startsWith('twitter:')) f.twitter[key] = val
  }
  return f
}

module.exports = { readHead }
