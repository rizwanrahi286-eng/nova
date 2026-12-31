"""Agent Motion UI model (Nova v0.18.0, 2026-12-24).

Muhammad sent a reel about four UI libraries that stop an app
looking AI-made (affectUI, HorizonX, Libraries.dev,
Transitions.dev). Verified live the same day:

* affectUI -- real, React components for agent runs, tool calls,
  traces, handoffs and approvals; free core + paid Pro.
* HorizonX -- real, premium shaders/textures/3D mockups; paid
  subscription (Starter shown at $24.99/month), not free.
* Libraries.dev -- real, nine MIT UI-effect libraries (border
  beam, thinking orbs, voice glow/ring, liquid metal, ...).
* Transitions.dev -- real, 43+ crafted transitions on GitHub /
  48+ on the site; free core + Pro, plus an agent motion skill.

Nova is a PyQt desktop app, not React, so none of that code is
copied or installed here. This module is Nova's own clean-room
equivalent of the *ideas*: an inspectable agent run (plan steps,
one-line tool calls, approval pause), a thinking-orb state, a
border-beam working glow, and a small catalogue of crafted
transitions with honest placement rules:

* a wait under 2s gets no effect at all (motion must earn it);
* 2s or more gets the thinking orb beside a text label;
* over 3s the working card also gets the border beam;
* never two effects on the same or neighbouring element;
* reduced motion turns every transition into an instant swap.

Pure stdlib, no Qt, so the rules are unit-testable headless.
The widgets live in nova.gui.agent_motion.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

# -- states -------------------------------------------------------
ORB_STATES = ("listening", "thinking", "searching", "writing",
              "working", "approval", "done", "error")
STEP_STATUSES = ("pending", "running", "approval", "done",
                 "error", "skipped")
TOOL_STATUSES = ("running", "done", "error", "approval")

# Legal step moves. A finished step never reopens silently;
# retry creates a new step so the run history stays honest.
_STEP_MOVES = {
    "pending": {"running", "skipped", "approval"},
    "running": {"done", "error", "approval"},
    "approval": {"running", "done", "error", "skipped"},
    "done": set(),
    "error": set(),
    "skipped": set(),
}


def effect_for_wait(seconds: float) -> str:
    """Which motion a wait has earned: none / orb / orb+beam."""
    if seconds < 2.0:
        return "none"
    if seconds <= 3.0:
        return "orb"
    return "orb+beam"


# -- crafted transition catalogue (own timings, own names) -------
@dataclass(frozen=True)
class Transition:
    name: str
    use: str
    duration_ms: int
    easing: str          # Qt QEasingCurve name, kept as text here

    def effective_ms(self, reduced_motion: bool = False) -> int:
        return 0 if reduced_motion else self.duration_ms


TRANSITIONS = (
    Transition("card-resize", "card grows/shrinks smoothly", 240, "OutCubic"),
    Transition("number-pop", "counter digit flips in", 320, "OutBack"),
    Transition("badge-pop", "notification badge springs in", 280, "OutBack"),
    Transition("text-swap", "status text swaps with blur/fade", 200, "OutCubic"),
    Transition("menu-origin", "menu opens from its button", 180, "OutCubic"),
    Transition("modal-scale", "dialog scales up from centre", 220, "OutCubic"),
    Transition("panel-reveal", "side panel slides in", 260, "OutCubic"),
    Transition("success-check", "tick draws itself on done", 420, "OutCubic"),
    Transition("error-shake", "input shakes, then settles", 360, "OutCubic"),
    Transition("icon-swap", "icon cross-fades/rotates", 200, "OutCubic"),
    Transition("avatar-spring", "hovered avatar springs up", 300, "OutBack"),
    Transition("page-slide", "views move side by side", 300, "InOutCubic"),
)


def transition(name: str) -> Transition:
    for t in TRANSITIONS:
        if t.name == name:
            return t
    raise KeyError(f"unknown transition: {name}")


# -- agent run model ----------------------------------------------
@dataclass
class ToolCall:
    name: str
    summary: str = ""
    status: str = "running"
    detail: str = ""
    started: float = field(default_factory=time.monotonic)
    finished: float | None = None

    def finish(self, status: str = "done", detail: str = "") -> None:
        if status not in TOOL_STATUSES:
            raise ValueError(f"bad tool status: {status}")
        self.status = status
        if detail:
            self.detail = detail
        self.finished = time.monotonic()

    @property
    def seconds(self) -> float:
        end = self.finished or time.monotonic()
        return max(0.0, end - self.started)

    def one_line(self) -> str:
        mark = {"running": "…", "done": "✓",
                "error": "✕", "approval": "!"}[self.status]
        text = f"{mark} {self.name}"
        if self.summary:
            text += f" — {self.summary}"
        if self.status in ("done", "error"):
            text += f"  ({self.seconds:.1f}s)"
        return text


@dataclass
class RunStep:
    title: str
    status: str = "pending"
    tools: list = field(default_factory=list)

    def move(self, status: str) -> None:
        if status not in STEP_STATUSES:
            raise ValueError(f"bad step status: {status}")
        if status != self.status and \
                status not in _STEP_MOVES[self.status]:
            raise ValueError(
                f"step {self.title!r}: {self.status} -> {status} "
                "is not a legal move")
        self.status = status


@dataclass
class AgentRun:
    """One delegated task, inspectable while it runs."""
    title: str
    steps: list = field(default_factory=list)
    orb_state: str = "thinking"
    approval_text: str = ""
    started: float = field(default_factory=time.monotonic)
    finished: float | None = None

    @classmethod
    def plan(cls, title: str, step_titles) -> "AgentRun":
        return cls(title=title,
                   steps=[RunStep(t) for t in step_titles])

    @property
    def seconds(self) -> float:
        end = self.finished or time.monotonic()
        return max(0.0, end - self.started)

    @property
    def effect(self) -> str:
        return effect_for_wait(self.seconds)

    def current_step(self) -> RunStep | None:
        for s in self.steps:
            if s.status in ("running", "approval"):
                return s
        for s in self.steps:
            if s.status == "pending":
                return s
        return None

    def start_next(self) -> RunStep | None:
        step = self.current_step()
        if step is not None and step.status == "pending":
            step.move("running")
            self.orb_state = "working"
        return step

    def add_tool(self, name: str, summary: str = "") -> ToolCall:
        step = self.current_step() or self.start_next()
        if step is None:
            step = RunStep("Kaam")
            self.steps.append(step)
            step.move("running")
        tool = ToolCall(name=name, summary=summary)
        step.tools.append(tool)
        return tool

    def request_approval(self, text: str) -> None:
        """Pause the run for a human decision. The backend (Safety
        Guard) still enforces it; this only shows the pause."""
        self.approval_text = text
        self.orb_state = "approval"
        step = self.current_step()
        if step is not None and step.status in ("pending", "running"):
            step.move("approval")

    def resolve_approval(self, approved: bool) -> None:
        self.approval_text = ""
        step = self.current_step()
        if step is not None and step.status == "approval":
            step.move("running" if approved else "skipped")
        self.orb_state = "working" if approved else "listening"

    def complete_step(self, ok: bool = True) -> None:
        step = self.current_step()
        if step is not None and step.status in ("running", "approval"):
            step.move("done" if ok else "error")
        self.start_next()

    def finish(self, ok: bool = True) -> None:
        for s in self.steps:
            if s.status in ("running", "approval"):
                s.move("done" if ok else "error")
            elif s.status == "pending":
                # ok=True means the whole run delivered, so a
                # trailing answer step counts done, not skipped.
                s.move("running")
                s.move("done" if ok else "skipped")
            for tool in s.tools:
                if tool.status == "running":
                    tool.finish("done" if ok else "error")
        self.orb_state = "done" if ok else "error"
        self.approval_text = ""
        self.finished = time.monotonic()

    def summary_line(self) -> str:
        done = sum(1 for s in self.steps if s.status == "done")
        return (f"{self.title} — {done}/{len(self.steps)} steps, "
                f"{self.seconds:.1f}s, orb={self.orb_state}")
