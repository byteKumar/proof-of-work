// usage: node tests/test.mjs <saved pages dir> <output dir for fixed pages>
// Applies the fix to every saved job page, checks the result, and writes the fixed pages.
import fs from 'node:fs';
import path from 'node:path';
import { fixJobPage, parseLocations, NOT_A_JOB } from '../fix/job_meta.mjs';

const [inDir, outDir] = process.argv.slice(2);
if (!inDir || !outDir) { console.error('usage: node tests/test.mjs <in> <out>'); process.exit(2); }
fs.mkdirSync(outDir, { recursive: true });

let checks = 0, failures = 0;
const ok = (cond, msg) => { checks++; if (!cond) { failures++; console.log('FAIL ' + msg); } };
const LIST = 'https://www.cockroachlabs.com/careers/jobs/';
const headOf = (h) => h.slice(0, h.indexOf('</head>'));
const one = (h, re) => { const m = [...headOf(h).matchAll(re)]; return m.length === 1 ? m[0][1] : null; };
const decode = (s) => s && s.replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');

// Returns a list of problems with a page that should be fixed; [] means it passes.
function problems(h, id, job) {
  const p = [];
  const own = `${LIST}?gh_jid=${id}`;
  const want = `${job.title} | Cockroach Labs`;
  if (decode(one(h, /<title>(.*?)<\/title>/g)) !== want) p.push('title');
  if (one(h, /<link\s+rel="canonical"\s+href="([^"]*)"\s*\/?>/g) !== own) p.push('canonical');
  if (one(h, /<meta\s+property="og:url"\s+content="([^"]*)"\s*\/?>/g) !== own) p.push('og:url');
  if (decode(one(h, /<meta\s+property="og:title"\s+content="([^"]*)"\s*\/?>/g)) !== want) p.push('og:title');
  if (decode(one(h, /<meta\s+name="twitter:title"\s+content="([^"]*)"\s*\/?>/g)) !== want) p.push('twitter:title');
  const blocks = [...headOf(h).matchAll(/<script type="application\/ld\+json" data-fix="job-meta">(.*?)<\/script>/gs)].map((m) => m[1]);
  if (NOT_A_JOB.has(id)) {
    if (blocks.length !== 0) p.push('JobPosting on a non-job');
  } else {
    if (blocks.length !== 1) { p.push('JobPosting count ' + blocks.length); return p; }
    let jp;
    try { jp = JSON.parse(blocks[0]); } catch { p.push('JobPosting JSON'); return p; }
    if (jp['@type'] !== 'JobPosting' || jp.title !== job.title) p.push('JobPosting title');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(jp.datePosted || '')) p.push('datePosted');
    if (!jp.description || jp.description.length < 200 || jp.description.includes('&lt;')) p.push('description');
    if (!jp.hiringOrganization || jp.hiringOrganization.name !== 'Cockroach Labs') p.push('hiringOrganization');
    if (!jp.jobLocation && !(jp.jobLocationType === 'TELECOMMUTE' && jp.applicantLocationRequirements)) p.push('jobLocation');
    if (jp.url !== own) p.push('url');
    if (/\{\{|\{%/.test(blocks[0])) p.push('template leftovers');
  }
  return p;
}

const jobs = Object.fromEntries(JSON.parse(fs.readFileSync(path.join(inDir, 'greenhouse_jobs.json'), 'utf8')).jobs.map((j) => [String(j.id), j]));
const files = fs.readdirSync(inDir).filter((f) => /^jobs_\d+\.html$/.test(f)).sort();
ok(files.length === Object.keys(jobs).length, `pages (${files.length}) match API jobs (${Object.keys(jobs).length})`);

let first = null;
for (const f of files) {
  const id = f.match(/\d+/)[0];
  const job = jobs[id];
  const url = `${LIST}?gh_jid=${id}`;
  const before = fs.readFileSync(path.join(inDir, f), 'utf8');
  ok(!!job, `${id}: job record exists`);
  // Known-bad sample: the unfixed page must fail the checker, or the checker checks nothing.
  ok(problems(before, id, job).length >= 4, `${id}: checker rejects the unfixed page`);
  const out = fixJobPage(before, url, job);
  ok(out.changed, `${id}: changed (${out.reason})`);
  const after = out.html;
  const pr = problems(after, id, job);
  ok(pr.length === 0, `${id}: fixed page passes (${pr.join(', ')})`);
  ok(after.slice(after.indexOf('</head>')) === before.slice(before.indexOf('</head>')), `${id}: everything after </head> is byte-identical`);
  const tagCount = (h) => (headOf(h).match(/<[a-z]/gi) || []).length;
  ok(tagCount(after) - tagCount(before) === (NOT_A_JOB.has(id) ? 0 : 1), `${id}: head gains only the one script`);
  ok(fixJobPage(after, url, job).changed === false, `${id}: running it twice changes nothing`);
  ok(fixJobPage(before, url, { ...job, id: 1 }).changed === false, `${id}: wrong job record leaves the page alone`);
  ok(fixJobPage(before, LIST, job).changed === false, `${id}: the job list URL is left alone`);
  ok(fixJobPage(before, `https://www.cockroachlabs.com/careers/?gh_jid=${id}`, job).changed === false, `${id}: other paths are left alone`);
  const odd = before.replace('<title>Careers | Cockroach Labs</title>', '<title>Something else</title>');
  ok(fixJobPage(odd, url, job).changed === false, `${id}: unexpected title leaves the page alone`);
  fs.writeFileSync(path.join(outDir, f), after);
  if (!first) first = { id, before, after };
}

// The job list page itself is never changed.
const list = fs.readFileSync(path.join(inDir, 'jobs_list.html'), 'utf8');
ok(fixJobPage(list, LIST, null).changed === false, 'job list page unchanged');
fs.writeFileSync(path.join(outDir, 'jobs_list.html'), list);
fs.copyFileSync(path.join(inDir, 'greenhouse_jobs.json'), path.join(outDir, 'greenhouse_jobs.json'));

// Server-style markup (self-closing tags) is handled the same way.
const serverStyle = first.before.replace(/<link rel="canonical" href="([^"]+)">/, '<link rel="canonical" href="$1"/>').replace(/<meta property="og:url" content="([^"]+)">/, '<meta property="og:url" content="$1"/>');
ok(serverStyle !== first.before, 'server-style sample differs from the saved page');
const ss = fixJobPage(serverStyle, `${LIST}?gh_jid=${first.id}`, jobs[first.id]);
ok(ss.changed && problems(ss.html, first.id, jobs[first.id]).length === 0, 'self-closing tags are handled');

// Locations: parsed when clear, left out when not.
ok(JSON.stringify(parseLocations('London, UK')) === JSON.stringify({ places: [{ '@type': 'Place', address: { '@type': 'PostalAddress', addressLocality: 'London', addressCountry: 'GB' } }], remoteCountry: null }), 'London, UK');
ok(parseLocations('New York, NY; Remote, United States; San Mateo, CA; Toronto, Canada').places.length === 3, 'three offices');
ok(parseLocations('New York, NY; Remote, United States; San Mateo, CA; Toronto, Canada').remoteCountry === 'US', 'remote US');
ok(parseLocations('Global') === null, 'Global is not guessed');
ok(parseLocations('Paris, Île-de-France') === null, 'unknown region is not guessed');

console.log(`${files.length} job pages, ${checks} checks, ${failures} failures`);
process.exit(failures ? 1 : 0);
