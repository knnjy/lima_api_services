alter table public.farm
  add column if not exists is_deleted boolean;

update public.farm
set is_deleted = false
where is_deleted is null;

alter table public.farm
  alter column is_deleted set default false,
  alter column is_deleted set not null;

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
    join public.farm f on f.farm_id = m.farm_id
    where m.farm_id = p_farm_id
      and m.user_id = (select auth.uid())
      and m.status = 'active'
      and f.is_deleted = false
  );
$$;

create or replace function public.has_farm_role(
  p_farm_id uuid,
  p_roles text[]
)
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
    join public.farm f on f.farm_id = m.farm_id
    where m.farm_id = p_farm_id
      and m.user_id = (select auth.uid())
      and m.status = 'active'
      and f.is_deleted = false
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
    join public.farm f on f.farm_id = me.farm_id
    where me.user_id = (select auth.uid())
      and me.status = 'active'
      and them.user_id = p_user_id
      and them.status = 'active'
      and f.is_deleted = false
  );
$$;

create or replace function public.is_farm_owner(p_farm_id uuid)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from public.farm_membership m
    join public.farm f on f.farm_id = m.farm_id
    where m.farm_id = p_farm_id
      and m.user_id = (select auth.uid())
      and m.status = 'active'
      and m.role_id = 1
      and f.is_deleted = false
  );
$$;

create or replace function public.my_membership_id(p_farm_id uuid)
returns uuid
language sql
stable
security definer
set search_path = ''
as $$
  select m.id
  from public.farm_membership m
  join public.farm f on f.farm_id = m.farm_id
  where m.farm_id = p_farm_id
    and m.user_id = (select auth.uid())
    and m.status = 'active'
    and f.is_deleted = false
  limit 1;
$$;

revoke execute on function public.is_farm_member(uuid) from public, anon;
revoke execute on function public.has_farm_role(uuid, text[]) from public, anon;
revoke execute on function public.shares_farm_with(uuid) from public, anon;
revoke execute on function public.is_farm_owner(uuid) from public, anon;
revoke execute on function public.my_membership_id(uuid) from public, anon;
grant execute on function public.is_farm_member(uuid) to authenticated;
grant execute on function public.has_farm_role(uuid, text[]) to authenticated;
grant execute on function public.shares_farm_with(uuid) to authenticated;
grant execute on function public.is_farm_owner(uuid) to authenticated;
grant execute on function public.my_membership_id(uuid) to authenticated;

create or replace function public.guard_membership()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if tg_op = 'UPDATE'
     and (new.user_id <> old.user_id or new.farm_id <> old.farm_id) then
    raise exception 'user_id and farm_id of a membership cannot be changed';
  end if;

  if old.role_id = 1
     and old.status = 'active'
     and (tg_op = 'DELETE' or new.role_id <> 1 or new.status <> 'active')
     and exists (
       select 1
       from public.farm f
       where f.farm_id = old.farm_id
         and f.is_deleted = false
     )
     and not exists (
       select 1
       from public.farm_membership m
       where m.farm_id = old.farm_id
         and m.role_id = 1
         and m.status = 'active'
         and m.id <> old.id
     ) then
    raise exception 'A farm must keep at least one active Owner';
  end if;

  if tg_op = 'DELETE' then
    return old;
  end if;
  return new;
end;
$$;

create or replace function public.get_invited_farm_name(p_farm_id uuid)
returns table (farm_name text)
language sql
stable
security definer
set search_path = ''
as $$
  select f.farm_name::text
  from public.farm f
  where f.farm_id = p_farm_id
    and f.is_deleted = false
    and auth.uid() is not null
    and exists (
      select 1
      from public.farm_invitation i
      where i.farm_id = f.farm_id
        and pg_catalog.lower(pg_catalog.btrim(i.email))
            = pg_catalog.lower(
                pg_catalog.btrim(auth.jwt() ->> 'email')
            )
    )
  limit 1;
$$;

revoke all on function public.get_invited_farm_name(uuid) from public, anon;
grant execute on function public.get_invited_farm_name(uuid) to authenticated;

create or replace function public.delete_farm(p_farm_id uuid)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_user_id uuid := auth.uid();
begin
  if v_user_id is null then
    raise exception 'Not authenticated' using errcode = '28000';
  end if;

  perform 1
  from public.farm f
  where f.farm_id = p_farm_id
    and f.is_deleted = false
  for update;

  if not found then
    raise exception 'Farm not found' using errcode = 'P0002';
  end if;

  if not exists (
    select 1
    from public.farm_membership m
    where m.farm_id = p_farm_id
      and m.user_id = v_user_id
      and m.role_id = 1
      and m.status = 'active'
  ) then
    raise exception 'Only farm owners can delete this farm'
      using errcode = '28000';
  end if;

  update public.farm
  set is_deleted = true,
      is_active = false
  where farm_id = p_farm_id;

  update public.farm_invitation
  set status = 'cancelled'
  where farm_id = p_farm_id
    and status = 'pending';

  update public.farm_membership
  set status = 'removed'
  where farm_id = p_farm_id
    and status = 'active';

  return jsonb_build_object(
    'action', 'deactivated',
    'farm_id', p_farm_id
  );
end;
$$;

revoke all on function public.delete_farm(uuid) from public, anon;
grant execute on function public.delete_farm(uuid) to authenticated;
