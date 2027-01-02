"""Nova — plugin runner.

The plugin contract is a generic interface idea (one file, a PLUGIN
dict, a run() function). The runner is our own code.

    PLUGIN = {"name": ..., "description": ..., "parameters": {...},
              "tier": "core" | "extra", "brief": "..."}
    def run(parameters: dict, player=None, session_memory=None) -> str

`run()` must return a short string, never raise, and return within a
few seconds (slow work goes on a thread and reports through `player`).
`player` is any object with write_log / show_content / request_say
methods — or None (tests, CLI). `session_memory` is a dict the agent
passes in; plugins read shared pieces from it:

    session_memory["paths"]   NovaPaths
    session_memory["config"]  Config
    session_memory["model"]   callable(prompt) -> str | None (Gemini text,
                              or None when no key is configured)
    session_memory["model_json"] callable(prompt) -> dict | None
    session_memory["agent"]   the Agent, when run inside it

Plugins are discovered from this package (task_memory, agent_team,
daily_engine, first_run_greeting, planner, security_reviewer,
video_editing, marketing_agent, seo_specialist, proactive_pulse, smart_memory, context_engine, wake_word, safety_guard, computer_control, wave_flow, task_chains, routines, chain_templates, event_triggers, memory_profile,
template_automations, run_report, keyword_watch, agent_inbox, routine_suggestions, front_activation, evidence_guard, morning_rundown, persona_hub, trace_view, proactive_gate, home_dashboard, hotword_dsp). Nothing is registered
by hand — a new file in this package with a PLUGIN dict is picked up.
"""

from __future__ import annotations

import importlib
import pkgutil

from . import (agent_team, awareness, computer_control, context_engine, daily_engine, first_run_greeting,
               marketing_agent, planner, proactive_pulse, security_reviewer,
               safety_guard, seo_specialist, smart_memory,
               task_memory, video_editing, wake_word, wave_flow, task_chains, routines,
               chain_templates, event_triggers, memory_profile, template_automations,
               run_report, keyword_watch, agent_inbox, routine_suggestions, front_activation, evidence_guard, morning_rundown, persona_hub, trace_view, proactive_gate, home_dashboard, hotword_dsp)

_BUILTINS = (task_memory, agent_team, awareness, computer_control, daily_engine, first_run_greeting,
             planner, security_reviewer, video_editing, marketing_agent,
             seo_specialist, proactive_pulse, smart_memory, context_engine,
             wake_word, safety_guard, wave_flow, task_chains, routines, chain_templates, event_triggers, memory_profile, template_automations,
               run_report, keyword_watch, agent_inbox, routine_suggestions, front_activation, evidence_guard, morning_rundown, persona_hub, trace_view, proactive_gate, home_dashboard, hotword_dsp)

__all__ = ["PluginRunner", "BUILTIN_NAMES"]

BUILTIN_NAMES = tuple(m.PLUGIN["name"] for m in _BUILTINS)


class PluginRunner:
    """Discovers, lists and runs plugins."""

    def __init__(self, extra_modules=None):
        self._plugins: dict[str, object] = {}
        for module in list(_BUILTINS) + list(extra_modules or []):
            self._register_module(module)

    def _register_module(self, module) -> None:
        plugin = getattr(module, "PLUGIN", None)
        run = getattr(module, "run", None)
        if not isinstance(plugin, dict) or not plugin.get("name"):
            return
        if not callable(run):
            return
        self._plugins[plugin["name"]] = module

    def discover_package(self, package_name: str = __package__) -> None:
        """Import every module in a package and register the ones with a
        PLUGIN dict. (For third-party plugin folders, later.)"""
        package = importlib.import_module(package_name)
        for info in pkgutil.iter_modules(package.__path__):
            if info.name.startswith("_"):
                continue
            try:
                module = importlib.import_module(f"{package_name}.{info.name}")
            except Exception as exc:
                print(f"[Plugins] Could not load {info.name}: {exc}")
                continue
            self._register_module(module)

    def names(self) -> list[str]:
        return sorted(self._plugins)

    def declarations(self) -> list[dict]:
        return [{"name": m.PLUGIN["name"],
                 "description": m.PLUGIN.get("description", ""),
                 "parameters": m.PLUGIN.get("parameters", {})}
                for m in self._plugins.values()]

    def get(self, name: str):
        return self._plugins.get(name)

    def run(self, name: str, parameters: dict | None = None, player=None,
            session_memory: dict | None = None) -> str:
        module = self._plugins.get(name)
        if module is None:
            return f"No plugin named '{name}'."
        try:
            return module.run(parameters or {}, player=player,
                              session_memory=session_memory)
        except Exception as exc:
            return f"Plugin '{name}' failed: {exc}"
