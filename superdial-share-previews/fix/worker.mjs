// Cloudflare Worker (route: www.superdial.com/for/*). Fetches the page from the origin as usual and
// adds the share tags from share-tags.mjs. Any failure returns the origin response unchanged.
import { addShareTags } from './share-tags.mjs';

export default {
  async fetch(request) {
    const res = await fetch(request);
    try {
      const type = res.headers.get('content-type') || '';
      if (request.method !== 'GET' || res.status !== 200 || !type.includes('text/html')) return res;
      const html = await res.text();
      const out = addShareTags(html, { pathname: new URL(request.url).pathname });
      const headers = new Headers(res.headers);
      headers.delete('content-length');
      return new Response(out, { status: res.status, statusText: res.statusText, headers });
    } catch (e) {
      return fetch(request);
    }
  },
};
