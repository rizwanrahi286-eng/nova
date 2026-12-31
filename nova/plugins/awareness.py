"""Awareness plugin — real context watch (2026-12-21).

Commands: 'awareness on/off/status/check', 'nova kya suggest
karti ho'. Engine: nova.awareness.AwarenessEngine. OFF = privacy
mode, observed context cleared, nothing recorded.
"""
from __future__ import annotations

PLUGIN = {
    "name": "awareness",
    "description": (
        "Awareness: Nova watches work context locally (Nova "
        "messages + active window title only, never screen "
        "content/camera) and suggests help, throttled. OFF = "
        "privacy mode, context cleared. Actions: status | on | "
        "off | check | suggest | clear."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING",
                       "description": "status|on|off|check|suggest|clear",
                       "enum": ["status", "on", "off", "check",
                                "suggest", "clear"]},
            "text": {"type": "STRING", "description": "context text"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Awareness: context watch + khud madad suggest, OFF = privacy.",
}


def _engine(session_memory):
    agent = (session_memory or {}).get("agent")
    engine = getattr(agent, "awareness", None)
    if engine is None:
        from ..awareness import AwarenessEngine
        engine = AwarenessEngine()
        if agent is not None:
            agent.awareness = engine
    return engine


def run(parameters, player=None, session_memory=None) -> str:
    action = (parameters or {}).get("action", "status")
    engine = _engine(session_memory)
    config = (session_memory or {}).get("config")
    if action in ("on", "off"):
        on = action == "on"
        if config is not None:
            try:
                config.set("awareness", "enabled", value=on)
            except Exception:
                pass
        agent = (session_memory or {}).get("agent")
        callback = getattr(agent, "on_awareness_changed", None)
        if callable(callback):
            try:
                callback(on)
            except Exception:
                pass
        return engine.set_enabled(on)
    if action == "clear":
        engine.clear()
        return "Awareness context clear kar diya — memory khaali hai."
    if action == "check":
        if not engine.enabled:
            return engine.status_text()
        text = (parameters or {}).get("text", "")
        sug = (engine.observe("manual", text) if text
               else engine.check_now())
        if sug:
            return "💡 Awareness suggestion: " + sug.text
        return ("Awareness check ho gaya — abhi koi nayi suggestion "
                "nahi. Context: "
                + (engine.snapshot()["last_context"] or "normal"))
    if action == "suggest":
        snap = engine.snapshot()
        if not engine.enabled:
            return engine.status_text()
        if snap["suggestions"]:
            return "💡 " + snap["suggestions"][-1]
        return ("Abhi koi suggestion nahi — aap apna kaam karein, "
                "zaroorat par main khud bataungi.")
    return engine.status_text()
