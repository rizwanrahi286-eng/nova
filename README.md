# Nova — free, open-source AI voice assistant for your computer

**P1 clean rebuild (2026-12-05).** Nova is Muhammad's own project: a
complete agent — Jarvis + assistant + agent team + system manager —
built as **our own code, zero Mark-LVII code, MIT licence**. The
running laptop Nova (Mark-LVII base) is a separate, personal build and
is not touched by this project.

## What Nova does

- **Voice-first control** — Gemini Live voice loop (mic in, audio out,
  interruption, listening/thinking/speaking states) + text chat, always
  in sync: everything spoken is typed in the chat board as it is spoken.
- **48 tools + plugins** — apps, files, system, browser, weather (Open-Meteo,
  free), file organizer, bulk rename, system cleanup, startup manager,
  clipboard history, screen reader, battery/sleep/hibernate, reminders,
  notes, memory, web search, YouTube, and more. See `TOOLS.md`.
- **Agent team** — Director / Researcher / Builder / QA, with QA after
  every step and an honest stop on failure.
- **Daily engine** — morning brief 08:00, evening summary 19:00, daily
  tasks runner, every run logged.
- **Nova Pulse (v0.3.0, 2026-12-12)** — proactive check-in: Nova scans
  open/overdue/due tasks itself, ranks them, and gives a Top-3 focus
  list + activity feed. Say "Nova pulse" or "aaj focus kya hai".
  Alerts can be snoozed; everything is local, nothing invented.
- **Smart Memory (v0.4.0, 2026-12-13)** — Nova learns durable facts
  from conversation itself ("mera naam ... hai", "mujhe ... pasand
  hai", "yaad rakho ke ..."), recalls them, shows a profile on
  "mere baare mein kya yaad hai", and forgets on request. Secrets are
  refused; everything stays local.
- **Context Engine (v0.5.0, 2026-12-14)** — Smart Memory facts +
  Pulse Top-3 focus + local time are injected into every text answer
  and every Live voice session, so Nova replies already knowing you
  and today's priorities — never reciting, never inventing. Say
  "Nova check-in" for a time-aware greeting + the day's focus.
- **Wake Word + Quiet Mode (v0.6.0, 2026-12-15)** — say "Hey Nova"
  or "Nova suno" at the start of a sentence to wake Nova and run
  the rest of the command in one breath; "nova" mid-sentence never
  triggers. "quiet mode on" makes voice reply only when called
  (off by default — always-listening untouched; typed chat always
  works). "wake word status" reports wake count + mode.
- **Safety Guard (v0.7.0, 2026-12-16)** — sensitive actions
  (send/delete/pay/install/shutdown/publish) pause for your
  explicit approval (voice/chat or GUI modal) before running;
  Esc twice stops everything instantly; mouse takeover pauses
  an armed control session; every decision is recorded in a
  local audit timeline ("nova timeline"), secrets redacted.
- **Computer Control (v0.8.0, 2026-12-17)** — Nova operates a
  virtual demo desktop (Notepad/Calculator/Mail/Files/Browser):
  every task is numbered steps, each target annotated (highlight
  + callout) before the click, then click/type and verify.
  Demo Send/Delete pause for Safety Guard approval; Esc twice
  stops; mouse takeover pauses. Try "demo desktop kholo" or
  "demo par calculator kholo 25+17". The real desktop stays
  untouched until demo pass + your OK.
- **Wave Flow (v0.9.0, 2026-12-18)** — slow navy/cyan fluid waves
  flow behind the whole dashboard (Muhammad's wave-animation
  order), reacting to Nova's state: idle slow + dim, listening
  alive, thinking swirling, speaking fastest. Panels stay opaque
  on top so text is always clear. "wave flow off" / "lehren band
  karo" freezes a calm static frame (reduced motion, persisted);
  "wave flow on" resumes.
- **Task Chains (v0.10.0, 2026-12-19)** — one goal across demo
  apps: "task chain chalao: note mein 'Invoice ready hai' likho,
  calculator par 25+17 karo, phir mail mein note aur jawab bhej
  do". Data carries between apps (note + calc result land in the
  mail), every step annotated + verified, Send pauses for your
  approval, the chain is checkpointed ("chain status" survives a
  restart) and an identical completed chain is refused so nothing
  is ever sent twice ("dobara" overrides).
- **Routines (v0.11.0, 2026-12-20)** — scheduled work in plain
  words: "routine banao: roz subah 9 baje pulse check-in",
  "weekdays 8:30 chain ..." or "har jumma shaam 7 baje reminder
  ...". Pulse / Task Chain / reminder routines run at their slot,
  a missed slot catches up once at next check-in (never twice,
  slot guard), "routine 1 chalao" tests now, pause/resume/delete/
  history included — and a chain routine's Send still pauses for
  your approval: a schedule never bypasses Safety Guard. Honest
  limit: routines run while Nova is running, or catch up at next
  open — no cloud claim.
- **Chain Templates (v0.12.0, 2026-12-21)** — save a Task Chain
  once with fill-in variables: "template banao invoice: note mein
  '{message}' likho, calculator par {amount}+{tax} karo, phir mail
  mein note aur jawab bhej do", then run it with fresh values:
  "template invoice chalao message=Invoice ready hai, amount=100,
  tax=17". Missing a value? Nova asks and runs nothing — never
  guesses. {var=default} supported, re-saving bumps the version,
  "aakhri chain ko template banao naam X" saves the last chain,
  templates export/import as portable JSON, secrets refused, and
  the Send step still pauses for your approval.
- **Memory** — per-user, local-first (JSON + SQLite). Nothing is
  uploaded. API keys are stored encrypted, never in plaintext.
- **Open voice** — Nova listens to every voice (2026-12-06, Muhammad's
  order: the old voice gate was removed entirely, no enrolment).
- **Auto language** — replies in the user's language: English, Roman
  Urdu, or Sindhi. No manual switch.

## Quick start (Windows)

1. Install **Python 3.12** from python.org (tick "Add python.exe to PATH").
2. Double-click **`run.bat`** — it creates a venv, installs the
   requirements, and launches Nova.
3. **Create your account** (first run only, local, works offline).
   The FIRST screen is **Sign-up only** — First Name, Last Name,
   Country, About, Email, Password (min 8 characters). There is no
   log-in form before an account exists. After sign-up →
   **Log in** — Email + Password only → **paste your free Gemini API
   key** from [Google AI Studio](https://aistudio.google.com) → the
   full Nova dashboard appears. On later runs you just log in; the
   API step is skipped when a key is already stored. Wrong
   credentials never open the app — the error is exact:
   "Incorrect email", "Incorrect password", or
   "Email and password incorrect".
4. Talk or type. First run: Nova greets you, and 2 seconds later the
   capabilities list appears in the chat (Roman Urdu, typed, not spoken).

Linux/macOS: `./run.sh` (macOS: unsigned app — Gatekeeper will warn;
signing is a P5 decision, $99/year Apple Developer account).

## Accounts & password reset

- Your account lives **on your device only** (`account.json`,
  password stored as a scrypt hash — never plaintext). Nothing about
  the account is uploaded.
- **Forgot password?** On the log-in card, enter your registered
  email. A wrong email gets an error and nothing is sent. A matching
  email gets a REAL email — never a code shown on screen:
  * **Supabase configured** (supabase.url + supabase.anon_key in
    config.json): Supabase Auth sends the reset email (a reset link).
    Sign-up / log-in also go through Supabase then, so the account
    the reset works against is the same one.
  * **SMTP sender set up** (Settings → email server, or the "Set up
    the sender email" link on the reset screen): Nova sends a real
    6-digit code to your registered email (expires in 15 minutes,
    single-use). For Gmail: server smtp.gmail.com, port 587, your
    Gmail address, and a **Google App Password** — turn on 2-Step
    Verification, then create an App Password for Nova at
    myaccount.google.com → Security → App passwords. Your normal
    Gmail password does not work here and is never asked for. The
    App Password is stored encrypted, never in the settings file.
    The screen says "sent" ONLY after the email really goes out; a
    failure shows the real error.
  * **Neither set up:** the reset screen says plainly that no email
    can be sent yet and points you at Settings. No code is shown,
    no email is claimed.
  Nova never shows your old password.
- The Gemini API key is stored encrypted in the keystore (Fernet;
  stdlib ChaCha20+HMAC fallback), never in plaintext.

## CLI (no GUI needed)

```bash
python run.py greet    # first-run greeting + capabilities
python run.py daily    # run due daily jobs
python run.py demo     # end-to-end core demo (no key, no network)
python -m nova.core.cli demo   # v2 core demo
```

## Layout

```
run.py / run.bat / run.sh     launchers
nova/
  agent.py        orchestrator (brain + tools + voice + chat sync)
  auth.py         local account (scrypt hash) + one-time reset codes
                  + REAL email delivery: Supabase Auth, or SMTP
                  (Gmail App Password) — never an on-screen code
  paths.py        per-OS data dirs
  config.py       non-secret settings (atomic writes; incl. SMTP
                  server/port/username — the SMTP password is NOT here,
                  it lives encrypted in the keystore)
  keystore.py     encrypted API key (Fernet; stdlib ChaCha20+HMAC fallback)
  language.py     auto language detect (EN / Roman Urdu / Sindhi)
  memory_store.py per-user SQLite store (local mirror of Supabase schema)
  gemini_client.py Gemini text API + minimal Live WebSocket client
  voice.py        TTS / mic / speaker interfaces (Piper/Kokoro optional)
  core/           v2 core (memory, tasks, team, daily, brain, cli)
  tools/          the 29 tools (registry + implementations)
  plugins/        plugin runner + task_memory, agent_team,
                  daily_engine, first_run_greeting, proactive_pulse,
                  smart_memory, context_engine, wake_word
  gui/            PyQt6 front (Stonic layout: YOUR WORLD dotted globe +
                  3 picks, rail MEMORY/SKILLS/CHARACTER/SETTING, smoky
                  figure, Visual Hub, VOICE/NOTES board, Nova Remote call)
                  + auth_window.py: sign-up → log-in → API-key cards;
                  the dashboard is never shown before auth.
  supabase/       P2 PREP ONLY: schema.sql, auth + sync code, setup steps
assets/           N logo, app icon, Inter/JetBrains Mono fonts (SIL OFL),
                  NASA Blue Marble Earth texture
tests/            unit tests (stdlib unittest)
```

## Honest limits

- No software can power on a fully-off PC by voice. Nova can only do
  what its tools cover — it says so plainly when something is outside
  them.
- The Gemini API key is free from Google AI Studio, but the free tier
  has daily request limits. Nova **never** says "unlimited".
- Voice features need a microphone and an internet connection; the
  voice brain is not offline. Voice is synthetic TTS — never claimed
  as a human voice.
- "Hey Nova" wake word needs a trained model — not built yet (the
  setting exists, the model does not).
- Browser automation (click/type) needs Playwright; mouse/keyboard
  control needs pyautogui; screen OCR needs tesseract. Without them,
  those tools say so plainly instead of pretending.
- **P1 status:** verified on this Linux VM as far as possible
  (py_compile, unit tests, CLI smoke tests, Qt offscreen boot). The
  full GUI agent on Windows — real Gemini Live session, mic, laptop
  test — still needs Muhammad's laptop test. See `VERIFICATION.md`.
- **Password reset needs a sender to actually email:** Nova has no
  mail server of its own. Without Supabase or a Gmail sender (App
  Password) set up, no reset email can be sent — and Nova says so
  instead of pretending. See "Accounts & password reset" above.

## Licence

MIT. Fonts: Inter + JetBrains Mono, SIL OFL 1.1. Earth texture: NASA
Blue Marble (public domain).
