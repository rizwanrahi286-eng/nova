"""Nova — land bitmap for the dotted globe (generated data).

Derived 2026-12-06 from the bundled Blue Marble equirectangular
texture (assets/earth-texture.jpg) by sampling a lat/lon grid and
classifying land vs ocean by colour — REAL continent outlines, not
a hand-drawn guess and not a random mask. Regenerate with
~/workspace/nova-v2/gen_landmask.py if the texture ever changes.

Grid: lat 84..-60 step 3 (49 rows, north to
south), lon -180..<180 step 3 (120 cols).
Bits are packed row-major, MSB first, base64-encoded
(1530 land cells of 5880).
"""

import base64 as _base64

LAT_MAX = 84
LAT_MIN = -60
LAT_STEP = 3
LON_MIN = -180
LON_STEP = 3
ROWS = 49
COLS = 120

_DATA = (
    "AAAAAAAAAAAAAAAAAAAAAAAABv3/9gAAAAAAAAAAAAABCO//+AAAAAAAAAAAAAABi8B//AAAAYA/wDIAAAAXU/A/6AAAAh7//x4AAAP5/JwP8AACAHv+Y73/xAAD/40fAAA/PG8Aw/7/BThp3AQMAAFvvM4AACX2AqD+EAAAAAHj/uAvQCIAAACb+B4AABBH/v3vngAgAAA3/7+AAFH////3f4BAAAAb//+AAB////8//+AAAAAP/vxgAB///////+AAAAAf/v0AAA/8d////8AAAAAf/vgAAD0cO////wAAAAAf/+AAAHAH+/f/8hAAAAAP/+AAAAcA////+SAAAAAH/8AAAD8A////+AAAAAAB/gAAAH//////+AAAAAAA8EAAAP//+///+AAAAAAAcAAAAf//fx//8AAAAAAAcyAAAf//vw/fAAAAAAAAPgAAAf//vgcPAAAAAAAAA4AAAf//2AYHgAAAAAAAAIgAAf//4AIFgAAAAAAAAD8AAP//+AIFAgAAAAAAAB/AAHv/+AACEAAAAAAAAB/wAAD/8AAGMAAAAAAAAD/wAAD/4AACcAAAAAAAAD/+AAD/wAADqTAAAAAAAD//gAB/gAAAAB4AAAAAAD//gAB/wAAAAhQAAAAAAB//AAB/wAAAAAAAAAAAAB/+AAB/yAAAA8gAAAAAAAf+AAD/mAAAB/gAAAAAAAf+AAB/GAAAH/wQAAAAAAf4AAB/EAAAP/4AAAAAAAfwAAA+AAAAP/8AAAAAAAfwAAA+AAAAH/8AAAAAAAfgAAAcAAAAHH4AAAAAAA+AAAAAAAAAAB4CAAAAAA8AAAAAAAAAAAABAAAAAA4AAAAAAAAAAAQCAAAAAAwAAAAAAAAAAAAMAAAAAAwAAAAAAAAAAAAAAAAAAAgAAAAAAAAAAAAAAAAAAAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
)

_BITS = bytes(_base64.b64decode(_DATA))


def is_land(lat: float, lon: float) -> bool:
    """True when the lat/lon cell is land (nearest grid cell)."""
    lat = max(LAT_MIN, min(LAT_MAX, lat))
    lon = ((lon - LON_MIN) % 360.0) + LON_MIN
    ri = int(round((LAT_MAX - lat) / LAT_STEP))
    ci = int(round((lon - LON_MIN) / LON_STEP))
    ri = max(0, min(ROWS - 1, ri))
    ci = max(0, min(COLS - 1, ci))
    idx = ri * COLS + ci
    return bool(_BITS[idx // 8] & (1 << (7 - idx % 8)))


def land_cells() -> list[tuple[float, float]]:
    """All (lat, lon) land cell centres, north to south."""
    cells = []
    for ri in range(ROWS):
        for ci in range(COLS):
            idx = ri * COLS + ci
            if _BITS[idx // 8] & (1 << (7 - idx % 8)):
                cells.append((LAT_MAX - ri * LAT_STEP,
                              LON_MIN + ci * LON_STEP))
    return cells
