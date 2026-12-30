// Cloudflare Worker in front of www.lancedb.com: rewrites only HTML responses
// under /blog/<slug>; every other request passes through untouched.
import { fixBlogPostingHtml } from "./blogposting-fix.mjs";

export default {
  async fetch(request) {
    const res = await fetch(request);
    const url = new URL(request.url);
    const type = res.headers.get("content-type") || "";
    if (request.method !== "GET" || !/^\/blog\/[^/]+\/?$/.test(url.pathname) || !type.includes("text/html") || res.status !== 200) return res;
    const original = await res.text();
    let out = original;
    try { out = fixBlogPostingHtml(original).html; } catch { out = original; }   // never break a page
    const headers = new Headers(res.headers);
    headers.delete("content-length");
    return new Response(out, { status: res.status, statusText: res.statusText, headers });
  },
};
