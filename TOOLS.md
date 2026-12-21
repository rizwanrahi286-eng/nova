# Nova — the 48 tools + plugins (P1 clean rebuild)

29 tools + 19 plugins = 48. The v1 catalogue was 29 + 4 = 33; the 5
ECC-port plugins (planner, security_reviewer, video_editing,
marketing_agent, seo_specialist) landed 2026-12-05 — original Nova
code adapting the ECC workflows (affaan-m/ECC, MIT), zero Mark-LVII
code. Every tool is re-implemented here from its behaviour description
— zero Mark-LVII code. Tools never raise (they return a sentence on
failure), never touch Qt, and dangerous actions fail closed without
confirmation.

## Tools (29, in `nova/tools/`)

| # | Tool | What it does | Notes / honest limit |
|---|---|---|---|
| 1 | open_app | Open / fuzzy-search / close apps | Search only lists; launch on user pick or unambiguous match |
| 2 | computer_control | Mouse/keyboard: click, type, hotkey, scroll… | Needs pyautogui; without it, says so |
| 3 | computer_settings | Volume, brightness, WiFi, dark mode, lock, restart, shutdown, battery, sleep, hibernate, media | Power actions confirmation-gated; volume-set on Windows is keys-only (no extra tool) |
| 4 | desktop_control | Wallpaper, list, stats, organize, clean | Wallpaper Windows-only |
| 5 | system_info | OS, CPU, RAM, disk, uptime | |
| 6 | startup_manager | List / enable / disable startup apps | Windows: disable via Run key; enable needs exe path (says so) |
| 7 | reminder | Timed reminders | Task Scheduler on Windows; in-process fallback elsewhere |
| 8 | routines | Lists built-in routines (brief 08:00, summary 19:00) | |
| 9 | file_controller | list/create/read/write/copy/move/rename/delete/find/disk | Delete → Recycle Bin/Trash, never permanent |
| 10 | file_organizer | Organize a folder by type or date | Undoable (undo log in memory/) |
| 11 | bulk_rename | Pattern rename ({n}, {date}, {name}, {ext}) / find-replace | Preview first, undoable |
| 12 | system_cleanup | Temp sweep + empty Recycle Bin | Confirmation-gated; skips in-use files, reports MB freed |
| 13 | file_processor | Text/code file preview (size, lines, first 2000 chars) | |
| 14 | screen_reader | Screenshot + OCR in one call | Needs tesseract for OCR; without it returns the screenshot path |
| 15 | clipboard_history | Session clipboard history (last 50) | Secrets never stored; in-memory only |
| 16 | browser_control | go_to / search / click / type / scroll… | Without Playwright: go_to/search open the default browser; full Playwright session wiring comes with the Windows test |
| 17 | web_search | Web search (Bing HTML first, DuckDuckGo fallback) | No key, no account |
| 18 | weather_report | Live weather (Open-Meteo, free, no key) | Verified live: Umerkot 20.2°C on 2026-12-05 |
| 19 | youtube_video | Play / info (oEmbed, no key) | |
| 20 | video_player | Play a video file | Pause/forward/back need a player remote (not wired) |
| 21 | flight_finder | Opens Google Flights | Fares are NOT scraped (Google blocks it) — says so |
| 22 | game_updater | Lists installed Steam games | Updates run through the launcher itself |
| 23 | code_helper | Write / edit / explain / run code files | Write + run confirmation-gated; run supports .py |
| 24 | send_message | Send a message via a provider | **No provider ships configured** — refuses plainly until one is connected |
| 25 | background_tasks | Start / list / status background tasks | |
| 26 | dev_agent | Plans a code job | Writes/runs go through code_helper; full team runs via agent_team |
| 27 | notes | Write / read notes | |
| 28 | save_memory | Save a fact | Secrets (key/token/password) are REFUSED |
| 29 | recall_memory | Search memory by keyword | |

## Plugins (19, in `nova/plugins/`)

| Plugin | What it does |
|---|---|
| task_memory | Task state machine given → planned → doing → done/failed, recall, notes, summary |
| agent_team | Director / Researcher / Builder / QA; QA after every step, one retry, honest stop; tracked in task memory |
| daily_engine | Morning brief, evening summary, daily tasks runner, JSONL run log |
| first_run_greeting | The exact first-run greeting + capabilities list; shown-once flag in config |
| planner | ECC planner workflow: goal → phased plan (MVP → core → edge cases → polish) with steps, dependencies, risk, testing strategy, success criteria; `run` creates one tracked task per step, optionally hands the goal to agent_team |
| security_reviewer | ECC security-reviewer workflow: deterministic pattern scan (hardcoded secrets, shell/SQL injection, unsafe deserialization, XSS-prone output, weak hashes, plaintext HTTP, secrets in logs) with severity + fix; secrets never echoed; says plainly the scan is NOT a full audit |
| video_editing | ECC video-editing workflow, our pipeline: topic → scene/beat plan + voiceover script at ~150 wpm (Remotion + FFmpeg, Piper/Kokoro VO, fresh music); platform reframes with ffmpeg commands; drafts only, never claims a rendered video |
| marketing_agent | ECC marketing-agent workflow, Weblitex rules: post/campaign drafts for the 7 approved services only, no prices, no invented claims, one WhatsApp CTA; copy review against the banned-phrase checklist; drafts only, nothing posted |
| proactive_pulse | Proactive check-in: overdue/due scan, Top-3 focus, activity feed, snooze |
| smart_memory | Auto-learning memory: facts from Roman Urdu/English chat, recall, profile, forget; secrets refused |
| context_engine | Context in every reply: Smart Memory facts + Pulse focus + local time injected into text model + Live voice; wake check-in ('Nova check-in') |
| wake_word | Wake word 'Hey Nova'/'Nova suno' (start-anchored, false-positive guard) + quiet mode (voice replies only when called; off by default) |
| safety_guard | Two-tier safety: sensitive actions (send/delete/pay/install/shutdown/publish) pause for approval (chat/voice/GUI modal), Esc x2 instant stop, mouse-takeover pause, local audit timeline ('nova timeline') |
| computer_control | Computer control on virtual demo desktop: annotated numbered steps (highlight before click), click/type + verify, demo Send/Delete pause for approval, Esc x2 stop, mouse-takeover pause; real desktop untouched until user OK |
| task_chains | Multi-app task chains on demo desktop: note -> calculator -> mail with data carried between apps, approval before Send, checkpoint/status/history, duplicate completed chain refused (no double-send) |
| wave_flow | Dashboard wave background control: 'wave flow on/off/status', 'lehren band karo' (off = static reduced-motion frame, persisted) |
| routines | Scheduled routines in plain words (EN + Roman Urdu): daily/weekday/weekly pulse check-in, saved Task Chain, or reminder; run-now test, pause/resume/delete/history, missed-slot catch-up once at check-in, slot guard no double-run; chain Send still pauses for approval |
| chain_templates | Reusable Task Chain templates with {variables} + {var=default}: save once, run with fresh values, missing value asked (never guessed, nothing half-runs), versioned re-saves, save-last-chain, JSON export/import, secrets refused; Send still approval-first |
| seo_specialist | ECC seo-specialist workflow: on-page audit of supplied HTML (title, meta description, headings, alt text, canonical, robots, JSON-LD, thin content, internal links) with severity + fix; never claims live ranking/crawl/Core Web Vitals data |

## "Obvious safe version" implementations

These behaviours were not fully specified in the v1 catalogue, so the
obvious safe version is implemented and listed here (per the P1 task):

- **computer_settings volume set** — Windows has no stdlib volume API;
  the tool does volume up/down/mute via media keys and says plainly
  that an exact % needs an extra tool.
- **startup_manager enable (Windows)** — re-adding a Run-key value
  needs the exe path; the tool refuses and explains instead of guessing.
- **send_message** — no provider is configured, so it refuses plainly.
  Wiring a provider (WhatsApp/Telegram API) is a P2+ task with the
  user's credentials in the secure store, never in chat.
- **flight_finder** — opens Google Flights; no fare scraping.
- **browser_control click/type** — needs Playwright; the full session
  wiring is deferred to the Windows test pass (P3).

## Front + auth (2026-12-05 evening)

No tool was added or removed here — still 29 tools + 11 plugins = 40.
What changed is the front and the first-run flow (see `README.md`
and `VERIFICATION.md` for the full story):

- The front is the Stonic layout, rebuilt 2026-12-06 (Muhammad's
  order, "is tarah ka ho complete"): YOUR WORLD dotted globe + 3
  daily picks, rail MEMORY / SKILLS / CHARACTER / SETTING (REPORT
  lives in Visual Hub / NOTES), smoky figure panel — an original
  silhouette drawn in code, driven by the **real audio level** (RMS
  per 100 ms), not randomly — with TERMINATE + PUSH-TO-TALK below
  it, Visual Hub with 4 suggestions, VOICE / NOTES board, and a
  Nova Remote call screen. Font is Inter everywhere.
- The app now starts with a local auth window — **Sign-up ONLY on
  first run** (First Name, Last Name, Country, About, Email,
  Password) → **Log in** (Email + Password only, exact errors:
  "Incorrect email" / "Incorrect password" /
  "Email and password incorrect") → **Gemini API key** (encrypted
  in the keystore). The dashboard is never shown before auth, and
  wrong credentials never open it.
- **Password reset, real email only:** the reset email is sent by
  Supabase Auth when Supabase is configured, or by SMTP (sender
  Gmail + Google App Password) otherwise. With neither set up, no
  email can be sent and the reset screen says so plainly. No code
  is ever shown on screen.
  Never claim an email was sent when it was not.
