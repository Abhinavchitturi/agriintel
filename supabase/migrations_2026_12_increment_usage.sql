-- Run once in the Supabase SQL editor on an existing database.
-- (Fresh databases get this from schema.sql.)

-- ─────────────────────────────────────────
-- ATOMIC USAGE INCREMENT
-- One round-trip instead of select-then-update, and no lost updates when two
-- tabs send at once. Runs as the caller, so RLS still applies (auth.uid()).
-- ─────────────────────────────────────────
create or replace function public.increment_usage(p_plan text, p_cost int, p_reset_hours int)
returns integer
language plpgsql
security invoker
set search_path = public
as $$
declare
  new_count integer;
begin
  insert into public.usage as u (user_id, plan, count, window_start, updated_at)
  values (auth.uid(), p_plan, p_cost, now(), now())
  on conflict (user_id, plan) do update
    set count = case
          when u.window_start < now() - make_interval(hours => p_reset_hours) then p_cost
          else u.count + p_cost
        end,
        window_start = case
          when u.window_start < now() - make_interval(hours => p_reset_hours) then now()
          else u.window_start
        end,
        updated_at = now()
  returning count into new_count;
  return new_count;
end;
$$;

grant execute on function public.increment_usage(text, int, int) to authenticated;

-- Profiles trigger: pin search_path (Supabase security advisor) — same body as above.
alter function public.handle_new_user() set search_path = public;
