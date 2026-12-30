#!/usr/bin/env python3
"""Audit saved LanceDB blog post pages: does the BlogPosting JSON-LD agree with
what the page shows a reader (byline, date)?

Usage: python3 audit/audit.py <dir of saved .html pages> [-o results.json]
Reads the HTML exactly as the server sent it. Read-only; touches no network.
"""
import argparse, datetime, html, json, os, sys
from html.parser import HTMLParser


class PostParser(HTMLParser):
    """Collects JSON-LD blocks, canonical, og:type, the visible byline and date
    inside the post header (div.blog-post-data_wrapper)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ld_blocks, self._in_ld, self._buf = [], False, []
        self.canonical = None
        self.og_type = None
        self.h1 = 0
        self.wrapper_depth = 0          # >0 while inside blog-post-data_wrapper
        self._div_stack = []
        self.authors, self.date_texts, self.categories = [], [], []
        self._capture = None            # 'author' | 'date' | 'category'
        self._cap_buf = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get("class") or "").split()
        if tag == "script" and (a.get("type") or "").strip() == "application/ld+json":
            self._in_ld, self._buf = True, []
        elif tag == "link" and (a.get("rel") or "").lower() == "canonical":
            self.canonical = a.get("href")
        elif tag == "meta" and a.get("property") == "og:type":
            self.og_type = a.get("content")
        elif tag == "h1":
            self.h1 += 1
        if tag == "div":
            entering = "blog-post-data_wrapper" in cls and self.wrapper_depth == 0
            self._div_stack.append(entering)
            if entering:
                self.wrapper_depth = 1
            elif self.wrapper_depth:
                self.wrapper_depth += 1
            if self.wrapper_depth and "t-body-xxsmall" in cls:
                self._capture, self._cap_buf = "date", []
        if self.wrapper_depth and tag == "a":
            if "/author/" in (a.get("href") or ""):
                self._capture, self._cap_buf = "author", []
            elif "blog-category-tag" in cls:
                self._capture, self._cap_buf = "category", []

    def handle_endtag(self, tag):
        if tag == "script" and self._in_ld:
            self.ld_blocks.append("".join(self._buf))
            self._in_ld = False
        if self._capture and tag in ("a", "div"):
            text = " ".join("".join(self._cap_buf).split())
            if text:
                {"author": self.authors, "date": self.date_texts,
                 "category": self.categories}[self._capture].append(text)
            self._capture = None
        if tag == "div" and self._div_stack:
            self._div_stack.pop()
            if self.wrapper_depth:
                self.wrapper_depth -= 1

    def handle_data(self, data):
        if self._in_ld:
            self._buf.append(data)
        if self._capture:
            self._cap_buf.append(data)


# Category names listed on https://www.lancedb.com/blog (fetched 2026-12-30).
CATEGORY_NAMES = {"Announcement", "Applications", "Autonomous Vehicles", "Case Study",
                  "Community", "Curation", "Engineering", "Feature Engineering", "Fintech",
                  "Gaming", "Newsletter", "Physical AI", "Search and Retrieval", "Training"}


CATEGORY_LOWER = {c.lower() for c in CATEGORY_NAMES}


class AuthorIndexParser(HTMLParser):
    """The page's own search index: div.search-author-source-item holds a
    div.search-author-source-slug and one or more div.search-author-source-name."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.index, self._slug, self._names, self._cap, self._buf = {}, None, [], None, []
        self._item_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag != "div":
            return
        cls = (dict(attrs).get("class") or "").split()
        if "search-author-source-item" in cls and not self._item_depth:
            self._item_depth, self._slug, self._names = 1, None, []
            return
        if self._item_depth:
            self._item_depth += 1
            if "search-author-source-slug" in cls:
                self._cap, self._buf = "slug", []
            elif "search-author-source-name" in cls:
                self._cap, self._buf = "name", []

    def handle_endtag(self, tag):
        if tag != "div" or not self._item_depth:
            return
        if self._cap:
            text = " ".join("".join(self._buf).split())
            if self._cap == "slug":
                self._slug = text
            elif text and text not in self._names:
                self._names.append(text)
            self._cap = None
        self._item_depth -= 1
        if self._item_depth == 0 and self._slug:
            self.index[self._slug.lower()] = self._names

    def handle_data(self, data):
        if self._cap:
            self._buf.append(data)


def parse_visible_date(texts):
    for t in texts:
        try:
            return datetime.datetime.strptime(t, "%B %d, %Y").date()
        except ValueError:
            continue
    return None


def ld_names(author):
    if isinstance(author, dict):
        author = [author]
    return [a.get("name") for a in author or [] if isinstance(a, dict)]


def audit_page(raw):
    p = PostParser()
    p.feed(raw)
    posting, ld_error = None, None
    for block in p.ld_blocks:
        try:
            obj = json.loads(block)
        except json.JSONDecodeError as e:
            ld_error = str(e)
            continue
        if isinstance(obj, dict) and obj.get("@type") == "BlogPosting":
            posting = obj
    visible = parse_visible_date(p.date_texts)
    ai = AuthorIndexParser()
    ai.feed(raw)
    slug = (p.canonical or "").rstrip("/").rsplit("/", 1)[-1].lower()
    index_authors = ai.index.get(slug)
    r = {
        "visibleAuthors": p.authors,
        "visibleDate": visible.isoformat() if visible else None,
        "categories": p.categories,
        "hasBlogPosting": posting is not None,
        "ldError": ld_error,
        "ogType": p.og_type,
        "canonical": p.canonical,
        "h1Count": p.h1,
        "indexAuthors": index_authors,
    }
    if posting:
        names = ld_names(posting.get("author"))
        pub = (posting.get("datePublished") or "")[:10] or None
        r.update({
            "ldAuthors": names,
            "ldDatePublished": posting.get("datePublished"),
            "ldDateModified": posting.get("dateModified"),
            "ldUrl": posting.get("url"),
            "authorIsCategory": bool(names) and all(n.lower() in CATEGORY_LOWER for n in names),
            # what a reader sees: the byline, or (no byline) the page's own author index
            # a reader sees the byline; with no byline, the right value is no author
            "authorMatchesPage": sorted(names) == sorted(p.authors),
            "entityInLdText": any(isinstance(posting.get(k), str) and html.unescape(posting[k]) != posting[k]
                                  for k in ("headline", "description")),
            "dateMatchesPage": (pub == r["visibleDate"]) if visible else None,
            "dateGapDays": ((datetime.date.fromisoformat(pub) - visible).days
                            if (visible and pub) else None),
            "ldUrlRelative": bool(posting.get("url")) and not str(posting.get("url")).startswith("http"),
        })
    return r


def summarize(results):
    pages = list(results.values())
    with_ld = [r for r in pages if r["hasBlogPosting"]]
    with_date = [r for r in with_ld if r["visibleDate"]]
    return {
        "pages": len(pages),
        "withBlogPosting": len(with_ld),
        "authorIsCategory": sum(r["authorIsCategory"] for r in with_ld),
        "authorMismatch": sum(not r["authorMatchesPage"] for r in with_ld),
        "pagesWithoutByline": sum(not r["visibleAuthors"] for r in with_ld),
        "pagesWithVisibleDate": len(with_date),
        "dateMismatch": sum(r["dateMatchesPage"] is False for r in with_date),
        "datePublishedIn2026Dec": sum((r["ldDatePublished"] or "").startswith("2026-12") for r in with_ld),
        "ldUrlRelative": sum(r["ldUrlRelative"] for r in with_ld),
        "entityInLdText": sum(r["entityInLdText"] for r in with_ld),
        "ogTypeWebsite": sum(r["ogType"] == "website" for r in pages),
        "h1NotOne": sum(r["h1Count"] != 1 for r in pages),
        "ldErrors": sum(bool(r["ldError"]) for r in pages),
    }


def write_report(out, path):
    s = out["summary"]
    lines = ["# BlogPosting structured data vs. the page", "",
             "Generated by `audit/audit.py` from the saved pages. One row per post.", "",
             "| Summary | Count |", "| --- | --- |"]
    lines += [f"| {k} | {v} |" for k, v in s.items()]
    lines += ["", "| Post | Byline on page | Date on page | JSON-LD author | JSON-LD datePublished |",
              "| --- | --- | --- | --- | --- |"]
    for name, r in out["pages"].items():
        lines.append("| {} | {} | {} | {} | {} |".format(
            name[:-5], ", ".join(r["visibleAuthors"]) or "(none)", r["visibleDate"] or "(none)",
            ", ".join(r.get("ldAuthors") or []) or "(none)", r.get("ldDatePublished") or "(none)"))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pages_dir")
    ap.add_argument("-o", "--out")
    ap.add_argument("--report", help="also write a Markdown table of every page here")
    args = ap.parse_args()
    results = {}
    for name in sorted(os.listdir(args.pages_dir)):
        if name.endswith(".html"):
            with open(os.path.join(args.pages_dir, name), encoding="utf-8", newline="") as f:
                results[name] = audit_page(f.read())
    out = {"summary": summarize(results), "pages": results}
    text = json.dumps(out, indent=2, ensure_ascii=False)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    if args.report:
        write_report(out, args.report)
    print(json.dumps(out["summary"], indent=2))


if __name__ == "__main__":
    main()
