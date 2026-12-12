"""Planner plugin — break a goal into a phased, actionable plan.

Source of the workflow (ideas + behaviour only — no code copied):
    ECC (affaan-m/ECC, MIT License) — `agents/planner.md`
    (https://github.com/affaan-m/ECC)
    The ECC planner's process: requirements analysis, architecture
    review, step breakdown with file paths / dependencies / risk,
    implementation order by dependency, testing strategy, risks &
    mitigations, success criteria, and sizing into independently
    deliverable phases (MVP -> core -> edge cases -> polish).

This file is Nova's own original implementation of that workflow.
It uses our own Gemini client (via session_memory["model"] /
["model_json"]) when a key is configured, and a deterministic
template plan otherwise — the plan is always labelled with which
path produced it.

`run()` returns the plan text. With action="run" it also creates one
task-memory task per step (via the task_memory plugin) so the plan is
tracked, and — only when hand_to_team="yes" — hands the goal to the
agent_team plugin to execute.
"""

from __future__ import annotations

from . import agent_team, task_memory

PLUGIN = {
    "name": "planner",
    "description": (
        "Turn a goal into a phased implementation plan: requirements, "
        "ordered steps with dependencies and risk, testing strategy, "
        "risks & mitigations, and checkable success criteria. Steps are "
        "sized into independently deliverable phases (MVP first, then "
        "core, edge cases, polish). Use when the user asks to plan a "
        "feature, a refactor, or any multi-step job. Actions: plan "
        "(show the plan) or run (create one tracked task per step, "
        "optionally hand the goal to the agent team)."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "plan | run",
                "enum": ["plan", "run"],
            },
            "goal": {"type": "STRING",
                     "description": "The feature, refactor or job to plan"},
            "context": {"type": "STRING",
                        "description": "Optional extra context: constraints, "
                                       "files involved, what already exists"},
            "hand_to_team": {"type": "STRING",
                             "description": "run only: 'yes' hands the goal "
                                            "to the agent_team plugin; "
                                            "default 'no' (plan + tasks only)"},
        },
        "required": ["action", "goal"],
    },
    "tier": "extra",
    "brief": "Break a goal into a phased plan with steps, risks and success criteria.",
}

# ── deterministic fallback plan (no model configured) ───────────────────────

_PHASES = [
    ("Phase 1: Minimum viable",
     [("Clarify the goal and success criteria",
       "Write down exactly what 'done' means before building anything.",
       "None", "Low"),
      ("Build the smallest working slice",
       "One end-to-end path through the goal, nothing extra.",
       "Step 1", "Medium")]),
    ("Phase 2: Core experience",
     [("Implement the main behaviour",
       "The happy path, following the repo's existing patterns.",
       "Phase 1", "Medium"),
      ("Wire it into the existing code",
       "Extend what exists instead of rewriting it; keep interfaces stable.",
       "Step 3", "Medium")]),
    ("Phase 3: Edge cases & tests",
     [("Handle errors and empty states",
       "Every failure returns a clear message, never a crash or a silent skip.",
       "Phase 2", "Medium"),
      ("Add tests for the new behaviour",
       "Unit tests for the logic, plus a check that the whole flow still works.",
       "Phase 2", "Low")]),
    ("Phase 4: Polish & verify",
     [("Review, document and verify",
       "Re-read the change against the success criteria; update docs; run the full test suite.",
       "Phase 3", "Low")]),
]


def _fallback_steps(goal: str) -> list[dict]:
    """Phase-grouped steps for a goal, with the goal named in each step."""
    steps: list[dict] = []
    for phase, items in _PHASES:
        for name, why, deps, risk in items:
            steps.append({"phase": phase, "name": f"{name} — {goal}",
                          "action": f"{name} for: {goal}",
                          "why": why, "dependencies": deps, "risk": risk})
    return steps


def _model_steps(goal: str, context: str, session_memory) -> list[dict] | None:
    """Ask the model for steps in the ECC planner's shape. Returns None
    on any failure so the caller falls back to the template plan."""
    model_json = (session_memory or {}).get("model_json")
    if model_json is None:
        return None
    prompt = (
        "You are an expert planning specialist. Break this goal into "
        "ordered, concrete implementation steps grouped into phases "
        "(Phase 1 minimum viable, Phase 2 core, Phase 3 edge cases & "
        "tests, Phase 4 polish). Each step: a specific action, why it "
        "matters, its dependencies, and a risk of Low/Medium/High. "
        "Keep it to 4-8 steps. Be specific about files and behaviour; "
        "do not invent file paths that were not given.\n\n"
        f"Goal: {goal}\n"
        f"Context: {context or '(none given)'}\n\n"
        "Reply with JSON only: {\"steps\": [{\"phase\": \"...\", "
        "\"name\": \"...\", \"action\": \"...\", \"why\": \"...\", "
        "\"dependencies\": \"...\", \"risk\": \"Low\"}]}"
    )
    try:
        data = model_json(prompt)
    except Exception:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("steps"), list):
        return None
    steps = []
    for raw in data["steps"][:8]:
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("name") or "").strip()
        action = str(raw.get("action") or "").strip()
        if not name or not action:
            continue
        steps.append({
            "phase": str(raw.get("phase") or "Phase 1").strip(),
            "name": name, "action": action,
            "why": str(raw.get("why") or "").strip(),
            "dependencies": str(raw.get("dependencies") or "None").strip(),
            "risk": str(raw.get("risk") or "Medium").strip().title(),
        })
    return steps or None


def _format_plan(goal: str, context: str, steps: list[dict],
                 from_model: bool) -> str:
    lines = [f"# Implementation Plan: {goal}", "",
             "## Overview",
             f"Plan for: {goal}" + (f" ({context})" if context else "") + ".",
             "Steps are ordered by dependency and grouped into "
             "independently deliverable phases — Phase 1 alone is a "
             "working slice.",
             "(Plan made by the model.)" if from_model else
             "(No model configured — template plan: review it and adjust "
             "the steps before building.)",
             "",
             "## Requirements",
             f"- {goal}",
             "- Each step below is verifiable on its own.",
             "- Nothing is called done until its success criterion passes.",
             "",
             "## Implementation Steps", ""]
    current_phase = None
    n = 0
    for step in steps:
        if step["phase"] != current_phase:
            current_phase = step["phase"]
            lines.append(f"### {current_phase}")
        n += 1
        lines.append(f"{n}. **{step['name']}**")
        lines.append(f"   - Action: {step['action']}")
        if step.get("why"):
            lines.append(f"   - Why: {step['why']}")
        lines.append(f"   - Dependencies: {step['dependencies']}")
        lines.append(f"   - Risk: {step['risk']}")
    lines += ["",
              "## Testing Strategy",
              "- Unit tests: the new logic in each step.",
              "- Integration tests: the full flow end to end.",
              "- Regression: run the full test suite before calling it done.",
              "",
              "## Risks & Mitigations",
              "- **Risk**: a step turns out bigger than planned.",
              "  - Mitigation: split it; ship Phase 1 first, then continue.",
              "- **Risk**: an assumption in the context is wrong.",
              "  - Mitigation: verify the assumption in Phase 1 before building on it.",
              "",
              "## Success Criteria",
              f"- [ ] {goal} works end to end.",
              "- [ ] All tests pass.",
              "- [ ] Errors and empty states return a clear message, never a crash."]
    return "\n".join(lines)


def build_plan(goal: str, context: str = "",
               session_memory=None) -> tuple[str, list[dict], bool]:
    """Return (plan_text, steps, from_model)."""
    steps = _model_steps(goal, context, session_memory)
    from_model = steps is not None
    if not from_model:
        steps = _fallback_steps(goal)
    return _format_plan(goal, context, steps, from_model), steps, from_model


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = str((parameters or {}).get("action") or "").strip().lower()
    goal = str((parameters or {}).get("goal") or "").strip()
    context = str((parameters or {}).get("context") or "").strip()
    if action not in ("plan", "run"):
        return "Planner ke liye action bataiye: plan ya run."
    if not goal:
        return "Kis cheez ka plan banana hai? Goal bataiye — jaise 'website par contact form add karna'."
    try:
        plan_text, steps, _from_model = build_plan(goal, context, session_memory)
    except Exception as exc:
        return f"Sir, plan nahi bana saki: {exc}"
    if action == "plan":
        if player:
            try:
                player.write_log(f"JARVIS: Plan ready — {goal}")
            except Exception:
                pass
        return plan_text
    # run: one tracked task per step, then optionally hand to the team.
    created: list[str] = []
    try:
        store = task_memory.get_store(session_memory)
        for step in steps:
            task = store.add(f"Plan [{goal[:60]}]: {step['name'][:100]}")
            created.append(f"[{task['id']}] {step['name']}")
    except Exception as exc:
        return f"Plan ban gaya, lekin tasks track nahi ho sake: {exc}\n\n{plan_text}"
    lines = [f"Plan ready — {len(steps)} step(s), {len(created)} task(s) tracked:",
             ""]
    lines += [f"  • {c}" for c in created]
    hand = str((parameters or {}).get("hand_to_team") or "").strip().lower()
    if hand in ("yes", "true", "1"):
        team_out = agent_team.run({"action": "run", "request": goal},
                                  player=player, session_memory=session_memory)
        lines += ["", f"Team ko handover: {team_out}"]
    else:
        lines += ["",
                  "Team ko handover nahi kiya — hand_to_team='yes' dein to "
                  "agent_team goal par kaam shuru kar degi."]
    if player:
        try:
            player.write_log(f"JARVIS: Plan run — {goal} ({len(created)} tasks)")
        except Exception:
            pass
    return "\n".join(lines)
