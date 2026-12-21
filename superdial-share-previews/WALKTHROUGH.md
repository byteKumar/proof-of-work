# Walkthrough (for Chaman, read before any call)

**What it is.** An audit of SuperDial's 45 customer pages (`/for/<customer>`) and a small function that adds the missing share-preview tags. The finding: those pages have a title, description and canonical URL but no `og:*` or `twitter:*` tags, while the rest of the site has them.

**How I found it.** I read the sitemap (317 URLs, 45 under `/for/`), fetched all 45 plus home, platform, careers and one blog post, and counted tags with `audit/audit.py`. The script only reads saved HTML.

**How the fix works.** `addShareTags(html, {pathname})` checks the path is `/for/<slug>`, checks no `og:` tags exist, reads the page's own title, description and canonical URL, builds one block of meta tags and inserts it before `</head>`. The worker calls it on the way out. Nothing else in the page changes.

**Key choices.** Insert only, never rewrite the page. Take every value from the page itself so nothing can disagree with it. Use the image the site already uses elsewhere. Return the original page whenever something looks off. An edge worker, because I have no access to their Webflow project.

**Likely questions**
1. *Why not just JavaScript in the page?* Link-preview crawlers (LinkedIn, Slack, iMessage) don't run JavaScript, so tags must be in the HTML the server sends.
2. *Why not edit Webflow directly?* Webflow can do it in Page Settings (no code), and that's the better long-term fix. The worker is for a team that wants it everywhere today, with no per-page work.
3. *How do you know the fix doesn't break pages?* Removing the inserted block gives back the original byte for byte, on all 45 pages; running it twice changes nothing; pages outside `/for/` are untouched.
4. *Why is the default image the generic one?* It's the only image the site already publishes for sharing; per-customer images are a content decision.
5. *Did you test on the live site?* No. I tested on saved copies of the live pages. I never changed or sent anything to their site beyond normal page GETs.
