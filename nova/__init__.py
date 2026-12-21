"""Nova (clean rebuild) — package.

Zero Mark-LVII code. MIT licence. Stdlib only, except:
  * PyQt6  — the GUI shell (nova.gui), optional for headless/CLI use
  * cryptography — Fernet keystore (nova.keystore); a stdlib fallback
    exists when it is not installed, clearly labelled as such.

Layout:
    nova.paths      — where Nova keeps its data (per-user, per-OS)
    nova.config     — non-secret settings (JSON, atomic writes)
    nova.keystore   — encrypted Gemini API key (Fernet; stdlib fallback)
    nova.language   — auto language detect: English / Roman Urdu / Sindhi
    nova.memory_store — per-user SQLite store (profiles, user_memory,
                        daily_runs) — the local mirror of the Supabase
                        schema in nova/supabase/schema.sql
    nova.gemini_client — Gemini text API + minimal Gemini Live (voice)
                        WebSocket client, stdlib only
    nova.voice      — TTS / STT interfaces (Piper/Kokoro optional);
                        voice is open to anyone (no verification)
    nova.tools      — the 29 system tools, re-implemented from behaviour
    nova.plugins    — plugin runner + the 10 plugins (task_memory,
                        agent_team, daily_engine, first_run_greeting,
                        planner, security_reviewer, video_editing,
                        marketing_agent, seo_specialist)
    nova.agent      — the orchestrator: brain + tools + memory + voice,
                        first-run flow, voice<->chat sync
    nova.gui        — the PyQt6 front (N logo header, globe, orb, chat)
    nova.supabase   — P2 prep ONLY: schema SQL, auth + sync code, setup
                        steps. No project is created here.
    nova.core       — the v2 core (memory, tasks, team, daily, brain,
                        cli), vendored verbatim from ~/workspace/nova-v2/
                        nova_v2/ — our own code, written 2026-12-04.
"""

__version__ = "0.12.0"
