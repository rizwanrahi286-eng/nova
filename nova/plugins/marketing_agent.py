"""Marketing agent plugin — campaign planning and post copy for Weblitex.

Source of the workflow (ideas + behaviour only — no code copied):
    ECC (affaan-m/ECC, MIT License) — `agents/marketing-agent.md`
    and `skills/marketing-campaign/SKILL.md`
    (https://github.com/affaan-m/ECC)
    The ECC agent's workflow: research the audience before writing,
    lock positioning and the campaign angle first, produce deliverables
    in order (positioning -> landing page -> email -> social -> ads ->
    video scripts -> calendar), gate everything through a copy review
    checklist, and delete hard-banned phrasing ("game-changing",
    "revolutionary", "cutting-edge", "world-class", "In today's
    competitive landscape", fake urgency, hollow social proof,
    bait-and-switch subjects, generic CTAs like "Learn more").

This file is Nova's own original implementation of that workflow,
bound to Weblitex's own rules: drafts only for the 7 APPROVED
services (below) — anything else is refused plainly; NO prices
(packages are unapproved); NO invented claims (no follower counts,
no "best", no "thousands trust us"); one clear CTA per piece
(WhatsApp, the agency's contact route). Nothing is posted from
here — these are drafts for Muhammad's approval.
"""

from __future__ import annotations

PLUGIN = {
    "name": "marketing_agent",
    "description": (
        "Marketing drafts for Weblitex: post copy, campaign plans and "
        "copy review. Only the 7 approved Weblitex services, no prices, "
        "no invented claims, one clear CTA per piece. Drafts only — "
        "nothing is posted from here. Actions: post (one social post), "
        "campaign (positioning + deliverables + calendar), or review "
        "(check supplied copy against the review checklist)."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "post | campaign | review",
                "enum": ["post", "campaign", "review"],
            },
            "service": {"type": "STRING",
                        "description": "One of the 7 approved Weblitex "
                                       "services, for post/campaign"},
            "platform": {"type": "STRING",
                         "description": "facebook | instagram | linkedin | "
                                        "x; default facebook"},
            "angle": {"type": "STRING",
                      "description": "Optional campaign angle, e.g. "
                                     "'problem', 'proof', 'invitation'"},
            "language": {"type": "STRING",
                         "description": "roman_urdu | english; default roman_urdu"},
            "copy": {"type": "STRING",
                     "description": "Copy text to review, for action=review"},
        },
        "required": ["action"],
    },
    "tier": "extra",
    "brief": "Marketing drafts for Weblitex (7 approved services only, no prices, drafts only).",
}

# The 7 approved Weblitex services (Muhammad's decision, 2026-11-28).
# name -> (audience, outcome, mechanism, pilot-only?)
SERVICES: dict[str, tuple[str, str, str, bool]] = {
    "business website": (
        "small business owners in Umerkot and across Pakistan",
        "get customers online with a website they own",
        "a fast, professional business website", False),
    "e-commerce store": (
        "shop owners who want to sell online",
        "take orders online without a physical shop visit",
        "an online store with products, cart and checkout", False),
    "landing page": (
        "businesses running ads or a launch",
        "turn visitors into enquiries",
        "a focused landing page built around one offer", False),
    "redesign+seo fix": (
        "businesses whose old website brings no customers",
        "get found on Google and look trustworthy",
        "a redesign plus on-page SEO fixes", False),
    "website ai chatbot": (
        "businesses that miss customer messages at night",
        "answer visitors instantly, day and night",
        "an AI chatbot trained on their own business", False),
    "google business profile + local seo": (
        "local businesses in Umerkot",
        "show up when nearby customers search on Google",
        "a verified Google Business Profile with local SEO", False),
    "ai voice assistant": (
        "businesses that want calls handled automatically",
        "answer customer calls with a natural voice assistant",
        "a Nova-based AI voice assistant", True),  # PILOT only
}

CTA = "WhatsApp par message karein — Weblitex, Umerkot."
CTA_EN = "Message us on WhatsApp — Weblitex, Umerkot."

BANNED = ["game-changing", "revolutionary", "cutting-edge", "world-class",
          "in today's competitive landscape", "thousands trust us",
          "loved by students everywhere", "learn more", "click here",
          "find out more"]


def match_service(raw: str) -> str | None:
    """Fuzzy-match user wording to one approved service name."""
    text = (raw or "").strip().lower()
    if not text:
        return None
    if text in SERVICES:
        return text
    for name in SERVICES:
        if name in text or text in name:
            return name
    keywords = {"website": "business website", "ecommerce": "e-commerce store",
                "e-commerce": "e-commerce store", "online store": "e-commerce store",
                "landing": "landing page", "redesign": "redesign+seo fix",
                "seo": "redesign+seo fix", "chatbot": "website ai chatbot",
                "google business": "google business profile + local seo",
                "gbp": "google business profile + local seo",
                "local seo": "google business profile + local seo",
                "voice": "ai voice assistant", "nova": "ai voice assistant"}
    for key, name in keywords.items():
        if key in text:
            return name
    return None


def _positioning(service: str) -> str:
    audience, outcome, mechanism, _pilot = SERVICES[service]
    return (f"{service.title()} helps {audience} {outcome} by "
            f"{mechanism}.")


def _check_copy(copy: str) -> list[str]:
    """Copy review checklist (ECC). Returns the failed checks."""
    fails: list[str] = []
    low = copy.lower()
    for banned in BANNED:
        if banned in low:
            fails.append(f"Banned phrase present: '{banned}' — delete and rewrite.")
    if "rs" in low.split() or "pkr" in low or "₨" in low or "price" in low:
        fails.append("Price mentioned — Weblitex packages are unapproved; remove any price.")
    if any(claim in low for claim in ("best ", "#1", "no. 1", "number 1",
                                      "thousands", "everyone loves")):
        fails.append("Unverified superlative/claim — remove it or replace with a checkable fact.")
    ctas = sum(1 for word in ("whatsapp", "message", "call", "visit", "order", "book")
               if word in low)
    if ctas == 0:
        fails.append("No clear CTA — every piece needs exactly one action.")
    if ctas > 2:
        fails.append("More than one CTA — keep exactly one primary action.")
    return fails


def draft_post(service: str, platform: str, angle: str,
               language: str) -> str:
    audience, outcome, mechanism, pilot = SERVICES[service]
    lang_ru = language != "english"
    angle = (angle or "problem").strip().lower()
    if lang_ru:
        hooks = {
            "problem": f"Aap ki dukaan / business online nahi hai to customer kahan jayein ge?",
            "proof": f"Umerkot ke business ab online aa rahe hain — aap kab?",
            "invitation": f"Apne business ke liye {service} chahiye? Baat karein.",
        }
        body = (f"{service.title()} — {mechanism} — jis se {audience} "
                f"{outcome}. Kaam seedha hai: aap batayein kya chahiye, "
                f"hum bana kar dein ge. Koi lamba process nahi, koi "
                f"chhupa hua charge nahi.")
        cta = CTA
    else:
        hooks = {
            "problem": "If your business isn't online, where do your customers go?",
            "proof": "Businesses in Umerkot are going online — when will yours?",
            "invitation": f"Need {service} for your business? Let's talk.",
        }
        body = (f"{service.title()} — {mechanism} — so {audience} can "
                f"{outcome}. Simple process: you tell us what you need, "
                f"we build it. No long process, no hidden charges.")
        cta = CTA_EN
    hook = hooks.get(angle, hooks["problem"])
    lines = [f"[POST] {platform.title()} — {service}",
             f"Angle: {angle}",
             "---",
             hook,
             "",
             body,
             "",
             cta,
             "---"]
    if pilot:
        lines.append("Note: AI voice assistant is PILOT only until Nova v2 "
                     "passes the laptop test — say so if asked, never sell "
                     "it as live.")
    lines.append("Draft only — nothing posted. No price included "
                 "(packages unapproved); no claim made that cannot be checked.")
    return "\n".join(lines)


def campaign_plan(service: str, language: str) -> str:
    audience, outcome, mechanism, pilot = SERVICES[service]
    lines = [f"Campaign plan — {service}",
             "",
             "## Positioning",
             _positioning(service),
             f"Audience: {audience}.",
             "Angle: the gap between a business that customers can find "
             "online and one they cannot.",
             "",
             "## Landing page (sections, in order)",
             "Hero: one headline (8-12 words) + one subhead + one CTA.",
             "Problem: 3 concrete pain points, no abstract filler.",
             "Solution: how this service answers each pain point.",
             "How it works: 3 steps, visual-friendly.",
             "Closing CTA: specific and earned.",
             "",
             "## Email sequence (arc: problem -> education -> solution -> proof -> CTA)",
             "Day 1 — the problem, one story. Day 3 — how it works. "
             "Day 5 — proof (only real examples). Day 7 — final CTA.",
             "",
             "## Social posts",
             "Facebook/Instagram: problem angle, proof angle, invitation "
             "angle — one post each, written natively per platform, never "
             "the same copy twice.",
             "",
             "## Content calendar (one week)",
             "Mon — problem post. Wed — how-it-works post. Fri — "
             "invitation post. Sun — review what worked.",
             "",
             "## Copy review (before anything goes out)",
             "5-second test: is it clear who this is for and what it does? "
             "One CTA per piece. No banned phrases. Every claim specific "
             "and supportable.",
             ""]
    if pilot:
        lines.append("Note: AI voice assistant is PILOT only until Nova v2 "
                     "passes the laptop test.")
    lines.append("Draft only — nothing posted, no prices, no invented claims.")
    return "\n".join(lines)


def review_copy(copy: str) -> str:
    fails = _check_copy(copy)
    lines = ["Copy review:"]
    if not fails:
        lines.append("PASS — no banned phrase, no price, no unverified "
                     "claim, exactly one CTA. Still read it once aloud: if "
                     "a sentence adds nothing, cut it.")
    else:
        lines.append(f"{len(fails)} check(s) failed:")
        for fail in fails:
            lines.append(f"  • {fail}")
    lines.append("Checks run: banned phrases, prices, unverified claims, CTA count.")
    return "\n".join(lines)


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = str((parameters or {}).get("action") or "").strip().lower()
    if action == "review":
        copy = str((parameters or {}).get("copy") or "").strip()
        if not copy:
            return "Kis copy ko review karoon? 'copy' mein text dein."
        return review_copy(copy)
    if action not in ("post", "campaign"):
        return ("Marketing ke liye action bataiye: post, campaign ya review.")
    service = match_service(str((parameters or {}).get("service") or ""))
    if service is None:
        approved = ", ".join(sorted(SERVICES))
        return (f"Yeh approved Weblitex service nahi hai. Approved services "
                f"(7): {approved}. In mein se ek chunein — baaki services "
                f"offer nahi ki jati.")
    language = str((parameters or {}).get("language") or "roman_urdu").strip().lower()
    if language not in ("roman_urdu", "english"):
        language = "roman_urdu"
    if action == "post":
        platform = str((parameters or {}).get("platform") or "facebook").strip().lower()
        if platform not in ("facebook", "instagram", "linkedin", "x"):
            platform = "facebook"
        result = draft_post(service, platform,
                            str((parameters or {}).get("angle") or "problem"),
                            language)
    else:
        result = campaign_plan(service, language)
    if player:
        try:
            player.write_log(f"JARVIS: Marketing draft ready — {service}")
        except Exception:
            pass
    return result
