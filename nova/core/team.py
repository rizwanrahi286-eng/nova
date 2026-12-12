"""Nova v2 — agent team orchestrator.

A small team inside one agent (Paperclip org-chart shape, run locally):

    Director    — owns the outcome, breaks the request into steps
    Researcher  — reads sources, quotes, checks, says when evidence is thin
    Builder     — writes code / files / drafts
    QA          — verifies each step against its acceptance criterion

A request becomes a Plan: ordered steps, each with a role, a task, and an
acceptance criterion. The orchestrator runs each step with the worker
registered for that role, then QA checks the result. A failed step is
retried once; a second failure stops the plan with an honest report —
never a claimed success.

Workers are plain callables injected by the caller:
    worker(step, context) -> str   (the step's result, as text)

No model calls live here — the production wiring passes workers that call
the brain (Gemini / local model). This module is the coordination logic
only, so it is testable without any API key. Stdlib only.
"""

from __future__ import annotations

from dataclasses import dataclass, field

ROLES = {
    "director": "Owns the outcome. Breaks the request into steps with an "
                "acceptance criterion each. Never does the work itself.",
    "researcher": "Reads sources in full, quotes findings, checks them, "
                  "says when evidence is thin. A snippet is a lead, not proof.",
    "builder": "Writes code, files and drafts. Shows the finished thing, "
               "not a description of it.",
    "qa": "Verifies each step against its acceptance criterion before "
          "anything is called done. Reports failure plainly.",
}

MAX_RETRIES = 1


@dataclass
class PlanStep:
    role: str
    task: str
    acceptance: str
    result: str | None = None
    passed: bool | None = None
    attempts: int = 0

    def __post_init__(self) -> None:
        if self.role not in ROLES:
            raise ValueError(f"unknown role: {self.role}")
        if not self.task.strip() or not self.acceptance.strip():
            raise ValueError("a step needs both a task and an acceptance criterion")


@dataclass
class TeamReport:
    steps: list[PlanStep] = field(default_factory=list)
    passed: bool = False
    summary: str = ""

    def failed_steps(self) -> list[PlanStep]:
        return [s for s in self.steps if s.passed is False]


def _qa_check(step: PlanStep) -> bool:
    """Default QA: a result must exist and be non-empty.

    Production wiring replaces this with a real check (the QA worker reads
    the result against the acceptance criterion). The default is deliberately
    strict — an empty result is never a pass.
    """
    return bool(step.result and step.result.strip())


class Team:
    """Runs a plan through role workers with QA after every step."""

    def __init__(self, workers: dict, qa_check=None):
        unknown = set(workers) - set(ROLES)
        if unknown:
            raise ValueError(f"unknown roles in workers: {sorted(unknown)}")
        self.workers = workers
        self.qa_check = qa_check or _qa_check

    def run(self, steps: list[PlanStep], context: dict | None = None) -> TeamReport:
        context = context or {}
        report = TeamReport(steps=list(steps))
        for step in report.steps:
            worker = self.workers.get(step.role)
            if worker is None:
                step.result = f"no worker registered for role '{step.role}'"
                step.passed = False
                report.summary = (f"Stopped: no {step.role} worker for "
                                  f"'{step.task}'.")
                break
            step.passed = False
            while step.attempts <= MAX_RETRIES:
                step.attempts += 1
                try:
                    step.result = worker(step, context)
                    ok = self.qa_check(step)
                except Exception as exc:  # a worker error is a QA failure,
                    step.result = f"worker error: {exc}"  # never a pass
                    ok = False
                if ok:
                    step.passed = True
                    break
                if step.attempts <= MAX_RETRIES:
                    step.result = (f"{step.result}\n"
                                   f"[QA] did not meet: {step.acceptance} — retrying")
            if step.passed is not True:
                report.summary = (f"Stopped at '{step.task}' ({step.role}): "
                                  f"QA failed after {step.attempts} attempt(s) — "
                                  f"{step.acceptance} not met.")
                break
        else:
            report.passed = True
            report.summary = (f"Done: {len(report.steps)} step(s) passed QA.")
        if not report.passed and not report.summary:
            report.summary = "Stopped: no steps ran."
        return report
