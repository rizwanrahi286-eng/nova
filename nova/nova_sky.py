"""Nova Sky activation parsing (2026-12-22 rebuild).

Muhammad's order: Nova Sky must activate by voice/text exactly the
way a person would say it — "Hey Nova, activate Sky", "open Sky",
"Nova Sky kholo" — and by the Nova Sky button. Closing phrases:
"close Sky", "Sky band karo", "stop Sky".

Deterministic parsing in code (never left to the model), EN +
Roman Urdu. Returns {"action": "activate"|"deactivate",
"task": <remainder command or "">} or None.
"""

from __future__ import annotations

import re

_ACTIVATE = (
    r"(?:hey\s+|hi\s+|ok\s+)?nova[\s,]+(?:activate|open|start|"
    r"chalao|kholo|on\s+karo)\s+(?:nova\s+)?sky",
    r"(?:activate|open|start)\s+(?:nova\s+)?sky",
    r"(?:nova\s+)?sky\s+(?:activate|open|start|chalao|kholo|"
    r"on\s+karo|mode)",
    r"nova\s+sky\s+kholo",
    r"sky\s+kholo",
)
_DEACTIVATE = (
    r"(?:close|stop|band\s+karo|off\s+karo|exit)\s+(?:nova\s+)?sky",
    r"(?:nova\s+)?sky\s+(?:close|stop|band|off|band\s+karo)",
    r"nova[\s,]+(?:close|stop|band\s+karo)\s+(?:nova\s+)?sky",
)


def parse_sky_command(text: str) -> dict | None:
    raw = (text or "").strip()
    low = re.sub(r"\s+", " ", raw.lower().strip(" .!"))
    if not low or "sky" not in low:
        return None
    for pat in _DEACTIVATE:
        m = re.search(pat, low)
        if m:
            return {"action": "deactivate", "task": ""}
    for pat in _ACTIVATE:
        m = re.search(pat, low)
        if m:
            rest = (low[:m.start()] + " " + low[m.end():]).strip(
                " ,.!")
            rest = re.sub(r"^(?:aur|and|phir|then)\s+", "", rest)
            rest = re.sub(r"\s+(?:aur|and)$", "", rest)
            # A bare greeting left over is not a task.
            if rest in ("hey nova", "nova", "hey", ""):
                rest = ""
            return {"action": "activate", "task": rest}
    return None
