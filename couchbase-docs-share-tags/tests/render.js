'use strict'
// Renders src/partials/head-meta.hbs from a couchbase/docs-ui checkout for one page,
// the way the Antora UI build does, with small stand-ins for the helpers and partials
// that head-meta uses but that don't matter for these tags.
const fs = require('fs')
const path = require('path')
const Handlebars = require('handlebars')

function makeRenderer (checkout, { headMetaSource } = {}) {
  const hb = Handlebars.create()
  const helpersDir = path.join(checkout, 'src', 'helpers')
  for (const name of ['or', 'eq', 'ne', 'and', 'not', 'detag', 'og-text']) {
    const file = path.join(helpersDir, name + '.js')
    if (fs.existsSync(file)) hb.registerHelper(name, require(path.resolve(file)))
  }
  hb.registerHelper('relativize', (url) => url)
  hb.registerHelper('to-markdown', (url) => String(url).replace(/\.html$/, '.md'))
  hb.registerHelper('nav-groups', () => [])
  hb.registerHelper('nav-group-for-page', () => undefined)
  hb.registerPartial('crumbs-meta', '')
  const source = headMetaSource || fs.readFileSync(path.join(checkout, 'src', 'partials', 'head-meta.hbs'), 'utf8')
  const template = hb.compile(source)
  return (ctx) => template(ctx)
}

// The page model Antora gives the UI, filled from what a saved page shows.
function contextFor (facts) {
  return {
    page: {
      title: facts.title,
      description: facts.description === null ? undefined : facts.description,
      canonicalUrl: facts.canonical === null ? undefined : facts.canonical,
      url: facts.canonical ? new URL(facts.canonical).pathname : undefined,
      component: { name: 'app-services', title: 'Capella App Services' },
      version: '',
      attributes: {},
    },
    site: { title: 'Couchbase Docs', url: 'https://docs.couchbase.com' },
    antoraVersion: '3.2.0',
    uiRootPath: 'https://docs.couchbase.com/_',
  }
}

module.exports = { makeRenderer, contextFor }
