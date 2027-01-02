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
- **60 tools + plugins** — apps, files, system, browser, weather (Open-Meteo,
  free), file organizer, bulk rename, system cleanup, startup manager,
  clipboard history, screen reader, battery/sleep/hibernate, reminders,
  notes, memory, web search, YouTube, and more. See `TOOLS.md`.
- **Agent team** — Director / Researcher / Builder / QA, with QA after
  every step and an honest stop on failure.
- **Daily engine** — morning brief 08:00, evening summary 19:00, daily
  tasks runner, every run logged.
- **DSP Hotword Engine (v0.33.0, 2027-01-02)** — on-device 'Hey Nova' detection core (openWakeWord-ready): tunable threshold, 2-frame spike guard, 2s refractory, model file management, opt-in privacy (scores only, audio kabhi save nahi), 'hotword status/plan'. Engine+trained model lagne tak transcript wake chalta hai — status sach batata hai.
- **Keyword Watch Extension Filter (v0.32.0, 2027-01-01)** — folder keyword watch sirf chuni file types par ('sirf .txt .md files mein'), baaki ignore, blocked extensions refused.
- **Home Dashboard (v0.31.0, 2026-12-31)** — ek nazar home screen: greeting, urgent strip, aaj ka focus, agenda, background activity panel ('home dashboard'); saath Notes Summary + Follow-up Flagger ('notes summary: <notes>') local extractive khulasa aur follow-up lines alag.
- **7-Agent Team Board (v0.30.0, 2026-12-31)** — CEO/Product/Designer/Developer/Tester/Marketer/Support cards board par, halat + akhri draft, CEO faisla approval gate ke saath ('team dikhao', 'team approve/reject').
- **Proactive Gate (v0.29.0, 2026-12-31)** — login rundown din mein aik dafa khud, nudge policy quiet/balanced/active user ke control mein (cooldown + duplicate guard), 'nudge mode ...' / 'login rundown on/off'.
- **Trace View (v0.28.0, 2026-12-30)** — step-by-step jawab ke qadam glowing nodes board par, pehla model fail ho to dusra khud sambhalta hai (red qadam saaf dikhta hai), 'trace dikhao' / 'asal mein kya kiya' check view, Evidence Guard se joda.
- **Persona Hub (v0.27.0, 2026-12-30)** — naam + lehja (butler/dost/CEO/assistant/mentor), voice reply mode (always/voice-only/off), approval-wali skill notes (pending jab tak user approve na kare), team view board.
- **Morning Rundown (v0.26.0, 2026-12-30)** — subah ki aik
  rundown: urgent pehle (pending approval, inbox sawal,
  overdue), Top-3 focus, chal raha kaam, agla scheduled.
  'morning rundown' / 'quiet check' — urgent na ho to Nova
  khamosh rehti hai. Routine mein bhi schedule hoti hai.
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
- **Event Triggers (v0.14.0, 2026-12-22)** — Nova watches a
  local file or folder and wakes itself when it changes:
  "trigger banao: jab file 'D:\\report.txt' change ho to
  reminder report tayyar hai" or "jab folder 'D:\\inbox' mein
  nayi file aaye to pulse check-in". Existing files never fire
  (baseline snapshot), each change fires once at check-in or
  "triggers check", reminder / Pulse / Task Chain actions,
  pause/resume/delete/history included — and a chain trigger's
  Send still pauses for your approval. Metadata only, contents
  never read, secret paths refused. Honest limit: checks run
  while Nova is running or at next check-in — no cloud claim.
- **Auto-update + Full Computer + Nova Sky + Awareness
  (v0.14.0, 2026-12-22)** — update check sirf fresh open par,
  kaam shuru hone se pehle **Update / Skip** prompt (running
  session kabhi interrupt nahi, Skip version yaad rehta hai,
  settings/data/API key mehfooz). "browser open karo" / "brave
  mein search karo" jaisi full-computer commands code mein
  execute hoti hain (pehle se khula app samne, duplicate nahi;
  send/delete/pay approval-first). Nova Sky pill se annotated
  screen control, Awareness ON par local-context suggestions
  (window title only, OFF = privacy clear), aur dim background
  layers (0.25 opacity, dashboard full bright).
- **Profile + Settings + realistic globe (v0.16.1, 2026-12-23)**
  — avatar (initial) click = full profile detail; edit profile +
  change password in Settings -> Profile (email is the login ID,
  not editable). Settings is a high-level two-pane layout with
  category nav, search and description cards. Professional painted
  line icons + bundled Inter font across the whole app, no
  fullscreen buttons in chatbot/Visual Hub, Notes scrolls without
  overlap, Gesture tab reachable at every width (honest camera/
  tracking status), Your World hover = single card border, and
  the globe is a realistic textured Earth rotating smoothly.
  Practical commands execute in code ("youtube kholo",
  "calculator kholo", typed while voice is live too) with honest
  success/failure — never a fake "khol diya".
- **Template Automations (v0.17.0, 2026-12-24)** — a saved Chain
  Template now runs itself on a schedule or a file/folder event:
  "template invoice roz subah 9 baje chalao
  message=Assalamualaikum, amount=100, tax=17" (English:
  "schedule template invoice daily 9am with message=...") or
  "template invoice jab file 'D:\\orders.txt' change ho to
  chalao message=...". Fill-in values are captured when the
  automation is created — a missing required value, a
  secret-looking value, or an unknown template is refused
  plainly and nothing is created; Nova never guesses at run
  time. Slot guard + signature guard prevent double-runs, a
  missed slot catches up once (labelled) at next check-in,
  pause/resume/delete/list/history/run-now included, and the
  demo Send still pauses for your approval. Honest limit: runs
  while Nova is running, or catches up at next open — no cloud
  claim; the chain runs on the demo desktop.
- **Nova Run Report (v0.19.0, 2026-12-25)** — one unified local
  report of what Nova actually ran: "nova report" / "aaj ki
  report" (today), "kal ki report" (yesterday), "haftay ki
  report" / "weekly report" (last 7 days). Routine runs, event
  trigger fires and template automation runs (catch-ups
  labelled) in time order, Safety Guard approval counts
  (asked/approved/rejected/stop) from the audit log, any pending
  approval shown clearly, and the next scheduled runs. It reads
  only existing local records — nothing new is collected,
  secrets stay redacted, and an empty period is reported
  honestly with the active automation count.
- **Nova Keyword Watch (v0.20.0, 2026-12-26)** — content
  triggers, privacy-first: "keyword watch banao: jab file
  'D:\\orders.txt' mein 'urgent' aaye to reminder naya urgent
  order aaya". Nova watches a text file YOU chose for a NEW
  occurrence of a keyword (case-insensitive) and then surfaces
  a reminder, runs a Pulse check-in, or runs a Task Chain
  (its Send still pauses for approval). The baseline count is
  saved at creation, so old occurrences never fire and each
  new one fires exactly once (checked on "keyword watch
  check" or at check-in). Only the count is stored — file
  content is never saved or shown; secret-looking paths,
  binary files and files over 2 MB are refused plainly.
  Pause/resume (resume re-baselines), delete, list and history
  included; fires also appear in the Run Report.
- **Nova Agent Inbox (v0.21.0, 2026-12-26)** — Alma-inspired,
  Nova's own code: every agent task in one inbox sorted
  **Needs Input** first, then Working, then Done. Questions carry
  tap-to-answer choices ("inbox 1 jawab 1"), next instructions
  queue while a task works and surface when it finishes, and
  **Prompt Apps** save a daily command under one name
  ("prompt app chalao daily report"). The inbox exports to a
  JSON backup; the plugin sends nothing itself — any sensitive
  step still pauses for Safety Guard approval. Phone approval is
  not in this version yet.
- **Nova Routine Suggestions (v0.22.0, 2026-12-27)** —
  suggest-only mashware from your own local records, each with
  its evidence: no Pulse routine → daily 09:00 Pulse check-in;
  no evening report reminder → daily 20:00 "nova report"
  reminder; a Chain Template that already ran at least twice
  with no template automation → the exact schedule command
  (accepting never auto-schedules it — you supply the values);
  a saved Prompt App → a daily reminder for it. Say "routine
  mashwara" / "routine suggestions"; viewing creates nothing,
  "mashwara 1 accept karo" creates only a safe pulse/reminder
  routine (duplicate-guarded), "mashwara 1 dismiss karo" is
  persisted so it never returns, "suggestions history" shows
  the record.
- **Nova Keyword Watch Folder Mode (v0.23.0, 2026-12-28)** —
  the same privacy-first content trigger, now for a whole
  folder: "keyword watch banao: jab folder 'D:\\orders' mein
  'urgent' aaye to reminder naya urgent order aaya". Nova counts
  the keyword across the folder's top-level text files (max
  50; secret-looking, binary and over-2 MB files are skipped
  and reported; sub-folders are not scanned). A new file or a
  new occurrence fires once; only the total count is stored.
- **Nova Front Activation + Background Presence (v0.24.0,
  2026-12-29)** — closing the dashboard (X) hides Nova to the
  system tray instead of quitting, voice keeps running; say
  "Hey Nova", "Nova suno" or "Nova samne aao" from any app and
  Nova comes to the front, the rest of the command runs in the
  same breath. Mid-sentence "nova" never triggers; 3-second
  cooldown. Honest limit: phrase detection on the live voice
  transcript, not a DSP hotword model yet — Nova must be
  running (tray counts) with voice on and mic allowed.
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
