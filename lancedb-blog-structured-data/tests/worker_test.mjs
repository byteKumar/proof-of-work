// node tests/worker_test.mjs <live_dir> : the Worker with fetch() stubbed.
import fs from "node:fs"; import path from "node:path";
import worker from "../fix/worker.mjs";
const [liveDir] = process.argv.slice(2);
const page = fs.readdirSync(liveDir).filter((f) => f.endsWith(".html")).sort()[0];
const html = fs.readFileSync(path.join(liveDir, page), "utf8");
let checks = 0, failures = 0;
const ok = (c, m) => { checks++; if (!c) { failures++; console.log("FAIL " + m); } };
const stub = (body, type = "text/html; charset=utf-8", status = 200) => { globalThis.fetch = async () => new Response(body, { status, headers: { "content-type": type, "content-length": String(Buffer.byteLength(body)), "cache-control": "max-age=60" } }); };
const slug = page.replace(/\.html$/, "");
stub(html); let res = await worker.fetch(new Request(`https://www.lancedb.com/blog/${slug}`)); let out = await res.text();
ok(out !== html && out.includes('"datePublished"'), "blog page is rewritten");
ok(res.headers.get("cache-control") === "max-age=60" && !res.headers.get("content-length"), "headers kept, stale content-length dropped");
stub(html); res = await worker.fetch(new Request("https://www.lancedb.com/pricing")); ok(await res.text() === html, "other paths pass through");
stub(html); res = await worker.fetch(new Request(`https://www.lancedb.com/blog/${slug}`, { method: "HEAD" })); ok(res.status === 200, "HEAD passes through");
stub("{}", "application/json"); res = await worker.fetch(new Request(`https://www.lancedb.com/blog/${slug}`)); ok(await res.text() === "{}", "non-HTML passes through");
stub("gone", "text/html", 404); res = await worker.fetch(new Request(`https://www.lancedb.com/blog/${slug}`)); ok(res.status === 404 && await res.text() === "gone", "404 passes through");
stub("<html>plain</html>"); res = await worker.fetch(new Request(`https://www.lancedb.com/blog/${slug}`)); ok(await res.text() === "<html>plain</html>", "unexpected page returned unchanged");
console.log(`${checks} checks, ${failures} failures`); process.exit(failures ? 1 : 0);
