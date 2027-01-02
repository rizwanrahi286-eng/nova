# Nova Changelog

## v0.33.0 — 2027-01-02 (Day 27 daily upgrade)
- **DSP Hotword Engine (new `hotword_dsp` plugin, 35th plugin,
  64 tools+plugins):** Research verified live — openWakeWord
  (Apache-2.0) mainstream on-device wake: 16 kHz/80 ms frames,
  0-1 score, custom phrase synthetic Piper speech + near-miss
  negatives se train, target <0.5 galat jagna/hour. Nova ka apna
  detection core: threshold 0.30-0.90 tunable, 2 lagataar frames
  spike guard, 2s refractory (aik 'Hey Nova' aik dafa), model
  .onnx/.tflite validation (secret path/bari file refused),
  opt-in OFF default, sirf scores — audio kabhi save/log/send
  nahi. Commands: 'hotword status/on/off/threshold 0.6/model
  lagao <path>/test 0.2 0.8 0.9/plan' (apna model banane ka pura
  recipe). Honest: engine (pip install openwakeword) + trained
  hey_nova model lagne tak DSP listening active nahi — 'Hey
  Nova' transcript wake (Day 4/18) waise hi chalta hai, status
  sach batata hai. Kisi aur ka public 'Hey Nova' model bundle
  nahi kiya.
- Tests test_hotword_dsp 9/9 + regression (stale counts 35).
  Screenshots day27-dsp-hotword.png + -1366.png inspected.

## v0.32.0 — 2027-01-01 (Day 26 daily upgrade)
- **Keyword Watch Extension Filter (existing `keyword_watch`
  plugin extended, 34 plugins / 63 tools+plugins barqarar):**
  Research verified live — Glean task agents (17 Dec 2026)
  content triggers filters (sender/subject/channel/project) se
  narrow hote hain. Nova folder watch har text type scan karti
  thi; ab 'sirf .txt .md files mein' / 'only .txt, .md files' /
  'ext:txt,md' se sirf chuni types scan, baaki ignore (parhi hi
  nahi jati). Baseline/fire/list sab filter ke saath; ignored
  type mein naya keyword kabhi fire nahi; blocked binary/secret
  extensions (.exe/.env/.key waghera) plain refusal; single-file
  watch filter se match na kare to refusal; bina filter purana
  behaviour. Sirf ginti save, content kabhi nahi; chain Send
  phir bhi Safety Guard approval.
- Tests test_keyword_extension_filter 9/9 + keyword/folder
  regression pass (stale plugin count 33->34 theek).
  Screenshots day26-keyword-extension-filter.png + -1366.png
  inspected (v0.32.0, LISTENING, filter saaf).
- Note: raat wala roka gaya v0.32 kaam is release mein NAHI —
  ye sirf extension filter hai.

## v0.31.0 — 2026-12-31 (Day 25, Muhammad order 18:26 PKT)
- **Home Dashboard (new `home_dashboard` plugin, 34th plugin,
  63 tools+plugins):** local-first home screen khayal apne code
  mein — greeting (waqt ke hisaab se), urgent strip (pending
  approval/inbox sawal/overdue), Top-3 focus, agenda timeline
  (routines + aaj due), background activity panel (inbox
  working + team working/faisla), team faisla pending warning.
  GUI HomeDashboardWidget board chat mein, commands
  'home dashboard'/'home screen'/'dashboard dikhao'.
- **Notes Summary + Follow-up Flagger:** 'notes summary:
  <notes>' — local extractive khulasa (model ho to us se,
  warna bhi chalta hai) aur follow-up wali lines keyword scan
  se alag flag. Koi cloud claim nahi, kuch send nahi hota.
- Tests test_home_dashboard 7/7 + team/morning/proactive/
  persona/trace regression pass. Screenshots
  day25-home-dashboard.png + -1366.png inspected.
- **GitHub push dobara khula:** Muhammad ne 2026-12-31 18:26
  PKT kaha push us ne nahi roka — acha kaam push kar do.
  v0.13.0–v0.31.0 pehli dafa GitHub par ja raha hai.

## v0.30.0 — 2026-12-31 (Day 24, Muhammad order 13:28 PKT)
- **7-Agent Team Board:** Weblitex 7-agent team (CEO, Product
  Manager, Designer, Developer, Tester, Marketer, Support)
  Nova board se jod di — Persona Hub mein team_board/
  agent_update/team_approve/team_reject actions, halat local
  JSON mein (intezar/working/done/faisla_chahiye), pehli dafa
  sample run se seed (sach label). CEO faisla pending ho to
  approval gate: 'team approve'/'team reject' ke baghair kuch
  aage nahi; approve par Developer working ho jata hai.
  GUI TeamCardsWidget cards board chat mein, commands
  'team dikhao'/'agent status'/'team board'. Tests
  test_team_board 6/6 + persona/morning/trace/proactive/
  nova_clean regression pass. Screenshots
  day24-team-board.png + -1366.png inspected (v0.30.0,
  LISTENING, saat cards + approval gate saaf). GitHub
  push/ZIP HELD (2026-12-22 order).

## v0.29.0 — 2026-12-31 (Day 23 daily upgrade)
- **Proactive Gate (new `proactive_gate` plugin, 33rd plugin,
  62 tools+plugins):** Research verified live — Dec 2026
  proactive assistants (Gemini agent 14 Dec, Dots, Duet,
  Copilot Today) subah briefing khud banate hain, urgent na
  ho to khamosh rehte hain, user plain words mein batata hai
  kitni dafa/kitna seedha bolna hai. Nova mein rundown thi
  (v0.26.0) lekin sirf maangne par — ab (1) Login rundown:
  dashboard khulne par din mein sirf aik dafa khud chat mein
  (date guard, dobara login repeat nahi). (2) Nudge policy
  teen mode: quiet (login par sirf urgent, proactive nudge
  kabhi nahi) / balanced default (poori rundown, nudge
  urgent par 4h cooldown) / active (1h cooldown); duplicate
  urgent signature cooldown mein dobara nudge nahi.
  (3) 'nudge mode quiet/balanced/active', 'login rundown
  on/off', 'proactive gate status' — persisted local JSON.
  Gate khud kuch send/delete/pay nahi karti, approval
  consume nahi karti; sirf local records, cloud claim nahi.
  Tests test_proactive_gate 8/8 + regression (morning/
  persona/trace/routines/safety/inbox/front/evidence/
  nova_clean) pass, stale plugin counts 33/62 theek kiye.
  Screenshots day23-proactive-gate.png + -1366.png inspected
  (v0.29.0, LISTENING, login rundown khud aayi, overlap/cut
  nahi). GitHub push/ZIP HELD (2026-12-22 order).

## v0.28.0 — 2026-12-30 (Day 22, Kalmex reel khayal)
- **Trace View (new `trace_view` plugin, 32nd plugin,
  61 tools+plugins):** Muhammad order 2026-12-30 21:53 PKT —
  Kalmex reel (Reznikov Engineering) ke visual style aur
  features apne clean code mein: (1) Step-by-step trace —
  har model jawab ke qadam (sawal, personality/context,
  model call konsa model kitna waqt, tool/plugin qadam,
  jawab tayyar) halat done/failed/running ke saath, local
  traces.jsonl. (2) Model fallback — pehla model
  (gemini-3.5-flash-lite) fail ho to dusra
  (gemini-2.5-flash) khud sambhalta hai, red qadam +
  fallback qadam trace mein saaf, chhupa nahi. (3) Check
  view — 'trace dikhao' / 'asal mein kya kiya' / 'pichla
  jawab kaise bana' par pichli trace, 'trace list' pichli
  traces. (4) Visual — dark visualization board, glowing
  cyan nodes, connecting line, red fail node, Stonic front
  ke saath (TraceNodesWidget). (5) Evidence Guard se joda
  — trace finish par evidence log entry (outcome + proof,
  secrets redacted), dohraya system nahi. Tests
  test_trace_view 8/8 + persona/morning/evidence/front
  regression pass. Screenshots day22-trace-view.png +
  -1366.png inspected (v0.28.0, LISTENING, red qadam +
  fallback board saaf, overlap/cut nahi). GitHub push/ZIP
  HELD (2026-12-22 order).

## v0.27.0 — 2026-12-30 (Day 21, Hermes study patterns)
- **Persona Hub (new `persona_hub` plugin, 31st plugin,
  60 tools+plugins):** Nous Research Hermes Agent (MIT) study
  (clone flagged execution-risk — scan/install nahi hua, sirf
  plain-text parha; notes ~/workspace/hermes-study-notes.md)
  ke khayal apne clean code mein: (1) Personality system —
  naam (default Nova) + style butler/dost/ceo/assistant/mentor
  settings se, waqt-wali greeting style mein, model replies
  par personality_instruction asar; 'personality butler karo',
  'tumhara naam Jarvis rakho'. (2) Voice reply mode —
  always/voice_only/off, agent _say mode respect karta hai;
  'voice reply off/sirf voice/always'. (3) Skill learning ka
  mehfooz pehla hissa — aik kaam 3 dafa record ho to skill
  note PENDING banta hai, Muhammad ki approval ('skill
  approve <id>') ke baghair active kabhi nahi. (4) Team view
  board — Needs Input/Working/Done/Failed columns, pending
  approval + skill notes, agli routines; 'team view dikhao'.
  Honest: gateway platforms (phone se kaam) abhi nahi —
  security design pehle. Tests test_persona_hub 8/8 +
  relevant regression 22/22. Screenshots
  day21-persona-hub.png + -1366.png inspected (v0.27.0,
  LISTENING, butler greeting + team view saaf, overlap/cut
  nahi). GitHub push/ZIP HELD (2026-12-22 order).

## v0.26.0 — 2026-12-30 (Day 20, Morning Rundown)
- **Morning Rundown (new `morning_rundown` plugin, 30th plugin,
  59 tools+plugins):** research verified live — Google Gemini
  agent (14 Dec 2026, blog.google) subah tailored rundown deta
  hai (priorities/clashes/updates) phir quiet rehta hai jab tak
  nudge worth na ho, consequential action par approval. Nova ki
  apni rundown maujooda local records se: urgent pehle (pending
  Safety Guard approval, Agent Inbox Needs Input, overdue),
  Pulse Top-3 focus + aaj due, Inbox Working + queue, enabled
  routines ki agli 3 scheduled runs. 'morning rundown' /
  'subah ki rundown' / 'quiet check' (urgent na ho to khamosh,
  noise nahi). Routine kind 'rundown' bhi — 'routine banao: roz
  subah 8 baje morning rundown' schedule + missed catch-up ke
  saath. Rundown khud kuch send/delete/pay nahi karti, approval
  consume nahi karti; cloud inbox/calendar claim nahi.
  Tests test_morning_rundown 8/8 + relevant regression OK
  (stale plugin counts 30/59 theek). GitHub push/ZIP HELD
  (2026-12-22 order) — screenshot pehle, ZIP OK ke baad.

## v0.25.0 — 2026-12-29 (Day 19, NOCA safety patterns)
- **Evidence Guard (new `evidence_guard` plugin, 29th plugin,
  58 tools+plugins):** NVIDIA NOCA (Apache-2.0 research toolkit)
  ke safety patterns apne clean code mein — action evidence log
  (memory/evidence_log.jsonl, secrets redact), assessor saboot
  check ('kaam hua' sirf outcome=done + proof par), exact-call
  approval (ek exact action+target, single-use, 5-min expiry),
  credential isolation note. 'evidence guard status' / 'evidence
  log dikhao' routing. Tests test_evidence_guard 9/9 + regression
  77/77 OK. Screenshot day19-evidence-guard.png inspected
  (v0.25.0, LISTENING, overlap/cut nahi). GitHub push/ZIP HELD
  (2026-12-22 order).


## v0.24.0 — 2026-12-29 (Nova Front Activation + Background Presence, Daily Upgrade Day 18)
- **Muhammad ka 2026-12-27 order:** Nova ko kisi bhi app mein
  kaam karte hue "Nova" bolne par samne aana chahiye, folder
  khole/file chalaye baghair. Research verified live: Dec 2026
  desktop assistants tray/background presence rakhte hain —
  window band karne par notification area mein rehte hain, naam
  sun kar samne aate hain; on-device wake detection privacy bar
  hai (openWakeWord/Hermes docs).
- **Background Presence (default ON):** dashboard X dabane par
  Nova system tray mein hide hoti hai, quit NAHI — voice session
  chalti rehti hai. Tray menu: "Open Nova" / "Quit Nova" (asal
  quit aik click, kabhi trapped nahi). Tray na mile to close
  aam tareeqe se.
- **Front Activation (new `front_activation` plugin, 28th
  plugin, 57 tools+plugins):** final voice transcript "Hey
  Nova" / "Nova suno" / "Nova samne aao" se shuru ho to
  dashboard samne (showNormal+raise+activate), baaki command
  usi saans mein wake routing se chalti hai. Sentence ke beech
  mein "nova" trigger nahi, 3-second cooldown focus baar baar
  nahi khichta. Har activation count+time local
  (memory/front_activation.json). Commands: "front activation
  on/off/status", "background mode on/off".
- **Honest limit:** ye live voice transcript par phrase
  detection hai, alag DSP hotword model abhi nahi — Nova chal
  rahi ho (tray chalega), voice on ho, mic allowed ho tabhi
  sunegi; poori quit/mic band/laptop band = nahi sunegi.
  Windows kabhi foreground ki bajaye taskbar flash tak mehdood
  kar sakta hai.
- Tests: `tests/test_front_activation.py` (11 tests); relevant
  regression 116/116 OK (stale plugin counts 28/57 theek);
  known pre-existing test_run_report date-dependent failure
  barqarar. Screenshots `tests/shoot_front_activation.py`
  (hide -> voice call -> samne assert, 1920 + 1366,
  verify-stonic-front). GitHub push/release + ZIP HELD
  (2026-12-22 order barqarar, GitHub abhi v0.12.0) —
  screenshot pehle, ZIP Muhammad ke OK ke baad.

## v0.23.0 — 2026-12-28 (Nova Keyword Watch Folder Mode, Daily Upgrade Day 17)
- **Keyword Watch folder mode** (existing `keyword_watch`
  plugin extended, still 27 plugins / 56 tools+plugins):
  "keyword watch banao: jab folder 'D:\\orders' mein 'urgent'
  aaye to reminder naya urgent order aaya" — ab aik file ki
  bajaye poora folder watch hota hai. Folder ki top-level
  text files (max 50) ki kul keyword ginti baseline hai;
  nayi file ya kisi file mein naya occurrence = aik fire
  (+N labelled), purana kabhi fire nahi, dobara check khamosh.
- **Privacy barqarar:** sirf kul ginti save hoti hai, content
  kabhi save/log/show nahi. Secret-jaisi naam wali, binary
  aur 2 MB se bari files skip (ginti mein nahi, reply mein
  skip count saaf). Sub-folders scan NAHI hote — honest limit
  create reply mein likha hai. Khaali/text-file-bina folder
  plain refusal, watch nahi banta.
- **Actions wohi teen:** reminder / Pulse check-in / Task
  Chain — chain ka Send folder fire par bhi Safety Guard
  approval mangega. Pause/resume (resume folder re-baseline,
  late fire nahi), delete/list/history mein folder label,
  check-in par fire, Run Report mein shamil. Agent routing
  mein "folder watch" alias add.
- Tests: `tests/test_keyword_folder_watch.py` (8 tests);
  relevant regression 34/34 OK. Known pre-existing failure
  barqarar: test_run_report 1 date-dependent (25 Dec seed).
  Screenshots `tests/shoot_keyword_folder_watch.py` (1920 +
  1366, verify-stonic-front). GitHub push/release nahi
  (2026-12-22 order barqarar) — screenshot pehle, ZIP
  Muhammad ke OK ke baad.

## v0.22.0 — 2026-12-27 (Nova Routine Suggestions, Daily Upgrade Day 16)
- **Nova Routine Suggestions** (new `routine_suggestions`
  plugin, 27th plugin, 56 tools+plugins): Nova sirf maujooda
  local records parh kar **evidence-based routine mashware**
  deti hai — "routine mashwara" / "routine suggestions".
  Har mashware ke saath wajah (evidence) saaf likhi hoti hai,
  guess kabhi nahi, koi naya data collect nahi hota.
- **Chaaron mashware:** (1) koi Pulse routine nahi to roz
  subah 9 baje Pulse check-in; (2) koi shaam report reminder
  nahi to roz shaam 8 baje 'nova report' reminder; (3) Chain
  Template jo >=2 dafa chala ho aur uski template automation
  na ho to usay schedule karne ka mashwara exact command ke
  saath (values ke placeholders samet); (4) Prompt App
  maujood ho to us ke liye roz subah 10 baje reminder.
- **Suggest-only pakka:** mashwara dekhne se kuch create nahi
  hota. "mashwara 1 accept karo" sirf SAFE pulse/reminder
  routine banata hai (routines.create_routine ke zariye),
  duplicate guard ke saath — pehle se hai to dobara nahi.
  Template/chain wala mashwara accept par bhi auto-schedule
  NAHI hota — values user dega, exact command user chalaye
  ga. "mashwara 1 dismiss karo" persisted hai — dismissed
  mashwara dobara kabhi nahi aata. "suggestions history"
  accept/dismiss ka record dikhata hai.
- **Routing:** agent.py mein suggestions block generic
  routine block se PEHLE hai taake 'routine mashwara' hijack
  na ho; 'routine banao/history/list' purani routing
  barqarar.
- Tests: `tests/test_routine_suggestions.py` (10 tests);
  screenshots `tests/shoot_routine_suggestions.py` (1920 +
  1366, verify-stonic-front, inspected v0.22.0 + LISTENING,
  overlap/cut nahi). Stale plugin counts 25/26->27 aur
  55->56 theek kiye (test_nova_clean, test_ecc_plugins,
  routines/chain_templates/template_automations/
  keyword_watch/task_chains/event_triggers/
  computer_control/run_report count assertions). GitHub
  push/release nahi (2026-12-22 order barqarar) — screenshot
  pehle, ZIP Muhammad ke OK ke baad.

## v0.21.0 — 2026-12-26 (Nova Agent Inbox, Alma-inspired)
- **Nova Agent Inbox** (new `agent_inbox` plugin, 26th plugin,
  55 tools+plugins): Muhammad ke order par Alma ke features ke
  ideas Nova ke apne code mein (Alma ka code copy nahi).
  Har kaam ek inbox mein: **Needs Input sab se upar**, phir
  Working, phir Done/Failed — jawab ka wait karta kaam gum
  nahi hota.
- **Tap-to-answer choices:** sawal ke saath options
  ("inbox 1 sawal: poster bhej dun? options: Bhejo | Ruko"),
  jawab number ya lafz se ("inbox 1 jawab 1"). Default
  Approve/Reject. Jawab record hota hai — plugin khud kuch
  send/delete/pay execute nahi karta, sensitive step Safety
  Guard approval se guzrega.
- **Next-message queue:** kaam chalte hue agla instruction
  queue mein ("inbox 1 queue: phir caption likho"); kaam done
  ho to queue ka pehla instruction samne aa jata hai.
- **Prompt Apps:** roz ka command ek naam se save
  ("prompt app save karo daily report: nova report"), chalane
  par saved command wapas ("prompt app chalao daily report").
- **Export/history:** inbox + Prompt Apps JSON backup
  ("inbox export"), history aur done saaf karna.
- Honest limit: phone approval / remote screen is version mein
  nahi — laptop Nova se phone notification ka channel abhi
  nahi bana; inbox abhi Nova ke andar hai.

## v0.20.0 — 2026-12-26 (Nova Keyword Watch, Daily Upgrade Day 15)
- **Nova Keyword Watch** (new `keyword_watch` plugin, 25th
  plugin, 54 tools+plugins): content trigger — user ki chuni
  hui text file mein naya keyword occurrence aaye to reminder /
  Pulse check-in / Task Chain khud chale. "keyword watch
  banao: jab file 'D:\\orders.txt' mein 'urgent' aaye to
  reminder naya urgent order aaya", "keyword watches dikhao",
  "keyword watch check", pause/resume/delete, "keyword watch
  history" (English + Roman Urdu).
- **Baseline ginti:** create-time par keyword kitni dafa hai woh
  baseline save — purane occurrence par fire kabhi nahi, naya
  occurrence aik dafa fire (case-insensitive, +N labelled),
  dobara check khamosh; count ghat jaye to baseline chup-chaap
  neeche, dobara aane par phir fire. Resume re-baseline karta
  hai — pause ke doran aaya keyword late fire nahi hota.
- **Privacy-first:** sirf wohi file parhi jati hai jo user ne
  khud chuni ho; sirf GINTI save hoti hai — file ka content
  kabhi save, log ya dikhaya nahi jata. Secret-jaisi paths
  (.env/credentials/keys/password/token), binary files aur
  2 MB se bari files plain refusal. Chain ka Send keyword
  fire par bhi Safety Guard approval mangega.
- **Integration:** check-in ("nova check-in") par naye keyword
  fire hote hain; fires Run Report mein bhi dikhte hain
  (triggers count mein). Check Nova chalte hue ya agle
  check-in par — cloud claim nahi.
- Research basis (Dec 2026, verified live): content triggers
  mainstream — Glean task agents (17 Dec 2026) schedule YA
  content change par chalte hain approval rules ke saath;
  Nova ke Event Triggers sirf metadata dekhte thay, andar ka
  naya keyword nahi — ye plugin wahi gap bharta hai.
- Tests: `tests/test_keyword_watch.py` (10 tests); screenshots
  `tests/shoot_keyword_watch.py` (1920 + 1366,
  verify-stonic-front). Stale plugin counts 24->25 / 53->54
  theek kiye. GitHub push/release nahi (2026-12-22 order
  barqarar) — screenshot pehle, ZIP Muhammad ke OK ke baad.

## v0.19.0 — 2026-12-25 (Nova Run Report, Daily Upgrade Day 14)
- **Nova Run Report** (new `run_report` plugin, 24th plugin,
  53 tools+plugins): routines, event triggers aur template
  automations ke runs + Safety Guard approval decisions ab aik
  unified report mein — "nova report" / "aaj ki report" (aaj),
  "kal ki report" (kal), "haftay ki report" / "weekly report"
  (aakhri 7 din), "run report" / "report dikhao" bhi.
- **Summary pehle:** total runs (routines/triggers/template
  automations alag), catch-up kitne, approval par ruke /
  approve / reject / stop kitne (audit log se; demo pause ka
  double-count nahi). Phir period ke runs time order mein
  (cap 10 lines, zyada hon to "+N aur").
- **Pending approval** ho to report mein saaf dikhta hai
  (redacted) + 'approve karo'/'nahi karo' hint. **Agla
  scheduled** asal next-run helper se (active routines +
  schedule template automations); event watches ka fixed time
  nahi hota, woh count ke saath alag — guess kabhi nahi.
- **Honest + local:** koi naya data collect nahi hota, sirf
  maujooda local records (routines/triggers/automations JSON +
  audit_log.jsonl) parhe jate hain; secrets redact; khaali
  period par "is period mein koi run record nahi" + active
  automations count, fake numbers kabhi nahi. 'routine
  history' / 'nova timeline' / 'template automations history'
  aur jin commands mein 'report' sirf payload hai woh hijack
  nahi hoti.
- Research basis (Dec 2026, verified): Claude Duet morning
  brief, ChatGPT/Claude/Gemini scheduled tasks ke past-runs
  pages, Grok routines suggest karta hai khud set nahi karta —
  Nova ke paas sab pieces thay, unified report nahi thi.
- Tests: `tests/test_run_report.py` (11 tests); screenshots
  `tests/shoot_run_report.py` (1920 + 1366, verify-stonic-front).
  Stale plugin counts 23->24 / 52->53 theek kiye. GitHub
  push/release nahi (2026-12-22 order barqarar) — screenshot
  pehle, ZIP Muhammad ke OK ke baad.

## v0.17.0 — 2026-12-24 (Template Automations, Daily Upgrade Day 13)
- **Nova Template Automations** (new `template_automations`
  plugin, 23rd plugin, 52 tools+plugins): saved Chain Template
  ab schedule par bhi chalta hai ("template invoice roz subah 9
  baje chalao message=Assalamualaikum, amount=100, tax=17",
  English: "schedule template invoice daily 9am with
  message=...") aur file/folder event par bhi ("template invoice
  jab file 'D:\\orders.txt' change ho to chalao message=...",
  folder mein nayi file wala variant bhi).
- **Values create time par capture:** template ke required
  {variables} ki values automation banate waqt hi li jati hain;
  missing value ho to automation BANAYE BAGHAIR plain refusal +
  bata deta hai kaunsi value chahiye — run time par guess kabhi
  nahi. {var=default} default chal sakta hai. Secret-looking
  value (password/api key/token) aur unknown template bhi plain
  refuse, kuch schedule nahi hota.
- **Guards barqarar:** run asal Chain Templates path se hota hai —
  demo Send step schedule/event par bhi Safety Guard approval
  mangta hai (automation approval bypass nahi karti); schedule
  slot aik dafa (slot guard), missed slot agle check-in/open par
  aik dafa labelled catch-up, double-run kabhi nahi; event
  baseline snapshot + signature guard (aik change aik dafa),
  metadata only, secret paths refused; pause/resume (resume par
  event re-baseline, schedule next slot se), delete/list/history,
  run-now test (duplicate guard barqarar, 'dobara' override).
  Har create/run/pause/delete audit timeline mein, values log
  nahi hoti.
- Research basis (Dec 2026): saved workflows schedule/event par
  mainstream — ChatGPT scheduled+event tasks, Claude scheduled
  tasks, Gemini schedules/triggers; gap wahi fill-in template
  values wala hai jo Nova Day 10 se bhar raha hai, ab automation
  par bhi.
- Honest limit: automation Nova chalte hue chalti hai ya agle
  check-in/open par catch-up — cloud claim nahi. Chain demo
  desktop par chalti hai jaise templates chalti hain, asal
  desktop nahi chhuta.
- Tests: `tests/test_template_automations.py` (12 tests);
  screenshots `tests/shoot_template_automations.py` (1920 + 1366,
  verify-stonic-front). Stale plugin counts 22->23 / 51->52 theek
  kiye. GitHub push/release nahi (2026-12-22 order barqarar) —
  screenshot pehle, ZIP Muhammad ke OK ke baad.

## v0.16.1 — 2026-12-23 (Task3 fixes: profile, settings, globe, practical)
- **Fullscreen buttons removed** chatbot (VOICE/NOTES) aur Visual
  Hub dono se. Window maximise top bar mein rehta hai.
- **Notes tab responsive:** page ab scroll hoti hai, text overlap
  khatam (1366x768 / 150% DPI par bhi), labels kabhi squeeze nahi.
- **Professional custom font poori Nova:** bundled Inter app-wide
  default (settings/checkbox/combo/menu sab), JetBrains Mono
  technical text; system font kahin leak nahi hota.
- **Settings high-level redesign:** left category nav (icons) +
  settings search + right cards (title + description + toggle).
  **Edit profile Settings -> Profile mein** (naam/country/about/
  timezone, password change current-password ke saath; email login
  ID hai, change nahi hota taake log-in/reset na toote).
- **Profile system:** avatar ("M") click -> poori profile detail
  (naam, email, country, about, language, timezone, member since),
  wahan se Edit profile seedha Settings par.
- **Professional icons:** saare emoji/dingbat glyphs (hand, gear,
  phone, paperclip, mic) hata kar original painted line icons
  (`nova/gui/icons.py`) — har machine par ek jaise, crisp.
- **Gesture responsive:** Visual Hub/Gesture tabs har width par
  visible/tappable, Gesture ka asal page (honest camera/tracking
  status, gesture list, Camera settings button, scrollable).
  Hand-tracking engine abhi installed nahi — Nova ye saaf kehta
  hai, jhoot nahi bolta ke gestures chal rahe hain.
- **Your World hover:** sirf card ki ek main cyan border — title/
  summary labels par border nahi (unscoped QFrame rule bug fix).
- **Globe professional realistic:** dotted globe ki jagah asal
  textured Earth (Blue Marble), smooth ~30fps rotation, tilt,
  day/night shading, atmosphere rim, stars, Pakistan marker.
- **Practical working, no lying:** "youtube/gmail/github kholo"
  browser mein site kholta hai, "calculator/vs code/settings
  kholo" asal exe/URI chalata hai; typed command voice-live mein
  bhi code mein execute hota hai (model ke hawale nahi); focus/
  launch fail ho to honest failure, fake "khol diya" nahi;
  sensitive approval ke baad bhi "execute NAHI hua" saaf kehta
  hai jab tak exact target na mile.
- Tests: `tests/test_task3_fixes.py` (16 tests) + screenshots
  `tests/shoot_task3.py` (1920 + 1366, verify-stonic-front).
  GitHub push/release nahi (2026-12-22 order barqarar).

## v0.16.0 — 2026-12-23 (Memory Profile v2, Daily Upgrade Day 12)
- **Nova Memory Profile v2** (new `memory_profile` plugin, 22nd
  plugin, 51 tools+plugins): Smart Memory facts ab topic-wise ids ke
  saath ('memory topics'), galat fact wahin theek ('yaad theek karo
  purani -> nayi', corrections ginay jate hain), mute ('is baat ka
  zikr mat karo ...') — muted fact Context Engine ke jawabon/voice
  context mein istemal hi nahi hota, unmute se wapas; learning
  pause/resume ('memory pause/resume', paused mein Smart Memory
  kuch save nahi karta); memory health (topics/duplicates/purane
  facts); poori memory JSON export/import (duplicates skip, secrets
  refused). Sab local, kuch upload nahi, kuch invent nahi.
- Research basis (Dec 2026, verified live): ChatGPT memory summary
  correct + "Don't mention this again", Claude topic-wise editable
  memory, Gemini personal-context summary, Copilot save se pehle
  poochta hai — Nova ka jawab wahi control, local-first.
- Tests: `tests/test_memory_profile.py` (7 tests); stale plugin
  counts 21->22 / 50->51 theek kiye.
- Honest note: ye local build hai — GitHub push/release project
  final honay tak Muhammad ke 2026-12-22 order par ruka hai
  (GitHub abhi v0.12.0). Screenshot pehle, ZIP us ke OK ke baad.

## v0.15.0 — 2026-12-22 (Nova Sky rebuild + official logo 12)
- **Nova Sky proper rebuild** (`nova/gui/nova_sky.py` +
  `nova/nova_sky.py`): full-screen transparent overlay asal
  desktop ke upar, dashboard minimize ho jata hai, top-centre
  glass pill (live status + animated waveform), poori screen
  par pulsing edge glow, right side glass chat bubbles, command
  input bar, annotated cursor ring/label. States: Listening /
  Working (cyan), Approval (amber), Done (green) — pill,
  waveform aur edge glow teeno state ke rang mein. Responsive:
  har size screen geometry se scale hota hai (1366x768 aur
  1600x900 screenshot-verified).
- **Activation teeno tareeqon se**: Nova Sky button click,
  typed command, voice transcript — "Hey Nova activate Sky",
  "open Sky", "Nova Sky kholo" (task ke saath bhi, maslan
  "activate Sky aur brave kholo"). Band: "close Sky" /
  "Sky band karo" / Esc / close button, dashboard wapas.
  Parser deterministic code mein hai, model par nahi chhoda.
- **Functionality asal hai**: Sky ke andar typed/voice command
  full-computer engine tak jata hai (browser/app kholna,
  already-open detect, new-tab search, file, type, click).
  Send/delete/pay Safety Guard approval Sky ke amber card par
  rukta hai (Approve/Cancel asal buttons). Sky on ho to voice
  command double-execute nahi hota.
- **Official Nova Sky logo — option 12 "Split N"** (Muhammad ki
  pasand, 2026-12-22): Sky pill mein glowing disc ke andar,
  Nova Sky button par, aur app/window icon mein. Assets:
  `assets/nova-sky-logo*.png`, `assets/nova-sky-app-icon.png`,
  `assets/nova-sky.ico`.
- Auto-update (v0.14.0 wala fresh-open Update/Skip system)
  waisa hi hai. Honest note: auto-update popup tabhi aayega
  jab naya version GitHub par release hoga — project final
  honay tak GitHub push/release Muhammad ke order par ruka
  hai, is liye abhi koi popup nahi aayega. Ye ZIP local
  check ke liye hai.
- Tests: `tests/test_nova_sky.py` (5 tests),
  `tests/test_updater.py` (13 tests).

## v0.14.0 — 2026-12-22 (Auto-update + Full Computer + Nova Sky + Awareness + Event Triggers)
- **Auto-update** (`nova/updater.py`): check sirf Nova ke fresh
  open par hota hai (GitHub releases, rizwanrahi286-eng/nova);
  prompt kaam/session shuru hone se pehle screen par aata hai —
  chalti hui session mein popup kabhi nahi aata, peeche naya
  version aa jaye to wo agle fresh open par dikhta hai. Button
  sirf **Update / Skip**: Update par ZIP download + apply
  (progress ke saath, dashboard se pehle), phir restart prompt;
  Skip version `updates.skipped_version` mein yaad kar liya jata
  hai aur dobara nahi dikhta, us se naya version dikhega. User
  data/settings/API key kabhi overwrite nahi hote (data folder
  install se bahar + preserve list:
  config.json/.env/keystore/memory/data...), zip-slip reject,
  error par rollback, offline ho to khamoshi. Settings
  `updates.auto_check` se band ho sakta hai. CLI:
  `python run.py check-update` / `python run.py update`
  (manual check skip ko nahi maanta). Tests:
  `tests/test_updater.py` (13 tests), screenshot script
  `tests/shoot_auto_update.py`.
- **Full Computer** (`nova/full_computer.py`): "browser open
  karo" / "brave mein weblitex search karo" jaisi commands code
  mein parse hokar model se pehle execute hoti hain — model
  limit-refusal de hi nahi sakta. Browser/app pehle se khula ho
  to samne le aata hai (duplicate nahi), band ho to launch karta
  hai; new-tab search, website/file kholna, typing, click.
  Send/delete/pay Safety Guard approval par rukta hai.
  Tests: `tests/test_full_computer.py` (13 tests).
- **Awareness real engine** (`nova/awareness.py` + plugin):
  ON par local context (Nova messages + active window title
  only, koi screen content/camera/keystrokes nahi) se throttled
  suggestions; OFF = privacy mode, observed context foran clear.
  Commands: `awareness on/off/status/check`.
  Tests: `tests/test_awareness.py` (6 tests).
- **Nova Sky**: cyan pill button, top-centre control style,
  annotated demo-desktop control, Safety Guard approval
  Send/Delete par; real desktop explicit OK ke baghair untouched.
- **Dim background layers**: solid near-black background par
  wave/ribbon layers `BACKGROUND_LAYER_OPACITY = 0.25` par halki
  dikhti hain, dashboard full bright rehta hai.
- **Nova Event Triggers (Daily Upgrade Day 11) — jab kuch badle, Nova khud jaage**
  (new `event_triggers` plugin, 21st plugin, 50 tools+plugins):
  watch a local file or folder in plain words EN+Roman Urdu
  ("trigger banao: jab file 'D:\\report.txt' change ho to
  reminder report tayyar hai", "jab folder 'D:\\inbox' mein
  nayi file aaye to pulse check-in"). Baseline snapshot at
  creation so existing files never fire; a real change fires
  once (signature guard — same change never twice) at check-in
  or 'triggers check'; reminder / Pulse / Task Chain actions;
  pause/resume (resume re-baselines, no late fire) / delete /
  list / history; every fire in the audit timeline. Metadata
  only — file contents never read; secret-looking paths
  (.env/credentials/keys) refused; missing path refused plainly,
  never guessed. A chain trigger's Send still pauses for Safety
  Guard approval — an event never bypasses approval. Honest
  limit: checks run while Nova is running or at next check-in —
  no cloud claim. Research basis (verified live 2026-12-22):
  Glean task agents (17 Dec 2026) run on schedule OR content
  change (Slack/Gmail/Calendar/GitHub) with approval rules
  before sending; ChatGPT Work repeats on schedule or event.
  Tests: `tests/test_event_triggers.py` (8 tests).
  Screenshots: day11-event-triggers.png,
  day11-event-triggers-1366.png.

## v0.13.0 — 2026-12-21 (Voice Guard + Nova Sky prototype)

- Voice auto-on after login and NEVER auto-stops: unexpected
  session drop/error auto-reconnects (0.8s→8s ladder, never gives
  up). Only Stop voice button or "Stop Nova" stops it; "Hey Nova"
  turns it back on.
- Nova Sky button (cyan pill in voice row): opens annotated
  demo-desktop control with Safety Guard; real desktop stays
  gated on demo pass + explicit user OK.
- 12 background options contact sheet for Muhammad to choose;
  chosen one gets smooth light animation next.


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
