"""First-run greeting plugin — "Hello sir, main Nova hoon, main kya kar
sakta hoon?"

The greeting content is the v2 Brain's greet() (nova.core.brain): the
exact first words plus the capabilities list. This plugin is the one
place that text lives — the front shows it, the voice speaks it, and
nothing else in the tree carries its own copy.

THE FIRST-RUN HOOK: the agent's first-run flow (nova.agent.Agent
first_run) speaks THIS greeting (exact words + capabilities) on the
first connect after setup, shows it on the chat board, and marks it
done. The flag lives in the config (config.first_run.greeting_shown),
so it survives restarts and is never shown twice.

Re-pointed for the clean rebuild: the shown flag used to live in the
old Mark-LVII config_manager plugin namespace — now it is a plain
config key, read/written through nova.config.Config.

The plugin action itself ("greet") lets Nova say hello / list what it
can do any time — "what can you do?", "hello" — not only on first run.
"""

from __future__ import annotations

from ..core.brain import Brain

PLUGIN = {
    "name": "first_run_greeting",
    "description": (
        "Greet the user as Nova and say what Nova can do — the first-run "
        "greeting ('Hello sir, main Nova hoon, main kya kar sakta hoon?') "
        "plus the capabilities list. Use this when the user says hello, "
        "asks what Nova can do, or on the first run after setup."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "greet",
                "enum": ["greet"],
            },
        },
        "required": [],
    },
    "tier": "core",
    "brief": "Greet as Nova and list what Nova can do.",
}


def greeting_text() -> str:
    """The exact first-run greeting + capabilities list (v2 Brain)."""
    return Brain().greet()


def first_run_pending(session_memory=None) -> bool:
    """True until the greeting has been shown once. Reads only."""
    config = (session_memory or {}).get("config")
    if config is None:
        return False
    try:
        return not bool(config.get("first_run", "greeting_shown",
                                   default=False))
    except Exception:
        return False


def mark_first_run_done(session_memory=None) -> None:
    """Record that the first-run greeting was shown. Never raises — a
    greeting must not break the startup flow if the config cannot be
    written."""
    config = (session_memory or {}).get("config")
    if config is None:
        return
    try:
        config.set("first_run", "greeting_shown", value=True)
    except Exception as exc:
        print(f"[first_run_greeting] could not save shown flag: {exc}")


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        result = greeting_text()
    except Exception as e:
        return f"Sir, greeting failed: {e}"
    if player:
        try:
            player.show_content("NOVA", result[:4000])
        except Exception:
            pass
        try:
            player.write_log(f"JARVIS: {result.splitlines()[0] if result else ''}")
        except Exception:
            pass
    return result
