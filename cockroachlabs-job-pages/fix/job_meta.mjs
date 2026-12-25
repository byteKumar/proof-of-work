// Gives each Cockroach Labs job page (/careers/jobs/?gh_jid=<id>) its own title,
// canonical URL, share tags and JobPosting structured data.
//
// fixJobPage(html, pageUrl, job) -> { html, changed, reason }
//   html     the page exactly as the origin served it
//   pageUrl  the URL that was requested
//   job      that job's record from the public Greenhouse Job Board API
//            (GET https://boards-api.greenhouse.io/v1/boards/cockroachlabs/jobs/<id>)
//
// It edits only five tags in <head> and adds one <script> before </head>.
// Anything that doesn't look as expected returns the page unchanged.

const ORIGIN = 'https://www.cockroachlabs.com';
const LIST_PATH = '/careers/jobs/';
const LIST_URL = ORIGIN + LIST_PATH;
const GENERIC_TITLE = 'Careers | Cockroach Labs';
const SUFFIX = ' | Cockroach Labs';

// Board entries that are not job openings: they get a title and canonical URL,
// but no JobPosting (Google's guidelines exclude general applications).
export const NOT_A_JOB = new Set(['2578081']); // "Join our Talent Community!"

const US_STATES = new Set('AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY'.split(' '));
const COUNTRIES = { 'UK': 'GB', 'United Kingdom': 'GB', 'Canada': 'CA', 'United States': 'US', 'USA': 'US' };

const escAttr = (s) => String(s).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const escText = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const decode = (s) => String(s)
  .replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"')
  .replace(/&#39;/g, "'").replace(/&#x27;/g, "'").replace(/&amp;/g, '&');
const reEsc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

// "New York, NY; Remote, United States; Toronto, Canada" -> schema.org parts.
// Returns null if any part is not clearly a place, so nothing is guessed.
export function parseLocations(text) {
  const places = [];
  let remoteCountry = null;
  for (const raw of String(text || '').split(';')) {
    const part = raw.trim();
    if (!part) continue;
    const bits = part.split(',').map((b) => b.trim());
    if (bits.length !== 2) return null;
    const [city, region] = bits;
    if (city === 'Remote') {
      if (!COUNTRIES[region]) return null;
      remoteCountry = COUNTRIES[region];
      continue;
    }
    if (US_STATES.has(region)) {
      places.push({ '@type': 'Place', address: { '@type': 'PostalAddress', addressLocality: city, addressRegion: region, addressCountry: 'US' } });
    } else if (COUNTRIES[region]) {
      places.push({ '@type': 'Place', address: { '@type': 'PostalAddress', addressLocality: city, addressCountry: COUNTRIES[region] } });
    } else {
      return null;
    }
  }
  if (!places.length && !remoteCountry) return null;
  return { places, remoteCountry };
}

export function buildJobPosting(job, ownUrl) {
  const loc = parseLocations(job.location && job.location.name);
  const date = String(job.first_published || '').slice(0, 10);
  const description = decode(job.content || '').trim();
  if (!loc || !/^\d{4}-\d{2}-\d{2}$/.test(date) || !description || !job.title) return null;
  const p = {
    '@context': 'https://schema.org',
    '@type': 'JobPosting',
    title: job.title,
    description,
    datePosted: date,
    hiringOrganization: { '@type': 'Organization', name: 'Cockroach Labs', sameAs: ORIGIN + '/' },
    identifier: { '@type': 'PropertyValue', name: 'Cockroach Labs', value: String(job.id) },
    url: ownUrl,
    directApply: true,
  };
  if (loc.places.length) p.jobLocation = loc.places.length === 1 ? loc.places[0] : loc.places;
  if (loc.remoteCountry) {
    p.jobLocationType = 'TELECOMMUTE';
    p.applicantLocationRequirements = { '@type': 'Country', name: loc.remoteCountry };
  }
  return p;
}

// Replace the single tag matched by `re` in `head`; null if it isn't there exactly once.
function replaceOnce(head, re, replacement) {
  const all = head.match(new RegExp(re.source, 'gi'));
  if (!all || all.length !== 1) return null;
  return head.replace(new RegExp(re.source, 'i'), replacement);
}

function metaRe(attrName, key, value) {
  return new RegExp(`<meta\\s+${attrName}="${reEsc(key)}"\\s+content="${reEsc(escAttr(value))}"\\s*\\/?>`);
}

export function fixJobPage(html, pageUrl, job) {
  const same = (reason) => ({ html, changed: false, reason });
  let url;
  try { url = new URL(pageUrl); } catch { return same('bad url'); }
  const id = url.searchParams.get('gh_jid');
  if (url.pathname !== LIST_PATH || !id || !/^\d{1,12}$/.test(id)) return same('not a job page');
  if (!job || String(job.id) !== id || !job.title) return same('no matching job record');

  const end = html.indexOf('</head>');
  if (end < 0) return same('no </head>');
  let head = html.slice(0, end);
  const tail = html.slice(end);
  if (/"@type"\s*:\s*"JobPosting"/.test(head)) return same('already has JobPosting');

  const own = `${LIST_URL}?gh_jid=${id}`;
  const title = job.title + SUFFIX;

  // Required: the generic <title> and the job-list canonical, each exactly once.
  head = replaceOnce(head, new RegExp(`<title>${reEsc(GENERIC_TITLE)}</title>`), `<title>${escText(title)}</title>`);
  if (head === null) return same('title not as expected');
  head = replaceOnce(head, new RegExp(`<link\\s+rel="canonical"\\s+href="${reEsc(LIST_URL)}"\\s*\\/?>`), `<link rel="canonical" href="${own}"/>`);
  if (head === null) return same('canonical not as expected');

  // Optional: share tags, changed only where they hold the generic values.
  const optional = [
    [metaRe('property', 'og:title', GENERIC_TITLE), `<meta property="og:title" content="${escAttr(title)}"/>`],
    [metaRe('property', 'og:url', LIST_URL), `<meta property="og:url" content="${own}"/>`],
    [metaRe('name', 'twitter:title', GENERIC_TITLE), `<meta name="twitter:title" content="${escAttr(title)}"/>`],
  ];
  for (const [re, rep] of optional) {
    const next = replaceOnce(head, re, rep);
    if (next !== null) head = next;
  }

  if (!NOT_A_JOB.has(id)) {
    const posting = buildJobPosting(job, own);
    if (posting) {
      const json = JSON.stringify(posting).replace(/</g, '\\u003c');
      head += `<script type="application/ld+json" data-fix="job-meta">${json}</script>`;
    }
  }
  return { html: head + tail, changed: true, reason: 'fixed' };
}
