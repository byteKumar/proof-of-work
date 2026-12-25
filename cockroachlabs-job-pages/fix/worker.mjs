// Cloudflare Worker for the route www.cockroachlabs.com/careers/jobs/*
// Passes every request through to the origin and, on job pages only,
// applies fixJobPage with that job's record from Greenhouse's public Job Board API.
// Any error, or anything unexpected, returns the origin response untouched.
import { fixJobPage } from './job_meta.mjs';

const API = 'https://boards-api.greenhouse.io/v1/boards/cockroachlabs/jobs/';

export default {
  async fetch(request) {
    const res = await fetch(request);
    try {
      const url = new URL(request.url);
      const id = url.searchParams.get('gh_jid');
      const type = res.headers.get('content-type') || '';
      if (request.method !== 'GET' || res.status !== 200 || !type.includes('text/html')) return res;
      if (url.pathname !== '/careers/jobs/' || !/^\d{1,12}$/.test(id || '')) return res;
      const jr = await fetch(API + id, { cf: { cacheTtl: 600, cacheEverything: true } });
      if (!jr.ok) return res;
      const job = await jr.json();
      const html = await res.clone().text();
      const out = fixJobPage(html, request.url, job);
      if (!out.changed) return res;
      const headers = new Headers(res.headers);
      headers.delete('content-length');
      return new Response(out.html, { status: res.status, statusText: res.statusText, headers });
    } catch (e) {
      return res;
    }
  },
};
