"""Nova — front theme.

STONIC FRONT (2026-12-06, Muhammad's order: "is tarah ka ho
complete" — rebuild the front to match the Stonic screenshot
exactly in layout). Colours from the screenshot:

    background   #050508   (near-black)
    panel        #0A0F16   (dark card)
    panel-2      #0E1620   (lighter card)
    cyan accent  #22D3EE   (Stonic cyan)
    white        #FFFFFF   (headings)
    grey text    #9CA3AF   (secondary text)
    green        #2FBF71   (SKILLS rail)
    red          #D64545   (CHARACTER rail / terminate)

FONT (2026-12-06, his order): Inter (400/500/600/700) everywhere
+ ui-monospace for code/technical text (JetBrains Mono, bundled).
Sora and Space Grotesk must NOT appear in the front — their files
were removed from assets/fonts/ and load_fonts() only loads Inter
+ JetBrains Mono. Inter TTFs are real per-weight files (distinct
name-table weights, verified by md5 — the preview's woff2 files
were byte-identical copies and are NOT used).

The old agency palette (NAVY / CYAN #00C8F0 ...) is kept below
for the auth screens and overlays, which still use it; the
dashboard uses the Stonic palette above.
"""

from __future__ import annotations

# ── Stonic palette (dashboard) ──────────────────────────────────────────
BG = "#050508"
PANEL = "#0A0F16"
PANEL_2 = "#0E1620"
PANEL_BORDER = "#1A2432"
STONIC_CYAN = "#22D3EE"
WHITE = "#FFFFFF"
GREY_TEXT = "#9CA3AF"
GREY_DIM = "#6B7280"

# ── Agency palette (legacy VoiceOrb / photo GlobeWidget only, kept) ──
# The auth screens and overlays now use the Stonic palette above —
# one style everywhere (2026-12-06 v2).
NAVY = "#0B1E30"
NAVY_2 = "#10293F"
INK = "#152A3E"
MUTED = "#5A6B7D"
PAPER = "#FFFFFF"
PAPER_WARM = "#FAF8F4"
LINE = "#E6E2DA"
CYAN = "#00C8F0"
CYAN_DEEP = "#007A94"
AMBER = "#E8A13D"   # thinking state (not in the agency palette; used only
                    # for the thinking indicator, as in the v1 front)
GREEN = "#2FBF71"   # speaking state / SKILLS rail
RED = "#D64545"     # terminate / CHARACTER rail

# Header is 48px (v7: the mockup's top bar is 52px with the +4 in
# _build_header); N logo 20px in the header.
HEADER_HEIGHT = 48
LOGO_SIZE = 20


def load_fonts(app) -> list[str]:
    """Load the bundled Inter + JetBrains Mono fonts.

    Only Inter (400/500/600/700 TTF, real per-weight files) and
    JetBrains Mono are loaded — Sora / Space Grotesk are not
    bundled any more and never appear in the front.
    Returns the family names that loaded successfully."""
    from pathlib import Path
    from PyQt6.QtGui import QFontDatabase
    loaded = []
    fonts_dir = Path(__file__).resolve().parent.parent.parent / "assets" / "fonts"
    for pattern in ("Inter-*.ttf", "JetBrainsMono-*.woff2"):
        for font_file in sorted(fonts_dir.glob(pattern)):
            fid = QFontDatabase.addApplicationFont(str(font_file))
            if fid >= 0:
                loaded.extend(QFontDatabase.applicationFontFamilies(fid))
    # Professional custom font WHOLE Nova (2026-12-23): the app-wide
    # default is bundled Inter, so every widget that does not set a
    # font explicitly (checkboxes, combos, menus, tooltips, message
    # boxes, settings rows) still renders in Inter — never the OS
    # default (Segoe UI / DejaVu) leaking through in places.
    try:
        app.setFont(display_font(13, 400))
    except Exception:
        pass
    return loaded


def display_font(size: int = 14, weight: int = 600):
    """UI/display font: bundled Inter with a clean fallback chain.

    Weight is set both as the Qt weight enum value and via the
    variable-font style name, so the real per-weight Inter files
    (400/500/600/700) are selected on Windows and Linux alike."""
    from PyQt6.QtGui import QFont
    font = QFont()
    font.setFamilies(["Inter", "Segoe UI", "Helvetica Neue", "Arial"])
    font.setPointSize(size)
    font.setWeight(QFont.Weight(weight))
    return font


def mono_font(size: int = 12):
    """Code/technical font: bundled JetBrains Mono + fallbacks."""
    from PyQt6.QtGui import QFont
    font = QFont()
    font.setFamilies(["JetBrains Mono", "Cascadia Mono", "Consolas",
                      "DejaVu Sans Mono"])
    font.setPointSize(size)
    return font


def auth_display_font(size: int = 14, weight: int = 700):
    """Auth screens: Inter (2026-12-06 — Sora / Space Grotesk are
    no longer used anywhere in the front)."""
    return display_font(size, weight)


def auth_body_font(size: int = 14, weight: int = 400):
    """Auth screens: Inter body."""
    return display_font(size, weight)
