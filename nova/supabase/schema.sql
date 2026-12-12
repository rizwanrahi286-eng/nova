-- Nova — Supabase schema (P2 PREP ONLY)
--
-- This file is NOT applied anywhere yet: no Supabase project exists.
-- When Muhammad creates the project (steps in SUPABASE_SETUP.md), run
-- this whole file once in the Supabase SQL editor. It creates the three
-- tables from the plan, with Row-Level Security so every user can only
-- read/write their OWN rows (policies on auth.uid()).
--
-- What is NEVER in the cloud: the Gemini API key (encrypted, local
-- only) and any file content from the user's machine.

-- ── profiles ─────────────────────────────────────────────────────────────
create table if not exists public.profiles (
    user_id    uuid primary key references auth.users (id) on delete cascade,
    first_name text not null default '',
    last_name  text not null default '',
    about      text not null default '',
    language   text not null default 'auto'
               check (language in ('auto', 'en', 'roman_urdu', 'sindhi')),
    timezone   text not null default '',
    updated_at timestamptz not null default now()
);

-- ── user_memory ──────────────────────────────────────────────────────────
create table if not exists public.user_memory (
    id         bigint generated always as identity primary key,
    user_id    uuid not null references auth.users (id) on delete cascade,
    category   text not null
               check (category in ('identity', 'preferences', 'projects',
                                   'relationships', 'wishes', 'notes')),
    key        text not null,
    value      text not null,
    updated_at timestamptz not null default now(),
    unique (user_id, category, key)
);
create index if not exists idx_user_memory_user
    on public.user_memory (user_id);

-- ── daily_runs ───────────────────────────────────────────────────────────
create table if not exists public.daily_runs (
    id         bigint generated always as identity primary key,
    user_id    uuid not null references auth.users (id) on delete cascade,
    job        text not null,
    run_at     timestamptz not null default now(),
    ok         boolean not null,
    detail     text not null default ''
);
create index if not exists idx_daily_runs_user_time
    on public.daily_runs (user_id, run_at desc);

-- ── Row-Level Security: every row owned by its user ──────────────────────
alter table public.profiles   enable row level security;
alter table public.user_memory enable row level security;
alter table public.daily_runs  enable row level security;

-- profiles: a user reads/writes only their own profile row.
drop policy if exists "own profile" on public.profiles;
create policy "own profile" on public.profiles
    for all using (auth.uid() = user_id)
    with check (auth.uid() = user_id);

-- user_memory: a user reads/writes only their own memory rows.
drop policy if exists "own memory" on public.user_memory;
create policy "own memory" on public.user_memory
    for all using (auth.uid() = user_id)
    with check (auth.uid() = user_id);

-- daily_runs: a user reads/writes only their own run log.
drop policy if exists "own daily runs" on public.daily_runs;
create policy "own daily runs" on public.daily_runs
    for all using (auth.uid() = user_id)
    with check (auth.uid() = user_id);

-- ── updated_at maintenance ───────────────────────────────────────────────
create or replace function public.touch_updated_at()
returns trigger language plpgsql as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists trg_profiles_touch on public.profiles;
create trigger trg_profiles_touch
    before update on public.profiles
    for each row execute function public.touch_updated_at();

drop trigger if exists trg_memory_touch on public.user_memory;
create trigger trg_memory_touch
    before update on public.user_memory
    for each row execute function public.touch_updated_at();
