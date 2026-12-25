// usage: node tests/worker_test.mjs <saved pages dir>
// Runs the Worker with fetch() replaced by the saved page and the saved API record.
import fs from 'node:fs';
import path from 'node:path';
import worker from '../fix/worker.mjs';

const dir = process.argv[2];
const jobs = JSON.parse(fs.readFileSync(path.join(dir, 'greenhouse_jobs.json'), 'utf8')).jobs;
const id = '8328236';
const page = fs.readFileSync(path.join(dir, `jobs_${id}.html`), 'utf8');
let checks = 0, failures = 0;
const ok = (c, m) => { checks++; if (!c) { failures++; console.log('FAIL ' + m); } };

function stub({ apiStatus = 200, type = 'text/html; charset=utf-8', status = 200 } = {}) {
  globalThis.fetch = async (req) => {
    const u = typeof req === 'string' ? req : req.url;
    if (u.startsWith('https://boards-api.greenhouse.io/')) {
      const job = jobs.find((j) => u.endsWith('/' + j.id));
      return new Response(job ? JSON.stringify(job) : '{}', { status: job ? apiStatus : 404, headers: { 'content-type': 'application/json' } });
    }
    return new Response(page, { status, headers: { 'content-type': type, 'content-length': String(Buffer.byteLength(page)) } });
  };
}
const get = (u) => worker.fetch(new Request(u));
const U = `https://www.cockroachlabs.com/careers/jobs/?gh_jid=${id}`;

stub();
let r = await get(U); let t = await r.text();
ok(t.includes('<title>Member of Technical Staff (Storage) | Cockroach Labs</title>'), 'worker fixes the job page');
ok(!r.headers.get('content-length'), 'stale content-length dropped');
stub({ apiStatus: 500 }); r = await get(U); ok((await r.text()) === page, 'API error: origin page untouched');
stub({ type: 'application/json' }); r = await get(U); ok((await r.text()) === page, 'non-HTML: untouched');
stub({ status: 404 }); r = await get(U); ok((await r.text()) === page, 'non-200: untouched');
stub(); r = await get('https://www.cockroachlabs.com/careers/jobs/'); ok((await r.text()) === page, 'no gh_jid: untouched');
stub(); r = await get('https://www.cockroachlabs.com/careers/jobs/?gh_jid=abc'); ok((await r.text()) === page, 'bad gh_jid: untouched');
console.log(`worker: ${checks} checks, ${failures} failures`);
process.exit(failures ? 1 : 0);
