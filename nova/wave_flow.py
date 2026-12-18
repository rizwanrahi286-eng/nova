"""Nova Wave Flow — state-reactive ambient background (Day 7).

Muhammad's order (2026-12-17 evening): the wave-flow fluid motion
from his reference reel (After Effects Wave Warp + CC Lens + Radial
Fast Blur style) inside Nova — slow navy/cyan lehren on the
dashboard background, professional, text never cut or overlapped.

Research basis (verified live 2026-12-18): Dec 2026 voice-AI
interfaces converged on a living colour field that breathes while
idle, pulses while listening, swirls while thinking and churns
faster while speaking (Siri / ChatGPT voice / Gemini Live pattern;
glass-lens voice orbs published 14 Dec 2026 with reduced-motion
fallbacks). Nova's version is its own clean code: a deterministic
sine field (wave-warp feel) + a moving lens centre, mapped through
a navy -> deep cyan -> cyan -> soft violet palette, drawn BEHIND
the opaque Stonic panels so readability never changes.

This module is pure maths (no Qt) so it is unit-testable headless.
The QWidget that paints it lives in nova/gui/wave_flow.py.
"""

from __future__ import annotations

import math

# Palette stops: (position, (r, g, b)) — navy/cyan, Muhammad's order.
PALETTE = (
    (0.00, (3, 10, 24)),      # deep navy (near Stonic BG)
    (0.32, (6, 26, 48)),      # navy
    (0.55, (0, 74, 110)),     # deep cyan
    (0.72, (0, 150, 190)),    # cyan
    (0.88, (34, 211, 238)),   # Stonic cyan #22D3EE
    (1.00, (170, 240, 255)),  # pale highlight (rare peaks only)
)

# Per-state motion: speed multiplies phase advance, amplitude the
# wave height, brightness the overall glow. Idle is slow + dim so
# the dashboard stays calm; speaking is the most alive.
STATE_PARAMS = {
    "idle":      {"speed": 0.45, "amplitude": 0.75, "brightness": 0.55},
    "listening": {"speed": 0.80, "amplitude": 1.00, "brightness": 0.85},
    "thinking":  {"speed": 1.15, "amplitude": 0.90, "brightness": 1.00},
    "speaking":  {"speed": 1.45, "amplitude": 1.20, "brightness": 1.00},
    "connecting": {"speed": 1.00, "amplitude": 0.85, "brightness": 0.90},
    "error":     {"speed": 0.30, "amplitude": 0.50, "brightness": 0.40},
}
DEFAULT_STATE = "idle"


def params_for(state: str) -> dict:
    return STATE_PARAMS.get((state or "").lower(),
                            STATE_PARAMS[DEFAULT_STATE])


def field_value(x: float, y: float, t: float, state: str = "idle") -> float:
    """Wave field at normalised (x, y) in [0,1]x[0,1], time t (s).

    Three out-of-phase sine layers + a radial lens term around a
    slowly drifting centre — the Wave Warp + CC Lens feel from the
    reference, in own code. Returns a value in [0, 1].
    """
    p = params_for(state)
    amp = p["amplitude"]
    cx = 0.50 + 0.18 * math.sin(t * 0.22)
    cy = 0.48 + 0.14 * math.cos(t * 0.19)
    r = math.hypot(x - cx, (y - cy) * 1.6)
    v = (0.42
         + 0.20 * amp * math.sin((x * 3.2 + y * 1.4) * math.pi
                                 - t * 0.75 + 1.6 * math.sin(y * 5 + t * 0.35))
         + 0.16 * amp * math.sin((y * 4.5 - x * 1.2) * math.pi
                                 + t * 0.55 + 1.2 * math.sin(x * 4 - t * 0.25))
         + 0.14 * amp * math.sin(r * 14 - t * 1.10))
    return max(0.0, min(1.0, v))


def color_at(v: float, state: str = "idle") -> tuple[int, int, int]:
    """Map a field value through the navy/cyan palette."""
    v = max(0.0, min(1.0, v))
    bright = params_for(state)["brightness"]
    for (p0, c0), (p1, c1) in zip(PALETTE, PALETTE[1:]):
        if p0 <= v <= p1:
            f = 0.0 if p1 == p0 else (v - p0) / (p1 - p0)
            return tuple(max(0, min(255, round(
                (c0[i] + (c1[i] - c0[i]) * f) * bright))) for i in range(3))
    return PALETTE[-1][1]


def ribbon_points(width: float, base_y: float, t: float, *,
                  phase: float = 0.0, amplitude: float = 40.0,
                  wavelength: float = 620.0, segments: int = 48,
                  state: str = "idle") -> list[tuple[float, float]]:
    """One flowing ribbon edge: sine wave warped by a second sine.

    Used by the GUI painter to draw translucent wave bands; kept
    pure here so geometry is testable without Qt.
    """
    amp = amplitude * params_for(state)["amplitude"]
    pts = []
    for i in range(segments + 1):
        x = width * i / segments
        y = (base_y
             + amp * math.sin(2 * math.pi * x / wavelength
                              + phase + t * 0.45)
             + amp * 0.45 * math.sin(2 * math.pi * x / (wavelength * 0.43)
                                     - phase * 1.7 - t * 0.30))
        pts.append((x, y))
    return pts
