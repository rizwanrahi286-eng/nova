"""SEO specialist plugin — on-page SEO checks for supplied page content.

Source of the workflow (ideas + behaviour only — no code copied):
    ECC (affaan-m/ECC, MIT License) — `agents/seo-specialist.md`
    and `skills/seo/SKILL.md`
    (https://github.com/affaan-m/ECC)
    The ECC specialist's workflow: identify the scope, read the source
    first, prioritize findings by severity and likely ranking impact
    (Critical: crawl/index blockers, robots conflicts, canonical loops,
    redirect chains, broken internal links; High: missing/duplicate
    titles, meta descriptions, heading hierarchy, malformed JSON-LD,
    Core Web Vitals; Medium: thin content, missing alt text, weak
    anchor text, orphan pages, keyword cannibalization), and report
    each finding as [SEVERITY] title / Location / Issue / Fix — with
    no vague folklore and no advice detached from the actual site.

This file is Nova's own original implementation of that workflow,
run over the HTML/text the user supplies. It checks ONLY what is in
the supplied content: it never claims live ranking data, crawl data,
or Core Web Vitals numbers (those need Search Console / PageSpeed,
which this plugin cannot verify), and it never claims to have
fetched a URL unless it actually did. If only a URL is given, it
says plainly that it needs the page content.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

PLUGIN = {
    "name": "seo_specialist",
    "description": (
        "On-page SEO checks for a page's HTML or text: title and meta "
        "description, heading hierarchy, image alt text, canonical, "
        "robots, JSON-LD, internal links, and thin content. Findings are "
        "reported by severity with an exact fix. Works only on the "
        "content supplied — it never claims live ranking, crawl or "
        "Core Web Vitals data. Actions: audit, checklist, or keywords."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "audit | checklist | keywords",
                "enum": ["audit", "checklist", "keywords"],
            },
            "content": {"type": "STRING",
                        "description": "Page HTML or text to audit, for "
                                       "action=audit"},
            "url": {"type": "STRING",
                    "description": "Optional page URL the content came from "
                                   "(used only as the Location label)"},
            "topic": {"type": "STRING",
                      "description": "Topic for keyword suggestions, for "
                                     "action=keywords"},
        },
        "required": ["action"],
    },
    "tier": "extra",
    "brief": "On-page SEO checks for supplied page content (no live ranking data).",
}

_CHECKLIST = """SEO audit priorities (ECC seo-specialist workflow):
Critical — crawl/index blockers, robots.txt or meta-robots conflicts, canonical loops or broken canonical targets, redirect chains longer than two hops, broken internal links on key paths.
High — missing or duplicate title tags, missing or duplicate meta descriptions, invalid heading hierarchy, malformed or missing JSON-LD on key page types, Core Web Vitals regressions on important pages.
Medium — thin content, missing alt text, weak anchor text, orphan pages, keyword cannibalization.
Quality bar: no vague SEO folklore, no manipulative patterns, no advice detached from the actual site — every recommendation must be implementable from the finding itself."""


class _PageParser(HTMLParser):
    """Minimal stdlib parse: title, meta, headings, images, links, JSON-LD."""

    def __init__(self):
        super().__init__()
        self.title = ""
        self._in_title = False
        self.meta: dict[str, str] = {}
        self.headings: list[tuple[int, str]] = []
        self._heading_level: int | None = None
        self._heading_text = ""
        self.images: list[dict] = []
        self.links: list[dict] = []
        self.has_jsonld = False
        self._in_jsonld = False
        self.has_canonical = False
        self.lang = ""
        self._text_parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        attrs_d = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            name = (attrs_d.get("name") or attrs_d.get("property") or "").lower()
            if name:
                self.meta[name] = attrs_d.get("content", "")
        elif tag == "link" and attrs_d.get("rel") == "canonical":
            self.has_canonical = True
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._heading_level = int(tag[1])
            self._heading_text = ""
        elif tag == "img":
            self.images.append({"src": attrs_d.get("src", ""),
                                "alt": attrs_d.get("alt")})
        elif tag == "a":
            self.links.append({"href": attrs_d.get("href", ""),
                               "text": ""})
        elif tag == "script" and attrs_d.get("type") == "application/ld+json":
            self.has_jsonld = True
            self._in_jsonld = True
        elif tag == "html":
            self.lang = attrs_d.get("lang", "")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6") and self._heading_level:
            self.headings.append((self._heading_level, self._heading_text.strip()))
            self._heading_level = None
        elif tag == "script":
            self._in_jsonld = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._heading_level is not None:
            self._heading_text += data
        if not self._in_jsonld and data.strip():
            self._text_parts.append(data.strip())

    @property
    def visible_text(self) -> str:
        return " ".join(self._text_parts)


def audit(content: str, url: str = "") -> str:
    """Audit supplied HTML/text. Returns the ECC-format finding list."""
    location = url or "supplied content"
    parser = _PageParser()
    try:
        parser.feed(content)
    except Exception:
        pass
    findings: list[tuple[str, str, str, str]] = []

    def add(severity, title, issue, fix):
        findings.append((severity, title, issue, fix))

    title = parser.title.strip()
    if not title:
        add("HIGH", "Missing title tag",
            "The page has no <title> — search results show the URL instead.",
            "Add one unique <title> per page, 30-60 characters, with the "
            "page's main keyword near the start.")
    elif len(title) > 60:
        add("MEDIUM", "Title tag too long",
            f"Title is {len(title)} characters — it will be cut off in search results.",
            "Shorten the <title> to 30-60 characters.")
    elif len(title) < 30:
        add("MEDIUM", "Title tag very short",
            f"Title is {len(title)} characters — it says little about the page.",
            "Expand the <title> to 30-60 characters describing the page.")
    desc = parser.meta.get("description", "").strip()
    if not desc:
        add("HIGH", "Missing meta description",
            "No meta description — search results use an auto snippet.",
            "Add <meta name=\"description\" content=\"...\">, 50-160 "
            "characters, describing the page.")
    elif len(desc) > 160:
        add("MEDIUM", "Meta description too long",
            f"Description is {len(desc)} characters — it will be cut off.",
            "Shorten the meta description to 50-160 characters.")
    h1s = [h for lvl, h in parser.headings if lvl == 1]
    if not h1s:
        add("HIGH", "No H1 heading",
            "The page has no <h1> — its main topic is unclear.",
            "Add exactly one <h1> stating the page's topic.")
    elif len(h1s) > 1:
        add("HIGH", "Multiple H1 headings",
            f"{len(h1s)} <h1> tags found — the page topic is split.",
            "Keep one <h1>; demote the others to <h2>.")
    prev_level = 0
    for level, text in parser.headings:
        if prev_level and level > prev_level + 1:
            add("MEDIUM", "Skipped heading level",
                f"Heading jumps from H{prev_level} to H{level} "
                f"('{text[:40]}') — the outline is broken.",
                "Do not skip levels: H1 -> H2 -> H3 in order.")
            break
        prev_level = level
    missing_alt = [img for img in parser.images
                   if not (img.get("alt") or "").strip()]
    if missing_alt:
        add("MEDIUM", "Images missing alt text",
            f"{len(missing_alt)} of {len(parser.images)} image(s) have no "
            "alt attribute — screen readers and image search lose the context.",
            "Add a short descriptive alt to every <img>.")
    if parser.images and not parser.has_jsonld and "<html" in content.lower():
        add("MEDIUM", "No JSON-LD structured data",
            "No application/ld+json block found on this page.",
            "Add JSON-LD for the page type (e.g. Organization, LocalBusiness, "
            "WebPage) and validate it before shipping.")
    if "<html" in content.lower() and not parser.has_canonical:
        add("MEDIUM", "No canonical link",
            "No <link rel=\"canonical\"> — duplicate URLs can split ranking.",
            "Add a canonical link pointing at the page's own preferred URL.")
    robots = parser.meta.get("robots", "").lower()
    if "noindex" in robots:
        add("CRITICAL", "Page blocked from indexing (meta robots noindex)",
            "meta robots says noindex — this page will not appear in search.",
            "Remove 'noindex' if the page should rank; keep it only for "
            "pages that must stay out of search.")
    words = len(re.findall(r"[A-Za-z\u0600-\u06FF\u0750-\u077F]+",
                           parser.visible_text))
    if "<html" in content.lower() and words < 300:
        add("MEDIUM", "Thin content",
            f"Only ~{words} visible words — thin pages rarely rank for "
            "anything competitive.",
            "Add real, useful content for the visitor (aim for 300+ words "
            "that answer the page's question).")
    internal = [l for l in parser.links
                if l["href"].startswith(("/", "#")) or not l["href"]]
    if "<html" in content.lower() and not internal and parser.links:
        add("MEDIUM", "No internal links",
            "The page links out but not to any other page on the site.",
            "Add internal links to related pages with descriptive anchor text.")
    if not parser.lang and "<html" in content.lower():
        add("MEDIUM", "Missing lang attribute",
            "The <html> tag has no lang attribute.",
            "Add lang=\"en\" (or the page's language) to <html>.")

    lines = [f"SEO audit — {location}",
             f"Findings: {len(findings)}"]
    if not findings:
        lines.append("No on-page issue found in the supplied content.")
    for severity, title, issue, fix in findings:
        lines += ["", f"[{severity}] {title}", f"Location: {location}",
                  f"Issue: {issue}", f"Fix: {fix}"]
    lines.append("")
    lines.append("Honest limit: this audit covers ONLY the content supplied "
                 "here. It is not live ranking, crawl, or Core Web Vitals "
                 "data — those need Google Search Console / PageSpeed, "
                 "which this plugin cannot verify. Re-check after fixing; "
                 "ranking changes take days to weeks and are never guaranteed.")
    return "\n".join(lines)


def keywords(topic: str) -> str:
    topic = (topic or "").strip()
    if not topic:
        return "Kis topic ke keywords chahiye? Topic bataiye."
    lines = [f"Keyword suggestions — {topic} (suggestions, not ranking data):",
             f"Primary: {topic}",
             f"Long-tail: best {topic} in Umerkot, {topic} near me, "
             f"affordable {topic}, {topic} for small business",
             f"Supporting: {topic} cost, {topic} services, how to choose {topic}",
             "",
             "Use the primary keyword in the title, H1 and first paragraph; "
             "use each long-tail keyword on its own page, never all on one "
             "page (that causes keyword cannibalization).",
             "Honest limit: these are suggestions from the topic wording — "
             "search volume and ranking difficulty were NOT measured live."]
    return "\n".join(lines)


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = str((parameters or {}).get("action") or "").strip().lower()
    if action == "checklist":
        return _CHECKLIST
    if action == "keywords":
        return keywords(str((parameters or {}).get("topic") or ""))
    if action != "audit":
        return "SEO ke liye action bataiye: audit, checklist ya keywords."
    content = str((parameters or {}).get("content") or "")
    url = str((parameters or {}).get("url") or "").strip()
    if not content.strip():
        if url:
            return ("Sirf URL diya gaya hai — main live page fetch karke "
                    "verify nahi karta. Page ka HTML ya text 'content' mein "
                    "dein, to audit kar doon ga.")
        return ("Kis page ka audit karoon? 'content' mein page ka HTML ya "
                "text dein (aur 'url' mein us ka address, sirf label ke liye).")
    result = audit(content, url)
    if player:
        try:
            player.write_log("JARVIS: SEO audit done.")
        except Exception:
            pass
    return result
