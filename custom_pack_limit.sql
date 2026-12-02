-- =====================================================================
-- VentureIQ: "2 free Custom Content Packs, then paid" -- Supabase setup
-- This is separate from starter_pack_limit.sql (the Starter Pack has its own
-- balance). Run this whole file ONCE in Supabase > SQL Editor. It is safe to re-run.
--
-- How it works
--   * Each person gets a balance row: how many free Custom Content Packs they've used and
--     how many paid packs they've bought.
--   * People CANNOT read or change that table directly (no policies, no grants).
--   * They can only call two small functions. The functions look up who is
--     asking from their login (auth.uid()), so nobody can use or check
--     someone else's balance, and nobody can choose their own limit.
--   * To change the free limit, change "free_limit" (2) in BOTH functions below
--     and FREE_CUSTOM_PACKS in app.py.
-- =====================================================================

-- 1) The balance table --------------------------------------------------
create table if not exists public.custom_pack_credits (
  user_id      uuid primary key references auth.users (id) on delete cascade,
  free_used    integer     not null default 0 check (free_used >= 0),
  paid_credits integer     not null default 0 check (paid_credits >= 0),
  updated_at   timestamptz not null default now()
);

alter table public.custom_pack_credits enable row level security;
-- No policies on purpose: with row-level security on and no policies, signed-in
-- users cannot see or change any rows. Only the functions below can.
revoke all on public.custom_pack_credits from anon, authenticated;

-- 2) Read the current person's balance ------------------------------------
create or replace function public.custom_pack_status()
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  free_limit constant integer := 2;
  uid uuid := auth.uid();
  c   public.custom_pack_credits%rowtype;
begin
  if uid is null then
    return jsonb_build_object('signed_in', false);
  end if;

  select * into c from public.custom_pack_credits where user_id = uid;
  if not found then
    c.free_used    := 0;
    c.paid_credits := 0;
  end if;

  return jsonb_build_object(
    'signed_in',    true,
    'free_limit',   free_limit,
    'free_used',    c.free_used,
    'free_left',    greatest(free_limit - c.free_used, 0),
    'paid_credits', c.paid_credits,
    'can_generate', (c.free_used < free_limit) or (c.paid_credits > 0)
  );
end;
$$;

-- 3) Use up one pack: free first, then paid; refuse when there are none ------
create or replace function public.use_custom_pack()
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  free_limit constant integer := 2;
  uid     uuid := auth.uid();
  c       public.custom_pack_credits%rowtype;
  outcome text;
begin
  if uid is null then
    return jsonb_build_object('result', 'not_signed_in');
  end if;

  insert into public.custom_pack_credits (user_id) values (uid)
  on conflict (user_id) do nothing;

  -- Lock this person's row so two tabs can't both use the same last pack.
  select * into c from public.custom_pack_credits where user_id = uid for update;

  if c.free_used < free_limit then
    update public.custom_pack_credits
       set free_used = free_used + 1, updated_at = now()
     where user_id = uid;
    outcome := 'free';
  elsif c.paid_credits > 0 then
    update public.custom_pack_credits
       set paid_credits = paid_credits - 1, updated_at = now()
     where user_id = uid;
    outcome := 'paid';
  else
    outcome := 'blocked';
  end if;

  select * into c from public.custom_pack_credits where user_id = uid;

  return jsonb_build_object(
    'result',       outcome,
    'free_left',    greatest(free_limit - c.free_used, 0),
    'paid_credits', c.paid_credits
  );
end;
$$;

-- 4) Only signed-in people may call the functions -------------------------
revoke all on function public.custom_pack_status() from public, anon;
revoke all on function public.use_custom_pack()    from public, anon;
grant execute on function public.custom_pack_status() to authenticated;
grant execute on function public.use_custom_pack()    to authenticated;


-- =====================================================================
-- QUICK CHECKS (run these on their own after the script above)
--
--   select public.custom_pack_status();
--     -> should return {"signed_in": false}
--        (the SQL editor isn't signed in as a user, so that is correct)
--
--   select * from public.custom_pack_credits;
--     -> should return no rows yet (it fills up as people make packs)
-- =====================================================================


-- =====================================================================
-- ADDING A PAID PACK AFTER SOMEONE PAYS  (do this by hand for now)
-- Confirm the payment in Stripe first, then run this with the buyer's
-- email (it must match the email they signed in to VentureIQ with).
-- Run it once per $12 payment: each run adds one pack. If it says "0 rows" or
-- INSERT 0 0, the email didn't match anyone, so check the spelling.
--
--   insert into public.custom_pack_credits as c (user_id, paid_credits)
--   select id, 1 from auth.users where lower(email) = lower('buyer@example.com')
--   on conflict (user_id) do update
--     set paid_credits = c.paid_credits + 1, updated_at = now();
--
-- To see someone's balance:
--
--   select u.email, c.free_used, c.paid_credits
--   from public.custom_pack_credits c join auth.users u on u.id = c.user_id
--   order by c.updated_at desc;
-- =====================================================================


-- =====================================================================
-- TO UNDO EVERYTHING (only if you want to remove the feature):
--
--   drop function if exists public.use_custom_pack();
--   drop function if exists public.custom_pack_status();
--   drop table    if exists public.custom_pack_credits;
-- =====================================================================
