# Fonts bundled with Nova (all SIL Open Font License 1.1)

- `Inter-*.ttf` (Regular/Medium/SemiBold/Bold) — THE front font since
  the Stonic rebuild (2026-12-06, Muhammad's order): Inter everywhere
  (dashboard + auth), JetBrains Mono for code/technical text.
- `JetBrainsMono-Variable-*.woff2` — mono font for the dashboard.

Inter + JetBrains Mono source: Fontsource builds of the Google Fonts
releases (github.com/fontsource/font-files). The Inter TTFs were
converted woff2 -> TTF with fontTools and given correct name-table
weights, because the preview's own woff2 files were all byte-identical
copies (Inter-400/500/600/700 were the same Regular-400 outlines), so
Qt could not tell the weights apart and every weight rendered
identically. With the real per-weight files, Qt selects 400/500/
600/700 correctly (verified by pixel-ink comparison, 2026-12-06;
md5s of the four TTFs are all distinct).

Sora and Space Grotesk were REMOVED from the bundle on 2026-12-06
(Stonic rebuild): they must NOT appear in the front. Do not re-add
them without Muhammad's order.
