# Nova Changelog

## v0.5.0 — 2026-12-14 (Daily Upgrade Day 3)
- **Nova Context Engine — yaad ab har jawab mein kaam karti hai**
  (new `context_engine` plugin, 12th plugin, 41 tools+plugins):
  joins Smart Memory facts (query-relevant first, capped 12) +
  Pulse Top-3 focus + overdue/due counts + local date/time into a
  compact context block injected into EVERY text-model answer and
  EVERY Live voice session (dashboard + call window), with rules:
  use naturally, never recite unasked, never invent beyond context.
  Wake check-in: "Nova check-in" / "din shuru karen" / "aaj ka plan"
  → time-aware greeting (Subah/Shaam bakhair) + ranked focus.
  Empty memory/tasks stated honestly. Research basis: Dec 2026
  proactive agents mainstream (Claude Duet out of preview 10 Dec,
  ChatGPT Dots to Plus, Gemini 4 Live voice). Tests:
  `tests/test_context_engine.py` (7 tests).

## v0.4.0 — 2026-12-13 (Daily Upgrade Day 2)
- **Nova Smart Memory — khud seekhta hai** (new `smart_memory` plugin,
  11th plugin, 40 tools+plugins): learns durable facts from Roman Urdu /
  English conversation (name, city, work, company, likes/dislikes,
  projects, rules, "yaad rakho ke ..."), single-value facts update in
  place, keyword recall, grouped profile ("mere baare mein kya yaad
  hai"), forget on request. Secrets (password/key/token/OTP) refused,
  questions never learned, everything local in
  `memory/smart_memory.json`. Research basis: Dec 2026 persistent
  memory everywhere (Meta Muse memory, ChatGPT Dots, Gemini minis,
  Claude Duet, layered-memory Jarvis agents). Tests:
  `tests/test_smart_memory.py` (6 tests).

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
