# Nova — Supabase setup (P2 — do this when Muhammad gives the go-ahead)

**Status: NOT DONE. No Supabase project exists.** Nothing below has been
run. This file is the exact steps + the exact credentials needed, so P2
is a checklist, not a research task.

## What Muhammad must do (or approve)

1. **Create a Supabase account + project** at https://supabase.com
   (free tier: 50,000 monthly active users, 500 MB database — enough
   for launch; limits stated honestly).
   - Project name: `nova` (or any name).
   - Region: pick the closest (e.g. Singapore / Mumbai for Pakistan).
   - Database password: choose a strong one and keep it in a password
     manager — Nova never needs it, but the project owner does.
2. **Run the schema**: in the Supabase dashboard → SQL Editor → New
   query → paste the whole contents of `nova/supabase/schema.sql` →
   Run. It creates `profiles`, `user_memory`, `daily_runs` with
   Row-Level Security (every user only sees their own rows).
3. **Enable email auth**: Authentication → Providers → Email → enabled.
   (Password reset via email works out of the box; magic link is
   optional and off by default.)
4. **Give Muse the two values** — paste them in chat, or (when the P2
   settings screen lands — **it does not exist yet**) enter them in
   Nova Settings → Supabase. Until that screen exists, the values live
   in Nova's `config.json` under `supabase.url` and
   `supabase.anon_key` (Muse puts them there; the file holds no
   secrets — the anon key is public by design):
   - **Project URL** — e.g. `https://abcdefghijklm.supabase.co`
     (Settings → API → Project URL)
   - **anon public key** — the `anon` / `public` key from Settings → API.
     **NEVER the `service_role` key** — that key bypasses RLS and must
     never be put in the app.

## What it costs (free tier — verified 2026-12-05)

- **$0.** Free plan: 50,000 monthly active users, 500 MB database,
  5 GB egress, 1 GB file storage, max 2 active free projects.
- **Two honest catches:** (1) a free project is **paused after 1 week
  of inactivity** — it stops responding until you restore it from the
  dashboard (free, restorable for up to 1 year); a few user requests a
  day keep it awake, and Supabase emails a warning ~1 week before.
  (2) Without a custom SMTP server, Supabase Auth sends at most
  **2 emails per hour** (sign-up confirmations, password resets).
- No credit card is needed for the free tier.

## What it does NOT do

- The Gemini API key is **never** synced — encrypted, local only.
- No file content from the user's machine ever goes to the cloud.
- Creating the project does **not** give Muse or Nova your Supabase
  password, your database password, or the `service_role` key.

## Track C verification (2026-12-05 — real tests, not a review)

**Schema — VERIFIED against a real PostgreSQL** (scratch server on the
VM, with Supabase's `auth.users` + `auth.uid()` stubbed): `schema.sql`
runs clean, is idempotent (re-run OK), creates all 3 tables, both
indexes, both `updated_at` triggers, RLS on all 3 tables, all 3
policies. RLS behaviour tested as a non-superuser with two users:
user B sees **zero** of user A's rows, B inserting as A is blocked
(`row-level security policy` violation), CHECK constraints reject bad
`category`/`language`, upserts work, `updated_at` trigger bumps on
update, deleting a user cascades their rows away. **One untested
corner:** the foreign key to `auth.users` was never isolated — the RLS
policy blocked the ghost-user insert first. The FK exists in the DDL;
on the real project it is enforced by Supabase itself.

**Sync code — 4 real bugs found in `nova/supabase/auth.py` (NOT fixed
here — fix before P2 goes live):**
1. **CRITICAL — upserts will 409.** `save_profile` / `push_memory`
   send `?on_conflict=…` but never send the `Prefer:
   resolution=merge-duplicates` header PostgREST requires for upsert.
   First save works; every repeat save/sync fails with 409 Conflict.
   Fix: add the Prefer header in `_request` (or a `prefer=` param).
2. **Token refresh missing.** `_store_session` keeps only
   `access_token` and drops `refresh_token`; Supabase JWTs expire after
   ~1 hour, so sync dies an hour after sign-in until the user logs in
   again. Fix: store the refresh token and refresh on 401.
3. **Watermark timezone bug.** `sync()` stamps the watermark with naive
   local time (`datetime.now()`). On a Pakistan laptop (UTC+5) that is
   5 hours ahead of the server's UTC `updated_at`, so server rows
   changed in the last 5 hours are missed on pull. Fix: use
   `datetime.now(timezone.utc)`.
4. **"Newer wins" is not implemented.** The docstring promises
   conflict resolution by `updated_at` with logging; the code does
   neither — pull overwrites local unconditionally, push overwrites
   server unconditionally, nothing is logged. Fix or correct the
   docstring.
   Smaller gaps: no pagination / 1,000-row cap on both directions
   (PostgREST default max rows); one bad row aborts the whole sync
   (no per-row try/except); local store is keyed `user_id="local"`, so
   two cloud accounts on one machine would mix local rows; no
   auto-created profile row on sign-up (first `save_profile` must be
   called explicitly); deletes never sync down/up.
   **Not wired yet:** nothing in `agent.py` or `gui/` instantiates
   `SupabaseClient`/`SyncEngine`, and there is no Supabase settings
   screen — only status text saying "not set up (P2)". Offline
   behaviour verified live: sign-in/sync with no network raise a clear
   `SupabaseError` and local data is untouched.
   **No Supabase connector exists** in this environment (searched:
   supabase / supabase auth / supabase postgres — no matches), so
   there is no connect flow to prepare; the project can only be
   created from Muhammad's own Supabase account.

## What Nova does with them

- `nova/supabase/auth.py` — `SupabaseClient` (sign up / sign in /
  password reset via email) and `SyncEngine` (local-first sync:
  SQLite on the device is the source of truth; sync pushes local rows
  and pulls newer server rows; conflicts resolve by `updated_at`).
- Login works **local-first today**: the local account
  (`nova/gui/overlays.py` → `LocalAccount`, scrypt-hashed password)
  works with no cloud at all. When the Supabase values above are
  entered, the same login screen offers cloud sign-in and sync.
- The Gemini API key is **never** synced — encrypted, local only.

## How P2 is verified (acceptance test)

1. Create two test accounts (e.g. `test1@…`, `test2@…`).
2. Each saves a different memory fact.
3. Each account's MEMORY overlay shows **only its own facts** — if
   either sees the other's fact, RLS is broken and P2 is not done.
4. Turn off the network: login + local memory still work (local-first).
5. Turn it back on: sync runs, both accounts' data is intact.
