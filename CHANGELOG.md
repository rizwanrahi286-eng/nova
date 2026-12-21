# Nova Changelog

## v0.12.0 — 2026-12-21 (Daily Upgrade Day 10)
- **Nova Chain Templates — aik dafa banao, har dafa naye values**
  (new `chain_templates` plugin, 19th plugin, 48 tools+plugins):
  save any Task Chain once as a named template with fill-in
  {variables} and optional {var=default} ("template banao invoice:
  note mein '{message}' likho, calculator par {amount}+{tax}
  karo, phir mail mein note aur jawab bhej do"), run it with fresh
  values in one sentence ("template invoice chalao
  message=Invoice ready hai, amount=100, tax=17"). Missing value =
  Nova asks plainly and runs nothing — never guesses, never
  half-runs. Re-saving a name bumps its version, run count +
  last-run tracked, "aakhri chain ko template banao naam X" saves
  the last chain, portable JSON export/import, secrets refused in
  templates, every change in the audit timeline. A template's
  Send step still pauses for Safety Guard approval and the
  duplicate guard still blocks an identical re-run. Research
  basis (verified live 2026-12-21): reusable saved work went
  mainstream — ChatGPT retired custom GPTs 11 Dec 2026 for
  plugins/skills, Google replacing Gems with skills, Claude
  Projects, Agent Skills open standard — but none has native
  fill-in fields or asks for a missing input; that gap is this
  feature. Tests: `tests/test_chain_templates.py` (8 tests).
  Screenshots: day10-chain-templates.png,
  day10-chain-templates-1366.png.

## v0.11.0 — 2026-12-20 (Daily Upgrade Day 9)
- **Nova Routines — scheduled kaam jo khud chale** (new `routines`
  plugin, 18th plugin, 47 tools+plugins): plain-words schedules in
  English + Roman Urdu ("roz subah 9 baje", "weekdays 8:30",
  "har jumma shaam 7 baje", "daily at 21:00"; no clear time = no
  guess, plain refusal). Three kinds: Pulse check-in, a saved
  Task Chain on the demo desktop, or a reminder. Due engine with
  slot guard (a slot runs at most once, never double), missed
  slots catch up once at next check-in/'routines check' labelled
  as catch-up, run-now test ("routine 1 chalao") without consuming
  today's slot, pause/resume/delete/list with next run, run
  history, every transition in the audit timeline. A chain
  routine's Send step still pauses for Safety Guard approval —
  a schedule never bypasses approval. Honest limit: routines run
  while Nova is running or catch up at next open; no cloud claim.
  Research basis (verified live 2026-12-20): scheduled AI routines
  mainstream Dec 2026 — ChatGPT Tasks (3-15 active by plan),
  Gemini schedules (up to 10), Claude scheduled tasks (hourly/
  daily/weekly/weekdays, run-now), Grok Automations; send/change
  actions pause for approval. Tests: `tests/test_routines.py`
  (8 tests). Screenshots: day9-routines.png, day9-routines-1366.png.

## v0.10.0 — 2026-12-19 (Daily Upgrade Day 8)
- **Nova Task Chains — aik goal, kai apps** (new `task_chains`
  plugin, 17th plugin, 46 tools+plugins): one sentence runs across
  the demo desktop — note likho -> calculator hisaab -> mail mein
  note + jawab bhej do — with data carried between apps
  ({note_text} / {calc_result} resolved from live demo state at run
  time, never guessed). Every step annotated + verified by Computer
  Control; the sensitive Send step pauses the whole chain behind
  Safety Guard approval ('approve karo' resumes the exact remaining
  steps, 'nahi karo' cancels, nothing sent). Checkpoint record
  (id/goal/apps/progress/status) persists locally — 'chain status'
  survives restart, 'chain history' lists past chains, every
  transition in the audit timeline. Duplicate guard: re-running an
  identical completed chain is refused (no double-send) unless the
  user says 'dobara'; a paused chain is never restarted. Draft
  chains (no send) complete without approval. Real desktop still
  untouched — demo pass + Muhammad OK first. Research basis
  (verified live 2026-12-19): Dec 2026 cross-app "agentic
  workspaces" — Gemini agent/minis (9 Dec) coordinating Gmail/
  Drive/Docs, Gartner coworking agents (8 Dec), Claude Duet
  approval-before-send — one goal, steps across apps, durable
  state, approval before consequential actions. Tests:
  `tests/test_task_chains.py` (8 tests); full suite 438 tests
  (1 skip) with 2 stale plugin-count tests corrected to 17/46.
  Screenshots: day8-task-chains.png, day8-task-chains-1366.png.

## v0.9.0 — 2026-12-18 (Daily Upgrade Day 7)
- **Nova Wave Flow — dashboard ke peeche zinda lehren**
  (new `wave_flow` plugin, 16th plugin, 45 tools+plugins;
  Muhammad's 2026-12-17 evening order: his wave-flow reel
  animation — Wave Warp + CC Lens + Radial Fast Blur style —
  inside Nova, navy/cyan, slow, professional, text never cut):
  own clean sine-field + drifting-lens maths (`nova/wave_flow.py`,
  pure + unit-tested) painted as a low-res field scaled smooth
  plus translucent ribbon bands behind the whole dashboard.
  State-reactive like Dec 2026 voice interfaces (verified live
  2026-12-18: living colour field breathes idle, pulses
  listening, swirls thinking, churns speaking; glass-lens voice
  orbs 14 Dec with reduced-motion fallbacks): idle slow/dim,
  listening alive, thinking faster, speaking fastest. Opaque
  Stonic panels stay on top — readability unchanged at 1920 and
  1366. Control: 'wave flow off' / 'lehren band karo' = static
  reduced-motion frame (persisted, GUI updates live),
  'wave flow on' resumes, 'wave flow status' reports;
  NOVA_REDUCED_MOTION=1 also honoured. Tests:
  `tests/test_wave_flow.py` (8 tests) + 201 regression OK.
  Screenshots: day7-wave-flow.png, day7-wave-flow-1366.png.

## v0.8.0 — 2026-12-17 (Daily Upgrade Day 6)
- **Nova Computer Control (demo desktop) + annotations overlay**
  (new `computer_control` plugin, 15th plugin, 44 tools+plugins;
  Muhammad's OpenSkydive order steps 3+4 — ideas only, own clean
  code, zero upstream/Mark-LVII code): Nova operates a virtual
  demo desktop inside the app (Notepad / Calculator / Mail /
  Files / Browser demo apps with real element geometry). Every
  task becomes numbered steps; each target is ANNOTATED first
  (highlight box + numbered callout + cursor marker in the GUI
  overlay), then clicked/typed, then VERIFIED against demo
  state. Sensitive demo steps (Send / Delete) pause the plan
  behind Safety Guard approval — 'approve karo' resumes the
  exact remaining plan, 'nahi karo' cancels, Esc x2 / 'nova
  stop' blocks, mouse takeover pauses the armed session. Every
  step lands in the audit timeline ('nova timeline'). Commands:
  'demo desktop kholo', 'demo par notepad kholo aur ... likho',
  'demo par calculator kholo 25+17', 'demo screen dikhao'.
  Honest layer: the REAL desktop is never touched — it unlocks
  only after demo pass + Muhammad's explicit OK. Research
  basis (verified live 2026-12-17): Dec 14-16 2026 computer-use
  agents (OpenAI Skydive / open OpenSkydive, DeepSeek Computer
  Use, Gemini Agent) converged on live screen + on-screen
  annotations, approval before risky actions, Esc x2 / mouse
  takeover, virtual desktop first. Tests:
  `tests/test_computer_control.py` (8 tests) + 164 regression
  OK. Screenshots: day6-computer-control.png,
  day6-demo-desktop-overlay.png.

## v0.7.0 — 2026-12-16 (Daily Upgrade Day 5)
- **Nova Safety Guard — sensitive kaam pehle aapki approval**
  (new `safety_guard` plugin, 14th plugin, 43 tools+plugins;
  Muhammad's OpenSkydive order 2026-12-15 night — ideas only, own
  clean code, zero upstream/Mark-LVII code): two-tier gate enforced
  in code — safe actions run at once, sensitive actions (send /
  delete / pay / install / shutdown / publish, English + Roman
  Urdu) pause and ask first; approve/reject by voice/chat
  ('approve karo' / 'nahi karo') or the GUI approval modal,
  single-use approval, questions about sensitive words never
  trigger. Esc twice in the GUI (or 'nova stop') = instant stop +
  pending approval cancelled; 'nova resume' restarts. Mouse
  takeover auto-pauses an armed control session (demo desktop
  next). Every decision appended to local audit timeline
  (`memory/audit_log.jsonl`, secrets redacted); 'nova timeline'
  shows it. Also completed Day 4 leftovers: v0.6.0 screenshot,
  ZIP and GitHub release. Research basis: OpenSkydive
  (wr-web/openskydive, Apache-2.0) verified live 2026-12-16 —
  deterministic tier-1 classifier between planner and executor,
  approval before Send/Delete, Esc x2 kill, mouse-touch pause,
  live timeline, virtual demo desktop first. Tests:
  `tests/test_safety_guard.py` (8 tests) + 129 regression OK.
  Screenshots: day4-wake-word.png, day5-safety-guard.png,
  day5-approval-modal.png.

## v0.6.0 — 2026-12-15 (Daily Upgrade Day 4)
- **Nova Wake Word + Quiet Mode — 'Hey Nova' keh kar bulayein**
  (new `wake_word` plugin, 13th plugin, 42 tools+plugins):
  start-anchored wake phrases ('Hey Nova', 'Nova suno', 'Nova, ...')
  wake Nova and run the rest of the command in one breath; bare
  'Hey Nova' answers 'Ji, sun raha hoon' + Context Engine check-in.
  False-positive guard: 'nova' mid-sentence or as subject never
  triggers, and 'Nova check-in' still works. Quiet Mode (OFF by
  default, always-listening untouched): 'quiet mode on' → voice
  replies only after a wake phrase, typed chat always works,
  'Hey Nova quiet mode off' restores. Wake count/last-wake logged
  locally; 'wake word status' reports honestly. Honest layer:
  phrase detection on the speech transcript, not a DSP hotword.
  Research basis: Gemini agent 14 Dec 2026 (quiet unless worth the
  nudge, morning rundown, approval for important actions) +
  Home Assistant 2026.12 two-step wake word (false wake-ups die,
  command in one sentence). Tests: `tests/test_wake_word.py`
  (6 tests).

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
