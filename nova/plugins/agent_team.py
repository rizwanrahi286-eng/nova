"""Agent team plugin — Director / Researcher / Builder / QA.

A plugin front for the v2 Team orchestrator (nova.core.team): a request
becomes a Plan — ordered steps, each with a role, a task and an
acceptance criterion — and the team runs each step with QA after every
one. A failed step is retried once; a second failure stops the plan
with an honest report, never a claimed success.

Re-pointed for the clean rebuild (the old version called Mark-LVII's
core.gemini and core/tasks background engine — both gone):

    Director    the injected model (session_memory["model_json"]) breaks
                the request into steps. No model -> a fixed 2-step plan
                (research, then build) so the team still runs.
    Researcher  the injected model, grounded with a live web search
                (nova.tools web_search) when the step asks for facts.
    Builder     the injected model writes the draft/file text; files are
                written only through code_helper with the confirmation
                gate (the plugin never writes files itself).
    QA          the injected model judges the step's result against its
                acceptance criterion. No model -> the strict fallback
                (a non-empty result passes) and the report says so
                plainly.

Every run is also a task in the task memory: the run creates one (or
links to the task_id given) and moves it given -> planned -> doing ->
done/failed, so the work is tracked in the same list the user asks
about. run() returns in seconds — the steps run on a daemon worker
thread and report through the thread-safe player methods.
"""

from __future__ import annotations

import threading

from ..core.team import ROLES, PlanStep, Team
from . import task_memory

PLUGIN = {
    "name": "agent_team",
    "description": (
        "Run a multi-step job with a small team: a Director breaks the request "
        "into steps, a Researcher reads sources in full, a Builder writes the "
        "draft/code/file, and QA checks every step against its acceptance "
        "criterion before anything is called done. Use this for jobs too big "
        "for one answer — research reports, drafts, multi-part builds — "
        "instead of answering directly. A failed step stops the plan honestly; "
        "it is never reported as done. Actions: plan (Director only, shows "
        "the steps) or run (the whole team, in the background)."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "plan | run",
                "enum": ["plan", "run"],
            },
            "request": {"type": "STRING", "description": "What the team should do"},
            "task_id": {"type": "STRING",
                        "description": "Optional task-memory id to track this run under"},
        },
        "required": ["action", "request"],
    },
    "tier": "extra",
    "brief": "Run a job with a Director/Researcher/Builder/QA team, QA after every step.",
}


def _model(session_memory):
    return (session_memory or {}).get("model")


def _model_json(session_memory):
    return (session_memory or {}).get("model_json")


# ── Director ─────────────────────────────────────────────────────────────────

def _director_prompt(request: str) -> str:
    return (
        "You are the Director of a small agent team. Break this request into "
        "ordered steps. Each step has one role (researcher or builder), one "
        "concrete task, and one acceptance criterion — a checkable sentence "
        "QA will use to decide pass or fail.\n\n"
        "Roles:\n"
        f"  researcher — {ROLES['researcher']}\n"
        f"  builder — {ROLES['builder']}\n\n"
        "Rules: 1-5 steps, no step for the Director, none for QA (QA checks "
        "every step automatically). Keep steps concrete and ordered — "
        "research before building when the build needs facts.\n\n"
        f"Request: {request}\n\n"
        "Reply with JSON only: "
        '{"steps": [{"role": "researcher", "task": "...", '
        '"acceptance": "..."}, ...]}'
    )


def _fallback_plan(request: str) -> list[PlanStep]:
    """No-model plan: research first, then build. Used when no Gemini key
    is configured — the team still runs, and the report says the plan was
    the fallback, not Director-made."""
    return [
        PlanStep(role="researcher", task=f"Research: {request}",
                 acceptance="at least 2 facts with sources are listed"),
        PlanStep(role="builder", task=f"Build/draft the result for: {request}",
                 acceptance="a finished draft or file content is produced"),
    ]


def _plan_steps(request: str, session_memory) -> tuple[list[PlanStep], bool]:
    """(steps, used_fallback_plan). Raises only when the model errors and
    no fallback is possible — the fallback always works, so this only
    raises on a malformed request."""
    model_json = _model_json(session_memory)
    if model_json is not None:
        try:
            data = model_json(_director_prompt(request))
        except Exception:
            data = None
        if isinstance(data, dict) and isinstance(data.get("steps"), list):
            steps = []
            for raw in data["steps"][:5]:
                if not isinstance(raw, dict):
                    continue
                role = str(raw.get("role") or "").strip().lower()
                task = str(raw.get("task") or "").strip()
                acceptance = str(raw.get("acceptance") or "").strip()
                if role not in ("researcher", "builder") or not task or not acceptance:
                    continue
                steps.append(PlanStep(role=role, task=task, acceptance=acceptance))
            if steps:
                return steps, False
    return _fallback_plan(request), True


def _format_plan(steps: list[PlanStep], fallback: bool = False) -> str:
    lines = [f"Team plan — {len(steps)} step(s):"]
    if fallback:
        lines.append("(No model configured — fallback plan: research, then build.)")
    for i, step in enumerate(steps, 1):
        lines.append(f"  {i}. [{step.role}] {step.task}")
        lines.append(f"     Accept: {step.acceptance}")
    return "\n".join(lines)


# ── step workers ─────────────────────────────────────────────────────────────

def _qa_prompt(step: PlanStep) -> str:
    result = (step.result or "")[:6000]
    return (
        "You are QA. Judge this step's result against its acceptance "
        "criterion. Be strict: a result that does not meet the criterion "
        "fails, even if it looks like effort.\n\n"
        f"Step task: {step.task}\n"
        f"Acceptance criterion: {step.acceptance}\n\n"
        f"Result:\n{result}\n\n"
        "Reply with JSON only: {\"pass\": true/false, "
        "\"reason\": \"one sentence\"}"
    )


def _worker(step: PlanStep, context: dict) -> str:
    """Researcher/Builder step via the injected model. The researcher
    grounds itself with a live web search first when the step needs
    facts; the builder writes draft content (files go through
    code_helper, never from here)."""
    model = context.get("model")
    if model is None:
        raise RuntimeError("no model configured — add a Gemini key in "
                           "Settings to run team steps")
    prompt = step.task
    if step.role == "researcher":
        from ..tools.base import ToolContext
        from ..tools.web_tools import web_search
        try:
            search = web_search(ToolContext(), {"query": step.task})
            prompt = (f"Research this, using the live web results below. "
                      f"Quote findings with their source. Say plainly when "
                      f"evidence is thin.\n\nTask: {step.task}\n\n"
                      f"Web results:\n{search}")
        except Exception:
            pass
        role_text = ("You are the Researcher. Read sources in full, quote "
                     "findings, check them, say when evidence is thin.")
    elif step.role == "builder":
        role_text = ("You are the Builder. Write the finished draft/code/"
                     "file content — show the finished thing, not a "
                     "description of it.")
    else:
        role_text = "Do this step and report the outcome."
    answer = model(f"{role_text}\n\nStep: {prompt}\n\n"
                   f"Acceptance: {step.acceptance}")
    if not (answer or "").strip():
        raise RuntimeError("the model returned nothing for this step")
    return str(answer)


def _qa_check_factory(session_memory):
    def _qa_check(step: PlanStep) -> bool:
        model_json = _model_json(session_memory)
        if model_json is not None:
            try:
                data = model_json(_qa_prompt(step))
            except Exception:
                data = None
            if isinstance(data, dict) and isinstance(data.get("pass"), bool):
                step.result = (f"{step.result or ''}\n[QA] "
                               f"{'pass' if data['pass'] else 'fail'}: "
                               f"{data.get('reason') or ''}").strip()
                return bool(data["pass"])
        ok = bool(step.result and step.result.strip())
        step.result = (f"{step.result or ''}\n[QA] model QA unavailable — "
                       f"heuristic check only (non-empty result "
                       f"{'passes' if ok else 'fails'})").strip()
        return ok
    return _qa_check


# ── the run, on a worker thread ──────────────────────────────────────────────

def _log(player, text: str) -> None:
    if player:
        try:
            player.write_log(text)
        except Exception:
            pass


def _run_team(request: str, steps: list[PlanStep], task_id: str | None,
              player, session_memory) -> None:
    store = task_memory.get_store(session_memory)
    try:
        if task_id:
            try:
                store.set_status(task_id, "doing", "team started")
            except Exception:
                pass
        context = {"model": _model(session_memory), "request": request}
        team = Team(workers={"researcher": _worker, "builder": _worker,
                             "director": _worker, "qa": _worker},
                    qa_check=_qa_check_factory(session_memory))
        report = team.run(steps, context)
        lines = [f"Team — {request}", ""]
        for i, step in enumerate(report.steps, 1):
            mark = "PASS" if step.passed else "FAIL"
            lines.append(f"  {i}. [{mark}] [{step.role}] {step.task}")
            if step.result:
                lines.append(f"     {step.result[:1500]}")
        lines.append("")
        lines.append(report.summary)
        final = "\n".join(lines)
        _log(player, f"JARVIS: Team finished — {report.summary}")
        if player:
            try:
                player.show_content("TEAM REPORT", final[:4000])
            except Exception:
                pass
            say = getattr(player, "request_say", None)
            if callable(say):
                try:
                    say("[TEAM FINISHED] " + report.summary +
                        " The full report is on the screen.")
                except Exception:
                    pass
        if task_id:
            try:
                store.set_status(task_id, "done" if report.passed else "failed",
                                 report.summary[:300])
            except Exception:
                pass
    except Exception as e:
        _log(player, f"ERR: Team run failed: {e}")
        if task_id:
            try:
                store.set_status(task_id, "failed", f"team run failed: {e}")
            except Exception:
                pass


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = str((parameters or {}).get("action") or "").strip().lower()
    request = str((parameters or {}).get("request") or "").strip()
    if action not in ("plan", "run"):
        return "Team ke liye action bataiye: plan ya run."
    if not request:
        return "Team ko kya karna hai? Request bataiye."
    try:
        steps, fallback = _plan_steps(request, session_memory)
    except Exception as e:
        return f"Sir, team plan nahi bana saki: {e}"
    if action == "plan":
        result = _format_plan(steps, fallback)
        _log(player, f"JARVIS: {result}")
        return result
    # run: track it in the task memory, then hand the steps to a worker thread.
    task_id = str((parameters or {}).get("task_id") or "").strip() or None
    try:
        store = task_memory.get_store(session_memory)
        if task_id:
            store.set_status(task_id, "planned", "team plan ready")
        else:
            raise KeyError("no task_id given")
    except Exception:
        try:
            created = store.add(f"Team: {request[:120]}")
            task_id = created["id"]
            store.set_status(task_id, "planned", "team plan ready")
        except Exception:
            task_id = None
    thread = threading.Thread(target=_run_team,
                              args=(request, steps, task_id, player,
                                    session_memory),
                              daemon=True, name="nova-team")
    thread.start()
    _log(player, f"JARVIS: Team started — {len(steps)} step(s), task [{task_id}].")
    return (f"Team shuru ho gayi — {len(steps)} steps, QA har step ke baad. "
            f"Task [{task_id}] par track ho raha hai; jab done hoga to bata doon ga.")
