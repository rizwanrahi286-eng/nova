# Nova Changelog

## v0.3.0 — 2026-12-12 (Daily Upgrade Day 1)
- **Nova Pulse — proactive check-in** (new `proactive_pulse` plugin,
  10th plugin): scans open/overdue/due-today tasks, transparent
  priority scoring, Top-3 focus list, activity feed
  (`memory/activity.jsonl`), alert snooze. Voice/text: "Nova pulse",
  "aaj focus kya hai", "activity feed". Research basis: Dec 2026
  proactive assistants (Gemini Tasks, ChatGPT Dots, Claude Duet).
- Capabilities message lists Nova Pulse. Tests:
  `tests/test_proactive_pulse.py` (6 tests).

## v0.2.0-p1 — 2026-12-05
- P1 clean rebuild: 29 tools + 9 plugins, Stonic-parity front,
  sign-up-first auth, Gemini Live voice, calibration wizard.
