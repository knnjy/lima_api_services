
create or replace function public.create_farm(
  p_farm_name text,
  p_province  text,
  p_city      text,
  p_address   text default null
) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid     uuid := auth.uid();
  v_role_id smallint;
  v_farm    public.farm;
  v_member  public.farm_membership;
begin
  if v_uid is null then
    raise exception 'Not authenticated' using errcode = '28000';
  end if;

  select r.role_id into v_role_id
    from public.role r
   where lower(r.role_name) = 'owner';

  if v_role_id is null then
    raise exception 'Owner role is missing from public.role';
  end if;

  insert into public.farm (farm_name, province, city_municipality, address_line, created_by)
  values (p_farm_name, p_province, p_city, p_address, v_uid)
  returning * into v_farm;

  insert into public.farm_membership (user_id, farm_id, role_id, status, joined_at)
  values (v_uid, v_farm.farm_id, v_role_id, 'active', now())
  returning * into v_member;

  return jsonb_build_object(
    'farm',       to_jsonb(v_farm),
    'membership', to_jsonb(v_member)
  );
end $$;

revoke execute on function public.create_farm(text, text, text, text) from public, anon;
grant  execute on function public.create_farm(text, text, text, text) to authenticated;




select p.oid::regprocedure          as function,
       pg_get_userbyid(p.proowner)  as function_owner,
       p.prosecdef                  as security_definer,
       p.proconfig                  as settings
from pg_proc p
where p.pronamespace = 'public'::regnamespace
  and p.proname = 'create_farm';


-- FARM UPDATE
drop policy if exists farm_update on public.farm;
create policy farm_update on public.farm
  for update to authenticated
  using      (public.has_farm_role(farm_id, array['Owner']))
  with check (public.has_farm_role(farm_id, array['Owner']));

-- Only these columns can be changed through the API
revoke update on public.farm from authenticated;
grant  update (farm_name, province, city_municipality, address_line, is_active)
  on public.farm to authenticated;