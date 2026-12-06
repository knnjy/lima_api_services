-- =====================================================================
-- Sections 8 to 13 (re-runnable)
-- Assumes steps 0-7 exist, plus your ix_* indexes, uq_invitation_pending_*
-- indexes and the trg_member_updated trigger.
-- =====================================================================

-- ---------------------------------------------------------------------
-- 8. audit_log  (universal, append-only)
--    No FK on farm_id or user_id on purpose: history must survive
--    farm and account deletion. (A set-null FK would try to UPDATE rows,
--    which the append-only trigger blocks.)
-- ---------------------------------------------------------------------
create table if not exists public.audit_log (
  log_id      bigint      generated always as identity primary key,
  farm_id     uuid,
  user_id     uuid,
  table_name  text        not null,
  record_id   text        not null,
  action      text        not null check (action in ('insert', 'update', 'delete')),
  old_values  jsonb,
  new_values  jsonb,
  created_at  timestamptz not null default now()
);

-- in case the table was created earlier with the FK
alter table public.audit_log drop constraint if exists audit_log_user_id_fkey;

-- ---------------------------------------------------------------------
-- 9. Indexes (only the ones not created earlier)
-- ---------------------------------------------------------------------
create index if not exists idx_audit_farm_time on public.audit_log (farm_id, created_at desc);
create index if not exists idx_audit_record    on public.audit_log (table_name, record_id);
create index if not exists idx_audit_user      on public.audit_log (user_id);
create index if not exists idx_farm_created_by on public.farm (created_by);

-- ---------------------------------------------------------------------
-- 10. Triggers
-- ---------------------------------------------------------------------
drop trigger if exists trg_profile_updated_at on public.profile;
create trigger trg_profile_updated_at
  before update on public.profile
  for each row execute function public.set_updated_at();

drop trigger if exists trg_preferences_updated_at on public.user_preferences;
create trigger trg_preferences_updated_at
  before update on public.user_preferences
  for each row execute function public.set_updated_at();

-- farm_membership already has trg_member_updated, so none is added here.

-- audit_log is append-only (blocks even the service role)
create or replace function public.prevent_audit_change()
returns trigger
language plpgsql
as $$
begin
  raise exception 'audit_log is append-only';
end;
$$;

drop trigger if exists trg_audit_no_update_delete on public.audit_log;
create trigger trg_audit_no_update_delete
  before update or delete on public.audit_log
  for each row execute function public.prevent_audit_change();

drop trigger if exists trg_audit_no_truncate on public.audit_log;
create trigger trg_audit_no_truncate
  before truncate on public.audit_log
  for each statement execute function public.prevent_audit_change();

-- ---------------------------------------------------------------------
-- 11. Row-level security helpers
-- ---------------------------------------------------------------------
create or replace function public.is_farm_member(p_farm_id uuid)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from public.farm_membership m
    where m.farm_id = p_farm_id
      and m.user_id = (select auth.uid())
      and m.status  = 'active'
  );
$$;

create or replace function public.has_farm_role(p_farm_id uuid, p_roles text[])
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from public.farm_membership m
    join public.role r on r.role_id = m.role_id
    where m.farm_id = p_farm_id
      and m.user_id = (select auth.uid())
      and m.status  = 'active'
      and r.role_name = any (p_roles)
  );
$$;

create or replace function public.shares_farm_with(p_user_id uuid)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from public.farm_membership me
    join public.farm_membership them on them.farm_id = me.farm_id
    where me.user_id   = (select auth.uid())
      and me.status    = 'active'
      and them.user_id = p_user_id
      and them.status  = 'active'
  );
$$;

revoke execute on function public.is_farm_member(uuid)          from public, anon;
revoke execute on function public.has_farm_role(uuid, text[])   from public, anon;
revoke execute on function public.shares_farm_with(uuid)        from public, anon;
grant  execute on function public.is_farm_member(uuid)          to authenticated;
grant  execute on function public.has_farm_role(uuid, text[])   to authenticated;
grant  execute on function public.shares_farm_with(uuid)        to authenticated;

-- ---------------------------------------------------------------------
-- 12. Enable RLS (no policy = no access)
-- ---------------------------------------------------------------------
alter table public.role             enable row level security;
alter table public.farm             enable row level security;
alter table public.profile          enable row level security;
alter table public.user_preferences enable row level security;
alter table public.farm_membership  enable row level security;
alter table public.farm_invitation  enable row level security;
alter table public.audit_log        enable row level security;

-- ---------------------------------------------------------------------
-- 13. Policies (dropped first so the script can be re-run)
-- ---------------------------------------------------------------------
drop policy if exists role_select       on public.role;
drop policy if exists farm_select       on public.farm;
drop policy if exists membership_select on public.farm_membership;
drop policy if exists invitation_select on public.farm_invitation;
drop policy if exists profile_select    on public.profile;
drop policy if exists profile_insert    on public.profile;
drop policy if exists profile_update    on public.profile;
drop policy if exists preferences_all   on public.user_preferences;
drop policy if exists audit_select      on public.audit_log;

create policy role_select on public.role
  for select to authenticated
  using (true);

create policy farm_select on public.farm
  for select to authenticated
  using (public.is_farm_member(farm_id));

create policy membership_select on public.farm_membership
  for select to authenticated
  using (user_id = (select auth.uid()) or public.is_farm_member(farm_id));

create policy invitation_select on public.farm_invitation
  for select to authenticated
  using (public.has_farm_role(farm_id, array['Owner']));

create policy profile_select on public.profile
  for select to authenticated
  using (user_id = (select auth.uid()) or public.shares_farm_with(user_id));

create policy profile_insert on public.profile
  for insert to authenticated
  with check (user_id = (select auth.uid()));

create policy profile_update on public.profile
  for update to authenticated
  using      (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

create policy preferences_all on public.user_preferences
  for all to authenticated
  using      (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

create policy audit_select on public.audit_log
  for select to authenticated
  using (public.has_farm_role(farm_id, array['Owner']));

revoke update, delete, truncate on public.audit_log from anon, authenticated;


-- Protection 1: a farm must always keep at least one active Owner,
-- and a membership can never be moved to another user or farm.
create or replace function public.guard_membership()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  if tg_op = 'UPDATE' and (new.user_id <> old.user_id or new.farm_id <> old.farm_id) then
    raise exception 'user_id and farm_id of a membership cannot be changed';
  end if;

  if old.role_id = 1 and old.status = 'active'
     and (tg_op = 'DELETE' or new.role_id <> 1 or new.status <> 'active')
     and exists (select 1 from farm where farm_id = old.farm_id)
     and not exists (
       select 1 from farm_membership
       where farm_id = old.farm_id and role_id = 1 and status = 'active' and id <> old.id
     )
  then
    raise exception 'A farm must keep at least one active Owner';
  end if;

  if tg_op = 'DELETE' then return old; end if;
  return new;
end $$;

create trigger trg_guard_membership
  before update or delete on public.farm_membership
  for each row execute function public.guard_membership();



select role_id, role_name from public.role;