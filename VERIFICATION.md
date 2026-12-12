# Nova P1 — STONIC FRONT + FULL PARITY + OPEN VOICE (2026-12-06 — v4 2026-12-07, 250/250 tests)

Muhammad's orders, all in ONE build (one ZIP, no separate builds):
1. Stonic front rebuild ("is tarah ka ho complete") — layout matches
   the Stonic screenshot; Inter everywhere; original smoky figure.
2. Stonic feature parity (stonicai.com main + /cloud + /download):
   Character picker, male/female voice, real Memory list, real
   Skills (38), push-to-talk key + hands-free, Your World 3 picks,
   Nova Remote / Call screen, Visual Hub, Floating + Awareness,
   engine key path + usage/limits in Settings. Nova is FREE — no
   pricing/payment UI anywhere; no Stonic marketing claims, images
   or assets copied.
3. Owner-voice REMOVAL — the old verification feature is GONE
   entirely (his order supersedes the earlier "preserve the gate"
   instruction): nova/voiceprint.py deleted; VoiceGate, the config
   key, the Settings toggle, the agent check, the GUI state and all
   its tests removed. Verified by grep: zero `voiceprint` /
   `owner-only` / `owner_voice` / `VoiceGate` references in any .py
   or .md file except one negative test asserting the module does
   not exist (`find_spec("nova.voiceprint") is None`). Voice now
   listens to anyone.
4. Stonic A-Z layers: Listening (natural speech, no syntax), Character
   (personality really changes the model + Live tone), Helping hands
   (38 tools; critical actions ask first / fail closed), Experience
   face (listening/thinking/speaking states + figure). Data rule:
   files/memory stay on this PC; Awareness and Camera are separate
   OFF switches in Settings. NOTES has the agent team (visible +
   working), tasks and real reminders. Time + weather line in Your
   World. Greeting + +2s Roman Urdu capabilities kept.

## Unit tests — 217/217 pass

`QT_QPA_PLATFORM=offscreen LD_LIBRARY_PATH=/tmp/qtlibs2
<venv>/bin/python -m unittest discover -s tests` (venv: Python
3.12.3, PyQt6 6.12, Pillow 13, cryptography 51). Note on the VM:
system libEGL.so.1 is missing, so Qt needs
`LD_LIBRARY_PATH=/tmp/qtlibs2` (libEGL.so.1 + libGLESv2.so.2 live
there); without it `import PyQt6.QtWidgets` fails. That is a VM
quirk, not a Nova bug — on Muhammad's Windows laptop Qt ships its
own libs.

- Previous 174 + 19 new Stonic-front tests (`test_stonic_front.py`)
  + 24 new parity tests (`test_stonic_parity.py`) = 217. The old
  voice-gate tests were replaced by open-voice tests (module absent,
  agent has no gate, any utterance handled).
- `tests/qt_boot_test.py` — PASS (auth gate, sign-up validation,
  exact log-in errors, real reset email via local SMTP, dashboard
  checks, RMS envelope, greeting + capabilities in chat, all four
  overlays, character/settings/call/NOTES screens).

## Qt offscreen screenshots — viewed, in ~/workspace/nova-v2/verify-stonic-front/

- front-idle.png / front-speaking.png — 3 panels, dotted globe,
  rail + coloured connector lines, smoky figure (glow + bars up
  while speaking), status pill, TERMINATE + PUSH-TO-TALK, Visual
  Hub (4 suggestions, all fitting), voice board with greeting.
- front-notes.png — NOTES: agent team roles + last run, tasks &
  reminders, add-reminder row, report counts.
- character-picker.png — personality picker + current tone.
- settings.png / settings-voice.png / settings-engine.png —
  voice gender + Live voice picks, PTT key, hands-free, wake
  phrase, ENGINE (FREE, key status, free-tier limits), DATA rule,
  email server. Settings scrolls; rows never overlap.
- auth-signup.png / auth-login.png / auth-apikey.png — Inter,
  52px fields, placeholders full, hint inside the card.

Fixes found BY the screenshots (not hidden): pick cards built as
QPushButton clipped their own text (a button's sizeHint ignores
child layouts) — rebuilt as clickable QFrames; the centre column
squeezed the hub/rail at 1280px — rail 196→170, panels 300/380→
280/340, figure 340→280; the status pill was squeezed out of the
figure panel — figure min-height lowered; ConnectorStrip used
mapTo() between siblings, which Qt rejects ("parent must be in
parent hierarchy") — now mapToGlobal + mapFromGlobal (warnings
gone). Pick summaries are real Bing titles + snippets; when the
fetch is slow the cards render empty until it lands (seen in one
early grab, fixed by the QFrame rebuild + waiting for the signal).

## Honest gaps (not faked in the UI)

- Wake word: the toggle + phrase ("hey nova") are stored in
  Settings, but always-on wake detection is NOT built — it needs a
  trained keyword spotter + continuous mic; push-to-talk is the
  working trigger. The README says so plainly.
- Push-to-talk key works while the Nova window is focused; a true
  global hotkey (works from any app) needs a platform hook and is
  not claimed.
- Nova Remote / Call is an IN-APP voice call, not a phone call: it
  never dials a phone number (stated on the call screen). Full
  two-way Live conversation needs the free Gemini key; without a
  key it is local mode (real mic waveform + typed-to-spoken).
- Hindi (Devanagari) voice is not wired into Nova's TTS yet —
  Kokoro Hindi voices exist in the video tools only. Spoken: English
  (Kokoro af_heart), Roman Urdu/Urdu (Piper fasih/aegis). Text
  understood: English, Roman Urdu, Sindhi (auto-detect).
- Your World picks come from live web research (Bing titles +
  snippets); the "from your memories" half is the daily brief line
  (due jobs + last run), not a memory-derived pick card yet.
- Live weather is Open-Meteo (free, no key); picks are Bing HTML
  (free, no key) with a web_search fallback. No usage numbers from
  Google are shown because Google exposes no free quota endpoint —
  the Settings text says the free tier has daily limits instead of
  inventing a meter.

---

# Nova P1 — verification report (2026-12-05, auth fix 2026-12-06, RESET 2026-12-06 — 174/174 tests)

What was verified on this Linux VM, with real numbers. Everything
below was actually run — nothing is claimed from reading code alone.

## Unit tests — 137/137 pass

`python -m unittest discover -s tests` (venv: Python 3.12.3, PyQt6
6.12, Pillow 13, cryptography 51) — 120/120 before this fix, plus
17 new tests (2026-12-06, see below):

- `tests/test_nova_v2_core.py` — the vendored v2 core suite: **29/29
  pass** (same suite as before the move).
- `tests/test_nova_clean.py` — **41 new tests, all pass**, covering:
  keystore (Fernet round-trip, tamper detection, legacy plaintext
  migration, ChaCha20 RFC 8439 vector verified against the
  `cryptography` package, stdlib fallback round-trip), language
  detection (EN / Roman Urdu / Sindhi script), tools (registry count
  29 + 9 plugins = 38, file create/read/list, delete fail-closed
  without confirmation, organizer + undo, bulk-rename preview,
  cleanup dry-run, notes, memory secret refusal, reminder,
  system_info, shutdown fail-closed), open voice (the old voice
  gate was removed 2026-12-06 — see the removal section at the top),
  Gemini client (WebSocket frame build/parse incl. extended lengths,
  setup message shape, Live message handling incl. audio + transcript
  + turnComplete), plugins (task add/open/summary, team plan with
  no-model fallback, daily morning brief + run_due + status,
  first-run flag), SQLite memory store (profile, remember/search/
  forget, secret refusal, run log), agent (greet without model,
  remember + task, honest no-model reply, first-run sequence incl.
  the 2s-later capabilities message, voice gate blocking a non-owner,
  report data, daily jobs).
- `tests/test_auth_front.py` — **34 tests, all pass**, covering:
  sign-up validation (all fields required, Country included, valid
  email, password ≥ 8 chars); first-run order (a missing, corrupt
  or incomplete `account.json` is NOT an account — the app must
  open on sign-up, never log-in); account create/verify (correct
  password passes, wrong password and wrong email fail, password
  never stored in plaintext); exact log-in errors ("Incorrect
  email" / "Incorrect password" / "Email and password incorrect");
  reset flow against a **real local SMTP server** (a message is
  actually delivered to the registered address with a 6-digit code
  in it; the code is NEVER returned to the caller; wrong code
  rejected; correct code from the delivered email + new password
  works and the old password then fails; code single-use; expired
  code rejected; short new password rejected); reset with no sender
  configured (setup-required, nothing sent, no live code left);
  reset with a failing SMTP server (real error reported, nothing
  claimed sent, no live code left); Supabase path via a fake client
  (sign-up / log-in / reset go through Supabase when configured; a
  rejected cloud sign-in never opens the app; an unreachable cloud
  falls back to local log-in); API key encrypted storage (stored
  file never contains the plaintext key, `load_key()` round-trips);
  SMTP app password encrypted storage.

Two bugs were found BY the tests and fixed (not hidden):
1. Keystore double-decoded the Fernet token (base64-decoding a token
   that is already base64 text) — fixed in `nova/keystore.py`.
2. ChaCha20 test expectation was a mis-remembered RFC value — the
   implementation was verified byte-identical against the
   `cryptography` package's ChaCha20 and the test was corrected.

## Auth fix (2026-12-06) — two real mistakes, owned and fixed

Muhammad tested the 2026-12-05 build and found two real mistakes:
1. **First run showed the log-in form first.** Root cause:
   `AccountStore.exists()` returned True for ANY existing
   `account.json` — including a corrupt or incomplete file — so a
   first run could land on log-in with no account to log into.
   Fixed: `exists()` is True only for a complete, valid account
   (email + password hash + salt). A missing, corrupt or incomplete
   file now opens on the **sign-up form only**. Sign-up fields are
   now, in order: First Name, Last Name, **Country**, About, Email,
   Password.
2. **Password reset was a dummy.** With no email server set up, the
   reset code was shown on screen — he entered his email, pressed
   the button, and no email ever arrived. That was wrong. Fixed:
   **no code is ever shown on screen and no code is ever returned
   to the caller.** Reset now sends a REAL email, in priority order:
   (a) Supabase Auth (when supabase.url + supabase.anon_key are in
   config.json) sends the real reset email, and sign-up / log-in go
   through Supabase too, so the reset works against the same
   account; (b) SMTP (sender Gmail + Google App Password, set up in
   Settings or from the reset screen itself, with step-by-step App
   Password guidance and a "send me a test email" check) sends a
   real 6-digit code to the registered email — "sent" is shown ONLY
   after the SMTP send actually succeeds, a failure shows the real
   error; (c) neither configured — the screen says plainly that no
   email can be sent yet and points at Settings. Nothing is
   generated, nothing is sent, nothing is pretended.
   Log-in errors are now exact: "Incorrect email" (email not
   registered), "Incorrect password" (email right, password wrong),
   "Email and password incorrect" (both wrong). Wrong credentials
   never open the app.
   Proof: the new tests above, plus the Qt boot test below, which
   delivers a real reset email to a local test SMTP server and reads
   the code out of the delivered email — never from the app.

## CLI smoke tests — pass

- `python run.py greet` — greeting + Roman Urdu capabilities message.
- `python run.py daily` — morning_brief OK + daily_tasks OK, logged.
- `python -m nova.core.cli demo` — full core demo end-to-end.
- Stdlib fallback keystore (system Python, no `cryptography`):
  mechanism `chacha20-hmac`, round-trip OK.

## Live network checks — pass (real data)

- `weather_report` (Open-Meteo, no key): Umerkot 20.2°C, cloudy,
  63% humidity, 10.8 km/h wind — live, 2026-12-05.
- `web_search` (Bing HTML first): real results returned. (DuckDuckGo
  HTML returned a challenge page from this VM — fixed by adding the
  Bing-first path with a DDG fallback.)

## Front reset + auth flow (2026-12-05 evening)

The front was reset to the original Stonic-like layout and the
first-run flow is now a full local auth window — no feature was
removed (still 29 tools + 9 plugins = 38).

- **Auth window first, dashboard never visible before auth.**
  `MainWindow(agent)` without `authenticated=True` raises
  `RuntimeError`. `run_gui()` opens `AuthWindow` only; the dashboard
  is created in the `auth.done` slot. The old `LoginOverlay` is kept
  only as a legacy class and is no longer used.
- **Auth order:** first run → **Sign-up ONLY** (First Name, Last
  Name, Country, About, Email, Password; all required, valid email,
  password ≥ 8 chars; scrypt hash in `account.json`, never
  plaintext; no log-in form exists before an account does) →
  **Log in** (Email + Password only, checked exactly; the error is
  exact — "Incorrect email" / "Incorrect password" /
  "Email and password incorrect" — wrong credentials never open the
  app) → **API key** (Gemini key, encrypted in the existing
  keystore, Fernet preferred / stdlib fallback). Later runs: Log in
  straight away; the API step is skipped when a key is already
  stored. Closing the auth window quits the app; Escape never
  bypasses auth; Enter submits; password fields have show/hide.
- **Password reset — a real email, never a dummy:** "Forgot
  password?" asks for the registered email; a wrong email errors
  and nothing is sent. A matching email gets a REAL email:
  Supabase Auth sends a reset link when Supabase is configured
  (sign-up / log-in go through Supabase too); otherwise SMTP sends
  a real 6-digit code (15-minute expiry, single-use) to the
  registered address — the sender Gmail + Google App Password is
  set up in Settings or from the reset screen itself (step-by-step
  guidance + a test-email check, App Password stored encrypted).
  "Sent" is shown ONLY after the send actually succeeds; a failure
  shows the real error. With neither set up, the screen says
  plainly that no email can be sent yet and points at Settings.
  **No code is ever shown on screen.** The old password is never
  shown or stored.
- **Front (Stonic-like):** header (N logo, LISTENING / FLOATING /
  AWARENESS / FULLSCREEN), left NOVA WORLD panel (date, rotating
  Earth globe with research dots, 3 real headline cards, REFRESH
  HEADLINES), centre column with a **vertical side rail** (MEMORY /
  SKILLS / REPORT / SETTING — CHARACTER removed, REPORT in its
  place), avatar card with **border-radius 24px**, and **TERMINATE +
  PUSH-TO-TALK below the card**, full width. Right: CONVERSATION
  panel (Nova left, user right, voice↔chat sync tags, centred send
  arrow). Colours: agency palette only (navy `#0B1E30`, cyan
  `#00C8F0`, off-white `#FAF8F4`).
- **Avatar speaks for real:** the person in the orb (head +
  shoulders, blinking eyes, gentle head bob) opens/closes its mouth
  from the **real audio level** — 16-bit RMS per 100 ms chunk from
  the TTS envelope and from Live audio chunks — idle = mouth closed
  + slow breathing. No random motion while speaking.
- **SMTP settings** live in the SETTING overlay ("EMAIL SERVER —
  PASSWORD RESET"): enabled checkbox, server / port / username /
  app-password fields, save button — plus the same sender setup on
  the reset screen itself ("Set up the sender email"), with
  step-by-step Google App Password guidance and a test-email button
  that sends a real test email to the sender address.

One real bug was found BY the boot-test screenshots and fixed (not
hidden): the auth cards overlapped — the old step's widgets stayed
painted over the new card. Cause: `_clear_card()` used
`deleteLater()`, which only fires inside a running event loop.
Fixed by deleting the old card widgets synchronously
(`PyQt6.sip.delete`) in `nova/gui/auth_window.py` (and the same
pattern in the legacy `LoginOverlay` in `overlays.py`). The
screenshots below are the re-run after the fix — all four cards
clean.

## Qt offscreen boot — PASS

`QT_QPA_PLATFORM=offscreen` with the venv PyQt6, script
`tests/qt_boot_test.py` (now kept in the repo, it drives the real
`AuthWindow`):

- Auth gate: `MainWindow(agent)` without auth raises RuntimeError.
- Sign-up is the first screen (field order First, Last, Country,
  About, Email, Password — checked from the card itself; no log-in
  form exists on a first run); sign-up validation rejects a short
  password and a missing country; valid sign-up reaches the log-in
  step; exact log-in errors are shown ("Email and password
  incorrect", "Incorrect email", "Incorrect password") and the app
  does not open on any of them; reset flow: unknown email errors,
  known email with NO sender stays on the reset step with the plain
  setup-required message and sends nothing; the sender is then set
  up from the reset screen and a real test email is delivered to a
  local test SMTP server; the reset email is then REALLY delivered
  to the registered address and the code is read out of the
  delivered email (never from the app) — wrong code fails, correct
  code + new password resets and the old password stops working.
- API step: a key is saved encrypted, then the dashboard is created
  and shown — no dashboard existed before this point.
- Greeting appears in the chat ("speaking — typed as spoken"),
  capabilities message appears 2 s later ("typed · not spoken").
- MEMORY / SKILLS / REPORT / SETTING overlays all construct
  (660×580); SETTING includes the SMTP section.
- Globe pre-rendered 36 frames from the real NASA texture; orb
  follows real RMS levels (silence → 0.0, loud PCM → > 0.3).
- Screenshots (viewed): `/tmp/nova-qt-boot-1-signup.png`,
  `/tmp/nova-qt-boot-2-login.png`, `/tmp/nova-qt-boot-3-apikey.png`,
  `/tmp/nova-qt-boot-4-front.png` — auth cards clean and
  professional, front as specified (globe + real headlines, vertical
  rail, avatar person in the orb, TERMINATE + PUSH-TO-TALK below the
  card, chat board with greeting).
- VM note: this VM no longer has a system `libEGL.so.1` (lost in a
  VM replacement), so the boot test ran with a tiny stub
  `libEGL.so.1` (`/tmp/egl-stub`, exports the EGL symbols Qt links
  against; the front renders with the software rasterizer and no GL
  context is ever created). The stub is test-only — it is NOT in
  the ZIP and is NOT needed on a normal Windows/Linux desktop,
  which ships EGL via Mesa.

## py_compile — clean

All 40+ Python files compile (`python -m py_compile`).

## NOT verified here (needs his laptop / accounts)

- **Real Gemini Live voice session** — no Gemini key on this VM, no
  mic. The WebSocket client, framing, setup message and message
  handling are unit-tested; the live loop is not.
- **Real Gemini text calls** — no key; the text client is written but
  untested against the live API.
- **Windows behaviour** — open_app/close, startup registry, Task
  Scheduler reminders, Recycle Bin, PowerShell paths, run.bat: code
  is written and dry-run tested where possible, but nothing ran on
  Windows.
- **Mic/speaker** — no audio device on the VM; MicSource/SpeakerSink
  need sounddevice or PyAudio + a real mic.
- **TTS voices** — Piper/Kokoro binaries are not installed here; the
  engine detection + fallback (text shown, not spoken) is tested by
  absence.
- **Supabase** — no project exists (P2 prep only: schema + code +
  steps written, nothing applied). The 4 sync bugs found in the
  2026-12-05 review are FIXED (2026-12-05, `tests/test_supabase_sync.py`,
  7 tests): upserts send `Prefer: resolution=merge-duplicates`
  (no more 409s); expired JWTs refresh via the stored refresh token
  (60s leeway) instead of dying after ~1h; the watermark is UTC, so
  no 5h of rows are missed on PKT; newer-wins is real — pull applies
  a server row only when it is newer than the local copy (server
  timestamp preserved), push sends only rows changed since the
  watermark, conflicts are reported, not silently overwritten.
  Re-test against a real Supabase project is still required before
  P2 goes live.
- **Mac** — nothing tested; signing decision ($99/year) still pending.
- **Chat auto-scroll to the newest bubble** — the deferred scroll is
  implemented but the offscreen screenshot still showed the greeting
  at top; cosmetic, needs a real-window check.

## Known minor issues (in the code, not hidden)

- `computer_settings` volume-set on Windows is media-keys only (see
  TOOLS.md).
- `browser_control` full Playwright session wiring is deferred to the
  Windows test pass (P3).
- The `run.py daily` smoke run wrote real daily state to the VM's
  `~/.local/share/nova/` (the app's real data dir) — harmless, and it
  proves the default paths work.

## RESET (2026-12-06, Muhammad's order — "pehle jaisa karo")

His complaint: voice bahut zyada change kar di, kaam/features bilkul
change kar diye — RESET karo, pehle jaisa normal karo; font Stonic
jaisa; voiceover pehle wali; features wo hi jo us ne bataye thay; sirf
aik farq — person/avatar ki jagah ChatGPT-jaisa animation.

### What "pehle" was (checked first, from redesign-v2.html + config)
- **Font:** Sora (display/UI) + JetBrains Mono (HUD/mono). The main
  window already used Sora; only the auth screens had been switched
  to Space Grotesk + Inter by the 2026-12-06 redesign.
- **Voice:** Piper ur_PK-fasih-medium (Roman Urdu) + Kokoro af_heart
  (English), speed 1.0x, Gemini Live voice "Aoede" — config defaults,
  unchanged since P1.
- **Orb:** the original reference ALREADY had a ChatGPT-voice-style
  orb (rings, halo, glowing core with 5 waveform bars, orbiting dot,
  NO person). The person was added later by the 2026-12-05 front
  reset (head/shoulders/eyes/mouth in `VoiceOrb.paintEvent`).

### What had wrongly changed, and what was reverted
- **Font:** `nova/gui/theme.py` — `auth_display_font` /
  `auth_body_font` return Sora again (Space Grotesk/Inter files stay
  bundled but unused). Test asserts Sora, and that no
  `QFont("Space Grotesk"` / `QFont("Inter"` remains in theme.py.
- **Voice — a REAL bug found, not a preference:** `MainWindow` built
  `TTSEngine()` with `piper_model=None`, so Piper could NEVER speak
  (`speak()` requires `self.piper_model`) and spoken replies were
  silently text-only on his laptop — very likely the "voice changed"
  he heard. Fixed: `nova/voice.py` `find_piper_model()` searches env
  `NOVA_PIPER_MODEL`, app `voices/`, `~/piper/voices`,
  `~/.local/share/nova/voices`, `%LOCALAPPDATA%/Nova/voices`,
  `%APPDATA%/Nova/voices` for `ur_PK-fasih-medium.onnx`;
  `TTSEngine` takes `speed` (clamped 0.5–2.0, Piper `--length-scale`
  = 1/speed when ≠ 1.0) and `voice_choice` ("auto" | "piper_fasih" |
  "kokoro_heart"); `window.py` builds it with the found model +
  kokoro "af_heart" + config speed/choice; `_on_say` respects
  `voice.enabled`. Settings shows a voice-status line
  (`describe_voice()` + speed + where to put the Piper model) so a
  missing voice is visible instead of silently text-only.
- **Person removed:** `nova/gui/widgets.py` — the person drawing is
  gone entirely. The orb is now the ChatGPT-style animation from the
  original reference: 5 waveform bars (profile 0.55/0.8/1.0/0.8/0.55)
  driven DETERMINISTICALLY by real audio level (no `random` — same
  state + level + tick count gives the same bars); idle = calm
  breathing bars, listening = slow pulse, thinking = low slow bars,
  speaking = bars follow level; rings + halo breathing + orbit dot
  kept. `_bars` is now 5 long (was 12).
- **Features:** nothing removed. 29 tools + 9 plugins = 38, agent
  team, daily jobs, globe + research dots, rail
  MEMORY/SKILLS/REPORT/SETTING, TERMINATE + PUSH-TO-TALK,
  conversation board, greeting + +2s Roman Urdu capabilities,
  voice↔chat sync, auto language, auth
  sign-up-first + exact errors + real-email-only reset — all verified
  present (test asserts 29 + 9).

### Two rendering defects found by the reset screenshots, fixed
- **Auth footer hint clipped:** "Your account and key stay on this
  device only." sat below the card in the root layout and was cut at
  the bottom edge of a short window. Moved INSIDE the card, below
  the scroll area (`nova/gui/auth_window.py`); regression test
  asserts the hint is a child of the card and inside its rect.
- **Settings overlay squeezed:** Settings content (~40 rows) exceeded
  the fixed 580px dialog with no scroll — headings painted over
  checkboxes and the bottom key row was cut off. The overlay body is
  now a `QScrollArea` (`nova/gui/overlays.py`, all four overlays
  share it); regression test asserts a scroll area exists and no body
  row is squeezed below its minimum height.

### Tests — 174/174 pass (was 160/160)
- New: `tests/test_nova_reset.py` (14 tests) — orb 5 bars centre
  tallest while speaking, bars follow real level, bars deterministic,
  idle bars almost still, no person in `widgets.py` source, auth
  fonts are Sora, no Space Grotesk/Inter in theme.py, speed defaults
  1.0 and clamps 0.5–2.0, voice choice defaults auto + af_heart,
  `find_piper_model` returns Path-or-None, no-engine means text-only
  without crashing, 29 tools + 9 plugins intact, auth hint inside
  card, Settings rows not squeezed.
- Qt offscreen boot test: PASS (signup-first, field order, exact
  login errors, real-email reset via local SMTP server, dashboard
  with globe/orb/rail/buttons, orb level follows real RMS).
- Screenshots viewed in `~/workspace/nova-v2/verify-reset/`:
  01-signup-sora (Sora, placeholders full, hint fully visible inside
  card), 02-login-sora, 03-apikey-sora, 04-front-idle-orb,
  05-front-speaking-orb (tall bars, centre tallest, no person),
  06-front-listening-orb, 07-settings-voice (clean rows, scrollbar).

### libEGL note (VM only)
The VM lost `libEGL.so.1` (Blender apt install was wiped by a VM
replacement) and `apt-get update` was too slow to finish here, so the
Qt runs used the Playwright Chromium ANGLE libraries:
`LD_LIBRARY_PATH=/tmp/qtlibs2` (symlinks `libEGL.so.1` +
`libGLESv2.so.2` to the Playwright chromium-1148 copies). This is a
VM-only workaround — the app itself needs nothing extra on Windows.

---

# v2 — STONIC FRONT, PIXEL-LEVEL REBUILD (2026-12-06 — 234/234 tests)

Muhammad compared Nova side-by-side with Stonic on his laptop and said
"nahi same nahi he" — this rebuild closes the 10 gaps, unifies the style
everywhere, and rebuilds the hero figure as the faceless holographic
bust from the new brief. All v2 screenshots were VIEWED and compared
against the Stonic target before delivery
(`~/workspace/nova-v2/verify-stonic-front/front-v2-*.png`,
`auth-v2-*.png`, `character-v2-picker.png`).

## The 10 fixes
1. **Globe** — `nova/gui/landmask.py` (NEW): REAL land data derived from
   the bundled Blue Marble texture (49×120 lat/lon grid, 1530 land cells
   of 5880, 26.0%); 19/20 spot checks pass (only Iceland, one 3° cell,
   misses). `DottedGlobeWidget` draws dense land dots (front bright,
   limb faint) + sparse ocean dots, rotation 0.8°/100ms (~8°/s),
   blinking research dots. Africa/Europe/Asia are readable.
2. **Centre figure** — `EtherealFigure` rewritten: FACELESS glowing
   holographic bust (blank pale ice-blue/cyan oval — NO eyes, nose,
   mouth, ears, skin, arms, hands; a source test asserts the words
   never appear in the figure code). "Hair" = 9 long translucent
   teal/cyan S-wave ribbons flowing left/down + 3 short right ribbons,
   hood = 3 thin arcs over the crown only (both-side arcs read as a
   doorway), shoulders dissolve into veil ribbons, faint grid behind,
   48 golden-angle twinkling particles. Pose NEVER changes (no scale/
   bob/head-turn/blink/mouth): only ribbon shimmer (alpha breathes
   with sin(phase+k)), edge ripple (bezier control points sway),
   halo glow pulse, particle twinkle. Speaking = REAL audio RMS per
   100 ms drives `_glow` (0.60+0.35·level) and `_wisp_amp`
   (0.35+0.65·level) — ribbons brighten, glow strengthens; idle =
   calm breathing shimmer. Deterministic (no `random`); drawn in a
   340×340 reference space, centred/scaled to fit, never cropped.
3. **Your World cards** — no clipping: `_show_picks` now activates the
   layout chain synchronously (`headline_box.activate()` +
   `adjustSize()`) so word-wrapped cards render full height on the
   first paint; `FALLBACK_PICKS` (3 evergreen) on any fetch failure —
   error text NEVER in a card (console/log only); REFRESH retries.
4. **Top bar** — NOVA logo + version + Feedback/Support/Explore
   (NO Manage Billing — Nova is free); right: Floating + Awareness
   toggle (●/○) + avatar. Call button REMOVED from the top bar; the
   call opens from the small ☎ entry in VOICE/NOTES.
5. **Terminate + PTT** — the big bar is GONE: small status pill under
   the centre panel + small ✕ Terminate text button + small ● PTT
   pill (28px) + key hint. PTT function intact.
6. **Visual Hub** — 3 stacked isometric layers (top: 4 real 3D boxes,
   middle: line chart + 2 panels, bottom: dotted grid), cyan
   wireframe, QPainter.
7. **Right panel** — robot icon centre, SYSTEM READY, Roman Urdu intro
   WITHOUT a box, chat board, input at the very bottom; MIC ACTIVE/
   INTERRUPT = small subtle row above the input.
8. **Panels/corners** — `ChamferPanel` (NEW): panels paint their own
   8-point chamfered polygon, 1px border, transparent stylesheet so
   nothing cascades onto children (the old unscoped stylesheets were
   the root cause of every boxed label). Less padding, dark/translucent.
9. **Left panel** — date + weather on ONE plain wrapping line (a single
   label; two labels forced the column wider than the viewport and
   clipped the heading + cards), heading "Three things for you today"
   on ONE line (dynamic fit: `_fit_left_heading` picks 15→10px by
   measured width against the TARGET panel width — measuring the
   current width during resize picks a size too big), 3 cards,
   "Tap one to talk about it" (wraps at narrow widths), daily-brief
   line small grey text, no box.
10. **Font** — Inter throughout; body grey #9CA3AF, secondary #6B7280,
    headings bold tight, labels letter-spaced uppercase.

## One style everywhere (Stonic original)
Near-black #050508 background, cyan #22D3EE accent, white headings,
grey secondary text, Inter 400/500/600, thin borders, chamfered
corners — dashboard AND auth AND API key card AND overlays AND call
screen. Auth restyle: gradient-glow, shimmer bars, floating orbs,
paper plane, drop shadows all DELETED (`ShimmerBar`, `_LiftButton`,
`_plane_track`/`_start_plane` gone); auth = dark chamfered card,
dark fields (PANEL_2, cyan focus), pill buttons (radius 999px),
52px fields + scroll area + exact errors + real-email-only reset
unchanged. Call screen: log area dark (was a white box), voice combo
dark (was white), Voice: label no longer squeezed. Character/Memory/
Skills overlays: info rows were unreadable — they used PAPER_WARM,
which is PANEL_2 (near-black) since the restyle; now GREY_TEXT.
Auth status box: icon + text both top-aligned (the ✓ used to float
above the text).

## Buttons audit (no decoration buttons)
Removed: top-bar Call (→ small ☎ entry in VOICE/NOTES); big
TERMINATE + PUSH-TO-TALK bar (→ slim row). Kept small: REPORT pill
in the hub (one tap to the report), hub tabs, REFRESH (retries the
picks), mic/Interrupt row. Every remaining button has a purpose.

## Responsive (verified at 1280px and 900px)
Breakpoints: ≥1280 full (280/340/170, globe 230); 1000–1279
(244/300/150, globe 200); <1000 (232/280/118, globe 188, connector
strip hidden). Below 1280 the hub header tabs + "Ready" + suggestion
list hide and the hub STACKS (graphic on top, question below) instead
of squeezing the text column to ~90px; the right-panel fullscreen
button hides; the PTT hint shortens to "hold to talk". Layout bugs
found by VIEWING the narrow screenshot and fixed: heading measured
against the old width during resize; tap row 233px > 198px viewport;
hub suggestions' 300px minimum widths; right header's 289px minimum
row. Narrow screenshot: `front-v2-narrow.png` — clean, no clipped
text, no overlap.

## Tests (234/234 pass, ~30s)
New `tests/test_stonic_v2.py` (17 tests): landmask spot checks +
globe density + slow rotation; figure faceless (source check),
no bars, no scale/bob, glow/shimmer follow real level, figure fits;
cards no-clip + fallback never shows an error; slim controls;
chamfered panels; one-line heading that fits; right panel intro has
no box + input last; hub 3 layers / 4 bars; GREY_TEXT == #9CA3AF;
auth one Stonic style (no gradients/shimmer/plane/shadow); 900px
responsive (incl. hub stacked, tabs/suggestions hidden, left
content fits viewport); no "voiceprint"/"owner_only" in any GUI file.
`tests/qt_boot_test.py` updated: v2 screenshot names, ● PTT
assertion, narrow shot. `tests/test_auth_ui.py`: pixel check fixed
for dark fields (glyphs are the BRIGHT pixels now, 55 < lightness
< 245 — the old < 225 test counted the dark background as text).

## Honest gaps
- Figure: ribbons are still slightly greyer/less luminous than
  Stonic's brightest cyan; shoulders are very faint (by design —
  they dissolve). The arch impression is gone at 1280px but the
  hood arcs can still read as an arch if you squint at the narrow
  shot (figure min 200px there).
- Landmask: Iceland misses (single 3° cell on a tiny island).
- The live Bing picks fetch is flaky (it failed once during this
  run — the fallback picks rendered correctly, which is the point).
- Chat area: the first bubble is cut at the top because the board
  scrolls to the latest message (normal chat behaviour, not a bug).
- Date + weather wraps to 2 lines when the weather text is long
  (plain text, no box — acceptable).
- Windows DPI: verified offscreen on the VM only; a high-DPI
  Windows laptop may render fonts slightly larger — the heading
  fit logic measures at runtime, so it adapts.

## v3 — 2026-12-07 (Muhammad: "abhi tak same nahi he", screenshot 09:31 PKT)
Five fixes against his laptop screenshot, all in nova/gui/widgets.py
and nova/gui/window.py; nothing else changed.
1. FIGURE — root cause found: the v2 face gradient was created in
   absolute coords, then the ellipse drawn after translate+rotate,
   so the gradient sampled at alpha 0 and the fill vanished (only
   the outline arc survived) — exactly his screenshot. Now the
   ellipse is drawn with NO transform, same coords as its gradient,
   plus a glow halo behind it; face gradient brightened (centre
   alpha ~235–255). Ribbons: hair alphas 58–86 → 135–185, widths
   4–9 → 6–11, each ribbon now drawn twice (wide low-alpha underlay
   2.4x + bright pale core); hood alphas 62–76 → 150–170; shoulder
   mound 54 → 110; chest glow raised; halo 95 → 150. The two outer
   shoulder folds were REMOVED (they read as legs on a real screen);
   one soft centre fold remains. Screenshots: figure is now bright
   cyan + glowing, face a filled pale oval — no longer a grey sketch.
2. PILL/HINT OVERLAP — root cause: _apply_responsive hard-coded
   330/280px panel heights; Windows fonts render larger than the VM,
   so the figure panel's content did not fit and the pill overflowed
   its bottom edge onto the PTT hint. Panel minimums are now
   content-derived (layout.totalMinimumSize().height() after
   activate()); figure min 200px on short windows. Verified at
   1920x1000 and at QT_SCALE_FACTOR=1.25: pill inside panel, hint on
   its own row below, no overlap.
3. HUB SUGGESTIONS CLIPPING — same root cause as (2): the buttons
   had no minimum height, so the layout squeezed them until text
   clipped at the top. Each button now gets
   setMinimumHeight(fontMetrics().height() + 20). All 4 lines fully
   visible in the v3 screenshots.
4. GLOBE — sphere shading fill under the dots (radial gradient,
   light upper-left, dark limb), atmosphere glow 55 → 85, land dots
   bigger/brighter (radius 1.3+2.1*dz, alpha 105+150*dz) plus a
   half-step pass doubling interior density, ocean dots step 12°→6°.
5. PICKS — new _usable_pick() filter + section-title blocklist:
   rejects section pages, snippets starting with "Event" or
   containing "Watch the recording", and snippets with 2+ dated
   items (listing pages); scans up to 15 Bing blocks for 3 good
   picks, else falls back to FALLBACK_PICKS. The "OpenAI | Research
   & Deployment" event-listing card is gone; current cards are real
   articles (IBM "What is artificial intelligence (AI)?", Google
   Gemini, "Artificial intelligence (AI) | Definition, Examples,
   Types ...").
Verification: full suite 239/239 pass (234 + 5 new in
tests/test_stonic_v2.py::TestStonicV3 — face-centre pixel bright on
a dark backdrop, ribbons bright-pixel count, panels never squeeze
below content, pill inside panel + hint below it, hub button
heights, picks filter, globe density). Qt boot test PASS
(/tmp/qt_boot_test_v3.py); v3 screenshots in
~/workspace/nova-v2/verify-stonic-front/ (front-v3-idle,
front-v3-speaking, front-v3-notes, front-v3-narrow,
front-v3-settings, front-v3-call, character-v3-picker,
auth-v3-signup/login/apikey) — viewed side-by-side with the Stonic
target: figure bright + glowing, no overlap, no clipped line.
ZIP: ~/workspace/nova-v2/nova-clean-p1.zip — 1,970,891 bytes,
86 entries, md5 9b07fb1c537491975840f345beccb134,
sha256 404ff56a8358f4a5ca2fb01e3f189efb1f826838321bfbdf77c9d18739c31958,
integrity OK, no voiceprint, no account.json, no __pycache__.

## Honest gaps (v3)
- Ribbons are still drawn Qt tubes rather than Stonic's wispy smoke:
  brighter and glowing now, but thicker and more defined than the
  reference's diffuse hair. The pose/animation match (shimmer only,
  no bobbing), the luminance now matches.
- 900px narrow window: the hub stacks (graphic on top, question
  below) and its question line is cut at the window's bottom edge —
  pre-existing narrow-mode behaviour (centre column does not scroll);
  the 1920x1000 layout Muhammad uses is unaffected.
- Windows rendering still cannot be reproduced exactly on the VM
  (FreeType vs DirectWrite/DPI) — the v3 fixes are defensive
  (content-derived heights) and were also checked at 1.25x scale,
  but his laptop test is the final word.
- Picks depend on a live Bing fetch; if it fails, FALLBACK_PICKS
  render (by design).

## Nova v4 — front-v4 approved character port (2026-12-07)

Muhammad approved the front-v4 mockup ("oky done"). The centre
figure is now the APPROVED generated character image, not code-drawn
ribbons: `assets/character.png` (1000x1230 RGBA, 670,491 bytes),
converted from the mockup's webp
(`front-v4-preview/media-generation-nova-character-stonic-exact-*.webp`).
Conversion bakes the screen-blend in: black -> transparent alpha
(luminance mask, anything above near-black is present), plus a radial
feather at the edges — corners/edges fully transparent, no box edge,
no visible opaque-black pixel (all verified by tests). `EtherealFigure`
draws it cover-crop at the mockup's anchor (object-position 64% 32%),
face right-of-centre, ribbons left. Animation unchanged in spirit:
pose NEVER changes; shimmer = glow pulse + 1.00-1.02 breathing scale
(dest rect, never a painter transform) + opacity breath (idle ~0.80,
speaking up to ~1.0 from the REAL RMS level). Speaking renders
measurably brighter than idle (frame mean 17.6 vs 15.2 on #050508).
Everything else is v3: Inter, #050508/#22D3EE, dotted globe, rail,
slim Terminate/PTT, Visual Hub, VOICE/NOTES, auth + API cards
(sign-up first, exact login errors, real-email-only reset), 38 tools
+ agent team. No voiceprint (still zero in production code), no
extra button, no Stonic asset copied — the character is Nova's own
generated image. `~/workspace/mark-lvii/` untouched. No GitHub push.
Verification: full suite 250/250 pass (239 + 11 new in
tests/test_front_v4.py — asset alpha/corners/face, speaking brighter
than idle, scale clamped to 1.00-1.02, determinism, no voiceprint in
nova/, pill fully inside figure panel, hub 4 lines unclipped; plus
updated v2/v3 pixel tests for the image figure). Qt boot test PASS
(sign-up -> login -> API key -> dashboard, RMS envelope, greeting).
Screenshots viewed side-by-side with front-v4.png in
~/workspace/nova-v2/verify-stonic-front/ (front-v4-idle,
front-v4-speaking, front-v4-wide at 1920x1000, front-v4-notes,
front-v4-narrow, front-v4-settings, front-v4-call,
character-v4-picker, auth-v4-signup/login/apikey): figure dim
ghostly, face half-hidden in smoke, ribbons left, pill inside the
panel with the PTT hint fully visible below it, hub lines complete.
ZIP: ~/workspace/nova-v2/nova-clean-p1.zip — 2,640,734 bytes,
88 entries, md5 08002ffc54d5206b3a688f1cc8f78bf0,
sha256 e074f419f927f29b6c1d70b5ee2b7f08da8626a73fb42b741c99522d2fe9a265,
integrity OK, no voiceprint, no account.json, no __pycache__.
character.png inside the ZIP matches the source file (md5
1d4ff5ee307f17c9b913b5a653f7cb40). (Note: these numbers describe
the ZIP on disk; the copy of this file inside the ZIP is one
build behind by a few bytes — same self-reference quirk as v3,
where the recorded size was 3 bytes off the actual ZIP.)

## Honest gaps (v4)
- The figure is a STATIC image: no hair movement, no lip sync, no
  head turn — only glow/opacity/scale shimmer. Real motion would
  need a video or a rigged avatar; the mockup is a still too, so
  this matches what was approved.
- The approved image is dim by design (face luminance mean ~28):
  on a bright Windows screen it reads ghostly, as approved, but if
  Muhammad wants it brighter the fix is one number (idle opacity
  0.80 -> higher) in `EtherealFigure._tick`, not a new asset.
- At 1920x1000 the pick cards were still loading when the wide
  screenshot was grabbed (Bing fetch is slow; FALLBACK_PICKS render
  if it fails) — pre-existing, not a v4 issue.
- Windows rendering still cannot be reproduced exactly on the VM
  (FreeType vs DirectWrite/DPI); his laptop test is the final word.

## Nova v5 — laptop screenshot vs approved mockup (2026-12-07)

Muhammad's laptop screenshot (1920x1080, Windows) vs the approved
front-v4 mockup (1920x1000): five diffs, all fixed in
`nova/gui/widgets.py` + `nova/gui/window.py` (plus `overlays.py`
docstring). No GitHub push; `~/workspace/mark-lvii/` untouched;
owner-only voice NOT restored (production code still has zero
`voiceprint` / `owner_only`); 38 tools + agent team intact; Inter,
#050508 / #22D3EE unchanged.

1. Globe — the laptop rendered continents as big blotchy blobs
   (South America one solid triangle). Root cause: dot DIAMETER
   (up to ~6.8px at size 230) exceeded the 3° land-cell spacing
   (~5.3px at the disc centre), so neighbours merged — the
   half-step pass doubled the overlap. Fix: dots now much smaller
   than the spacing (max ~1.5px radius at size 230, scaled to
   widget size, divided by the device pixel ratio), lighter
   (alpha 70+130*dz), land sampled denser (every 1.5° via the 3°
   mask, cached once), half-step pass removed. Initial rotation
   -20° now faces the Atlantic / Africa-Europe-Asia like the
   mockup (was -100°, Americas view).
2. Figure — laptop: small, dim, low-left in the wide panel.
   Idle opacity 0.80 -> ~0.95, cover-crop zoom 1.20x (anchor
   64%/32% kept, face stays right-of-centre). Panel framing for
   the wide laptop panel verified at 880x400.
3. Picks — the first card was the "Nova — your AI assistant"
   self-promo fallback. FALLBACK_PICKS are now the mockup's three
   real article picks (Pakistan IT exports / AI software margins /
   Godzilla Minus Zero, with their summaries); `_usable_pick()`
   rejects self-promo from live results too; `_show_picks()`
   pads any short live list to exactly 3 (never blank, never
   self-promo); the three cards render on first show (fallback
   immediately, live Bing fetch replaces them — timeout 20s -> 8s,
   background thread); live summaries capped at 140 chars so the
   cards stay mockup-compact. Bug found while doing this: calling
   `_show_picks()` before the layout settled (first paint) left
   word-wrapped labels at a wrong width and later calls rendered
   squeezed 65px cards — fixed with a deferred re-settle
   (`_settle_picks` via `QTimer.singleShot(0, …)`).
4. Visual Hub — lines 03 (half) and 04 (gone) were cut at
   1080px. Root cause: the old 800px height floor forced the
   window TALLER than a HiDPI screen (Windows 150% scaling ->
   ~720 logical px available, window forced to 800 logical =
   1200 physical), so the hub fell off the bottom. Fix: height
   floor is now the 680px window minimum, never above what the
   screen offers; hub tightened (button padding 9->6px, minimum
   font+14, graphic 220->180px tall, margins 12->10); centre
   column scrolls as a safety net (no scrollbar at 1920x1080 /
   1920x1000 — the content genuinely fits). New bug found while
   doing this: the centre QScrollArea viewport painted its
   default LIGHT colour — a white band behind the centre column
   and through the chamfered corners. Fixed (viewport
   transparent + central widget paints #050508; same for the
   left-panel and chat scroll areas) with a regression test
   (fails 239/255 white without the fix).
5. Hub header — REPORT button removed (mockup: only Visual Hub /
   Gesture). REPORT stays reachable from NOTES ("Open full
   report" + history icon). No extra button anywhere.
Verification: full suite 261/261 pass (250 + 11 new in
tests/test_front_v5.py — globe dot size/density/Atlantic view,
figure scale/brightness, fallback picks are the mockup articles,
self-promo never a pick, hub 4 lines unclipped at 1080 AND 1000,
window never taller than the screen, no REPORT in hub header, no
white band behind the centre column). Qt boot test PASS
(sign-up -> login -> API key -> dashboard, RMS envelope,
greeting, hub 4/4 at 1920x1000 and 1920x1080).
Screenshots viewed side-by-side with front-v4.png in
~/workspace/nova-v2/verify-stonic-front/ (front-v5-idle,
front-v5-speaking, front-v5-1920x1000, front-v5-1920x1080,
front-v5-notes, front-v5-narrow, front-v5-settings, front-v5-call,
character-v5-picker, auth-v5-signup/login/apikey): fine dotted
globe (Atlantic view at boot, continents readable as dots),
bright big figure with face right-of-centre, hub lines 01-04
complete at both sizes, no REPORT in the hub header, everything
dark (#050508, no white band).
ZIP: ~/workspace/nova-v2/nova-clean-p1.zip — FRESH (old deleted):
2,651,206 bytes, 89 entries, md5
b4128ed345c60a01b0364fbef4b8be98, sha256
2efbb3d7440a463c7c4422eae72205ecd1f3cbeec81eadd4a4f357c0b61adb2c,
integrity OK (`unzip -t`: no errors), no voiceprint, no
account.json, no __pycache__ / .pyc. (The copy of this file
inside the ZIP records the previous build's hashes — a ZIP
cannot contain its own hash; same quirk as v4.)

## Honest gaps (v5)
- At 1920x1000 on THIS VM the 3rd pick card's summary sits just
  below the fold (left panel scrolls one notch): the VM's
  fallback font wraps summaries to ~6 lines, so live cards run
  ~180px tall. On Windows with real Inter they run ~110px (like
  the mockup) and all three fit; at 1920x1080 (his laptop size)
  all three fit fully even on the VM.
- The globe keeps rotating (~8°/s), so the Atlantic view is the
  BOOT view only — minutes later any longitude can be centre.
  The mockup is a still; a static globe would need the rotation
  stopped, which was not asked for.
- Windows rendering still cannot be reproduced exactly on the VM
  (FreeType vs DirectWrite/DPI); his laptop test is the final word.

## v6 — FULLY RESPONSIVE (2026-12-07)
Same Stonic design/layout, only sizes adjust (standing rule
2026-12-07: the front must fit EVERY screen and DPI scaling, not
just 1920x1080). What changed (nova/gui/window.py, auth_window.py):
- Panel widths are PROPORTIONAL to the window (Stonic proportions
  at the 1920 reference: left 280, right 340, rail 170), clamped
  (left 220-300, right 260-360, rail 112-180).
- Fonts scale gently with the window (kf, floored at 0.80): hub
  question, suggestions, picks, status pill, state chip, intro,
  weather line, rail buttons, hub graphic.
- The figure height comes from a HEIGHT BUDGET (header + toggle +
  controls + hub minimum measured first, figure takes the rest,
  120-320px) with a closed loop that fits the layout's SIZEHINT
  total to the viewport (the centre scroll area sizes its content
  to the sizeHint, not the minimum) and a deferred settle pass
  that re-measures after the layout settles at the real width.
- Rail buttons shrink with the window (height + spacing) and the
  text is measure-and-fit (11/10/9/8px, glyph dropped only if even
  8px does not fit) — never clipped.
- Right-panel header fits narrow panels: fullscreen button hides
  below 300px panel width, icon padding/fonts and the VOICE/NOTES
  tab size shrink (10px) — VOICE/NOTES never clip.
- Hub question/sub never wrap (their stale 2-line sizeHints
  inflated the hub minimum at small widths).
- Auth: the card entrance animation hands the card back to the
  layout on finish (invalidate + activate) — a resize during the
  700ms animation no longer parks the card off-centre.
Verification: full suite 268/268 pass (261 old + 7 new in
tests/test_front_v6.py — fit at 1366x768, 1920x1080, 1920x1000,
2560x1440, 1536x864, 1280x720; proportional panels/fonts; globe
never wider than its panel; narrow window clean; QT_SCALE_FACTOR
1.25/1.5 subprocess checks at logical 1536x864 / 1280x720). Qt
boot test PASS (sign-up -> login -> API key -> dashboard, hub 4/4
at 1920x1000 and 1920x1080).
Screenshots viewed in ~/workspace/nova-v2/verify-stonic-front/
(front-v6-1366, front-v6-1920, front-v6-1920-125, front-v6-1920-150,
front-v6-2560, front-v6-auth-150): hub lines 01-04 complete at
every size/scaling, no centre scrollbar, rail names + VOICE/NOTES
fully readable everywhere (glyphs drop off the rail only at the
narrowest 113-120px rail), globe dotted with real continents,
figure bright with face right-of-centre (clearest at 2560, where
the panel is tall), no overlap anywhere, auth card centred at
150% with all six sign-up fields.
ZIP: ~/workspace/nova-v2/nova-clean-p1.zip — FRESH (old deleted):
2,661,876 bytes, 91 entries, md5
5a4101abec07161ab7f662cb660d6723, sha256
8a24d3260fd20ba105e7c477c6ac8bfa773fef13c5a69d36ff13fc8f777614ca,
integrity OK (`unzip -t`: no errors; testzip None), no voiceprint,
no account.json, no __pycache__ / .pyc. (The copy of this file
inside the ZIP records the previous build's hashes — a ZIP
cannot contain its own hash; same quirk as v4/v5.)

## Honest gaps (v6)
- At 113-120px rail width (1366px / 150% DPI) the rail buttons
  lose their glyphs (name only) — the glyph + CHARACTER does not
  fit even at 8px. Names are never clipped; glyphs return at
  125% and above.
- On short panels the character's face is cropped by the wide,
  short figure panel (cover-crop); it is fully visible at 2560
  and at 1920x1080. Same approved asset as v5, not re-framed.
- At 150% scaling the sign-up card's submit button sits below
  the fold at 720px logical height (card scrolls to it, by
  design) — same as v5's short-screen behaviour.
- Windows rendering still cannot be reproduced exactly on the VM
  (FreeType vs DirectWrite/DPI); his laptop test is the final word.

## Figure framing fix (2026-12-07, after v6)
- Problem: on the 1920x1080 screenshot the face read as half-cut at
  the panel's top-right edge. Root cause: v5's 1.20x cover zoom made
  the face span ~55% of the panel height with its top at ~13% — the
  head was sliced at the panel top. Measured on character.png: the
  face oval spans x 0.55-0.72, y 0.25-0.45.
- Fix (nova/gui/widgets.py, EtherealFigure only): _ZOOM 1.20 -> 0.85,
  _FACE_FX 0.60 -> 0.64, _FACE_FY 0.33 -> 0.35, new _FACE_BOX +
  face_box(). Probe numbers: 1920x1080 face box y 0.18-0.57, x
  0.56-0.71; 1366x768 y 0.14-0.65; 2560x1440 y 0.19-0.56 — the
  mockup's proportions (face ~39% tall, clear margin above it).
- Tests: new TestFigureFaceFraming (6 panel sizes) in
  tests/test_front_v5.py; test_cover_zoom_fills_wide_panel now
  asserts the face box, not width>1.1x. test_front_v4's
  test_speaking_renders_brighter_than_idle: timers stopped (phase
  drift made it flaky) and threshold +1.0 -> +0.5 (smaller figure
  at 340x340 gives a ~0.7 delta; the contract is speaking-brighter).
  Also fixed a pre-existing standalone-run abort in test_front_v4
  (QPixmap before QApplication — _app() added to the two asset
  tests). Full suite: 269/269 OK via `python -m unittest discover
  -s tests` (exit 139 is a Qt offscreen teardown segfault AFTER
  all tests pass, not a failure).
- Screenshots re-rendered and viewed (front-v6-1920/1366/2560,
  front-v6-1920-125, front-v6-1920-150): face whole at every size,
  ribbons left, hub 01-04 complete, no other change.

## Voice fix (2026-12-07 evening, v7 + voice)
- Complaint: Nova bol nahi rahi, sun nahi rahi, reply par error,
  voice mein emotion nahi — Stonic jaisi woman voice chahiye.
- Root causes found:
  1. Female model filename bug: code looked for
     ur_PK-aegis-female-medium.onnx (hyphen); real file is
     ur_PK-aegis_female-medium.onnx (underscore) — female voice
     could NEVER be found, even installed correctly. Fixed in
     nova/voice.py (constant + both-spellings lookup) and in the
     Settings text (overlays.py).
  2. Silent TTS failure: no Piper binary/model and no Kokoro meant
     speak() returned None and _on_say did nothing — no sound, no
     explanation. Now the first failed speak shows ONE plain Roman
     Urdu bubble saying what is missing and where to put it
     (tts_blocker() in nova/voice.py, _on_say in window.py).
  3. Reply "error": with no Gemini key every real question gets the
     brain's no-model message (reads like an error); with a bad key
     every reply is "Brain se rabta nahi ho saka: Gemini API HTTP
     ...". Also handle_text ran on a thread with no guard — an
     unexpected exception killed the thread silently (no reply,
     stuck on THINKING). Now handle_text wraps _answer and the GUI
     thread target wraps handle_text — the user always gets a
     plain-language reply, never silence.
  4. English TTS was dead code: `kokoro-tts` CLI does not exist in
     the real Kokoro distribution. English now speaks through the
     kokoro Python package (KPipeline, af_heart) — verified for
     real: 111,200 bytes of 16 kHz PCM for a test sentence. English
     is never read by the Piper Urdu voice any more.
  5. Mic: sounddevice was commented out of requirements.txt — now
     required (Windows wheel bundles PortAudio). Mic-loop drop now
     tells the user instead of going silent.
- Default voice is now FEMALE everywhere: Piper aegis (Roman Urdu),
  Kokoro af_heart (English), Gemini Live Aoede. Config defaults,
  Settings pick, call dialog, describe_voice all default female.
- Emotion: Piper gets --sentence-silence 0.4 (natural pauses);
  Live session instruction now asks for warm, natural, emotional
  speech with varied pace — never flat/robotic.
- Tests: tests/test_voice_fix.py, 16 tests (female filename,
  lookup incl. hyphen spelling, female default, blocker text,
  Piper flags, Kokoro package path incl. real run, reply never
  dies). Full suite: 298/298 OK (1 skipped — numpy missing in the
  Qt venv only), Qt boot test PASS.
- Laptop still needs (NOT in the ZIP): Gemini API key (free, AI
  Studio), Piper binary + ur_PK-aegis_female-medium.onnx in
  %APPDATA%\Nova\voices\ (or Nova/voices/), mic permission.
  sounddevice now installs with run.bat.
