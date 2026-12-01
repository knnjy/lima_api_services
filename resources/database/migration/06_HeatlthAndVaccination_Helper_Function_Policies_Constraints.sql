-- =====================================================================
-- LiMa: Health module, Row Level Security policies
-- For the Supabase SQL Editor. Run AFTER lima_health_module_v2.sql.
-- Safe to rerun (functions are replaced, policies are dropped first).
--
-- ASSUMES (from your farm_membership / role tables):
--   farm_membership(id, user_id, farm_id, role_id, status)
--   status in ('active', 'removed');  role_id 1 = owner, 2 = worker
--
-- Rules implemented
--   * Any ACTIVE member of a farm can READ that farm's health data.
--   * Any active member can INSERT observations, vaccination records and
--     treatments, but only as themselves (recorded_by / created_by must be
--     their own membership id).
--   * Owners can UPDATE anything in their farm.
--   * Workers can UPDATE only the rows they recorded themselves.
--   * Schedules (vaccination_schedule, treatment_schedule): members read,
--     owners write. Marking a schedule done by a worker goes through FastAPI.
--   * Soft delete only: there are NO delete policies, so the API cannot hard
--     delete. Deleting = update deleted_at. Read policies do not hide
--     deleted rows, so offline sync can see them; the app filters them out.
--     (Service role and the SQL Editor bypass RLS.)
--   * Catalog tables (symptom, symptom_species, vaccine, medicine) keep the
--     read-only policies from the v2 script.
--
-- NOT covered here: Storage bucket policies for observation photos, and
-- buyer / lender sharing.
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. Helper functions
--    security definer so they can read farm_membership without being
--    blocked by its own RLS. search_path is pinned for safety.
-- ---------------------------------------------------------------------

-- Is the signed-in user an active member of this farm?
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
      and m.status = 'active'
  );
$$;

-- Is the signed-in user an active OWNER (role_id = 1) of this farm?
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
    where m.farm_id = p_farm_id
      and m.user_id = (select auth.uid())
      and m.status = 'active'
      and m.role_id = 1
  );
$$;

-- The signed-in user's own ACTIVE membership id in this farm (null if none).
create or replace function public.my_membership_id(p_farm_id uuid)
returns uuid
language sql
stable
security definer
set search_path = ''
as $$
  select m.id
  from public.farm_membership m
  where m.farm_id = p_farm_id
    and m.user_id = (select auth.uid())
    and m.status = 'active'
  limit 1;
$$;

-- These are exposed as RPC by Supabase, so only signed-in users may call them.
revoke execute on function public.is_farm_member(uuid)   from public, anon;
revoke execute on function public.is_farm_owner(uuid)    from public, anon;
revoke execute on function public.my_membership_id(uuid) from public, anon;
grant  execute on function public.is_farm_member(uuid)   to authenticated;
grant  execute on function public.is_farm_owner(uuid)    to authenticated;
grant  execute on function public.my_membership_id(uuid) to authenticated;

-- ---------------------------------------------------------------------
-- 2. Member-logged tables: health_observation, vaccination_record,
--    treatment_log
--    read:   any active member
--    insert: any active member, as themselves
--    update: owner, or the member who recorded the row
-- ---------------------------------------------------------------------
do $$
declare
  r record;
begin
  for r in
    select * from (values
      ('health_observation', 'recorded_by'),
      ('vaccination_record', 'created_by'),
      ('treatment_log',      'recorded_by')
    ) as v(tbl, author_col)
  loop
    execute format('drop policy if exists %I on public.%I', r.tbl || '_select', r.tbl);
    execute format('drop policy if exists %I on public.%I', r.tbl || '_insert', r.tbl);
    execute format('drop policy if exists %I on public.%I', r.tbl || '_update', r.tbl);

    execute format(
      'create policy %I on public.%I for select to authenticated
         using (public.is_farm_member(farm_id))',
      r.tbl || '_select', r.tbl);

    execute format(
      'create policy %I on public.%I for insert to authenticated
         with check (
           public.is_farm_member(farm_id)
           and %I = public.my_membership_id(farm_id)
         )',
      r.tbl || '_insert', r.tbl, r.author_col);

    execute format(
      'create policy %I on public.%I for update to authenticated
         using (
           public.is_farm_owner(farm_id)
           or (public.is_farm_member(farm_id)
               and %I = public.my_membership_id(farm_id))
         )
         with check (
           public.is_farm_owner(farm_id)
           or (public.is_farm_member(farm_id)
               and %I = public.my_membership_id(farm_id))
         )',
      r.tbl || '_update', r.tbl, r.author_col, r.author_col);
  end loop;
end $$;

-- ---------------------------------------------------------------------
-- 3. Schedules: vaccination_schedule, treatment_schedule
--    read:   any active member (workers see reminders)
--    insert: owner only, as themselves
--    update: owner only
-- ---------------------------------------------------------------------
do $$
declare
  t text;
begin
  foreach t in array array['vaccination_schedule', 'treatment_schedule']
  loop
    execute format('drop policy if exists %I on public.%I', t || '_select', t);
    execute format('drop policy if exists %I on public.%I', t || '_insert', t);
    execute format('drop policy if exists %I on public.%I', t || '_update', t);

    execute format(
      'create policy %I on public.%I for select to authenticated
         using (public.is_farm_member(farm_id))',
      t || '_select', t);

    execute format(
      'create policy %I on public.%I for insert to authenticated
         with check (
           public.is_farm_owner(farm_id)
           and created_by = public.my_membership_id(farm_id)
         )',
      t || '_insert', t);

    execute format(
      'create policy %I on public.%I for update to authenticated
         using (public.is_farm_owner(farm_id))
         with check (public.is_farm_owner(farm_id))',
      t || '_update', t);
  end loop;
end $$;

-- ---------------------------------------------------------------------
-- 4. Child tables without farm_id: observation_symptom, observation_photo
--    The farm is found through the parent health_observation.
--    read:   any active member of the observation's farm
--    insert / update: owner, or the member who recorded the observation
-- ---------------------------------------------------------------------
do $$
declare
  t text;
begin
  foreach t in array array['observation_symptom', 'observation_photo']
  loop
    execute format('drop policy if exists %I on public.%I', t || '_select', t);
    execute format('drop policy if exists %I on public.%I', t || '_insert', t);
    execute format('drop policy if exists %I on public.%I', t || '_update', t);

    execute format(
      'create policy %1$I on public.%2$I for select to authenticated
         using (exists (
           select 1 from public.health_observation o
           where o.observation_id = %2$I.observation_id
             and public.is_farm_member(o.farm_id)
         ))',
      t || '_select', t);

    execute format(
      'create policy %1$I on public.%2$I for insert to authenticated
         with check (exists (
           select 1 from public.health_observation o
           where o.observation_id = %2$I.observation_id
             and (public.is_farm_owner(o.farm_id)
                  or o.recorded_by = public.my_membership_id(o.farm_id))
         ))',
      t || '_insert', t);

    execute format(
      'create policy %1$I on public.%2$I for update to authenticated
         using (exists (
           select 1 from public.health_observation o
           where o.observation_id = %2$I.observation_id
             and (public.is_farm_owner(o.farm_id)
                  or o.recorded_by = public.my_membership_id(o.farm_id))
         ))
         with check (exists (
           select 1 from public.health_observation o
           where o.observation_id = %2$I.observation_id
             and (public.is_farm_owner(o.farm_id)
                  or o.recorded_by = public.my_membership_id(o.farm_id))
         ))',
      t || '_update', t);
  end loop;
end $$;

-- Complete or change a vaccination schedule and create its record atomically.
-- Active members may mark a schedule done; only owners may set pending/skipped.
create or replace function public.update_vaccination_schedule_status(
  p_farm_id uuid,
  p_schedule_id uuid,
  p_status text,
  p_head_count_vaccinated integer,
  p_vaccinated_on date,
  p_vaccinator text,
  p_outcome text,
  p_remarks text
)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_membership_id uuid;
  v_role_id integer;
  v_schedule public.vaccination_schedule%rowtype;
  v_record public.vaccination_record%rowtype;
  v_record_json jsonb;
  v_head_count integer;
begin
  select m.id, m.role_id
    into v_membership_id, v_role_id
  from public.farm_membership m
  where m.farm_id = p_farm_id
    and m.user_id = (select auth.uid())
    and m.status = 'active'
  limit 1;

  if v_membership_id is null then
    raise insufficient_privilege
      using message = 'Active farm membership required';
  end if;

  if p_status is null or p_status not in ('pending', 'done', 'skipped') then
    raise invalid_parameter_value
      using message = 'Invalid vaccination schedule status';
  end if;

  select s.*
    into v_schedule
  from public.vaccination_schedule s
  where s.farm_id = p_farm_id
    and s.schedule_id = p_schedule_id
    and s.deleted_at is null
  for update;

  if not found then
    raise no_data_found
      using message = 'Vaccination schedule not found';
  end if;

  if p_status = 'done' then
    if v_schedule.status = 'done'
       or exists (
         select 1
         from public.vaccination_record r
         where r.farm_id = p_farm_id
           and r.schedule_id = p_schedule_id
       ) then
      raise unique_violation
        using message = 'Vaccination schedule has already been completed';
    end if;

    if v_schedule.animal_group_id is not null then
      if p_head_count_vaccinated is null or p_head_count_vaccinated <= 0 then
        raise invalid_parameter_value
          using message = 'A positive vaccinated head count is required for group schedules';
      end if;
      v_head_count := p_head_count_vaccinated;
    else
      if p_head_count_vaccinated is not null
         and p_head_count_vaccinated <> 1 then
        raise invalid_parameter_value
          using message = 'An individual animal schedule must have a vaccinated head count of 1';
      end if;
      v_head_count := 1;
    end if;
  else
    if v_role_id <> 1 then
      raise insufficient_privilege
        using message = 'Only farm owners may set pending or skipped status';
    end if;
  end if;

  update public.vaccination_schedule s
  set status = p_status,
      updated_at = now()
  where s.farm_id = p_farm_id
    and s.schedule_id = p_schedule_id
  returning s.* into v_schedule;

  if p_status = 'done' then
    insert into public.vaccination_record (
      farm_id,
      schedule_id,
      animal_id,
      animal_group_id,
      created_by,
      vaccine_id,
      vaccinator,
      dosage_given,
      outcome,
      head_count_vaccinated,
      vaccinated_on,
      remarks
    )
    values (
      v_schedule.farm_id,
      v_schedule.schedule_id,
      v_schedule.animal_id,
      v_schedule.animal_group_id,
      v_membership_id,
      v_schedule.vaccine_id,
      p_vaccinator,
      v_schedule.dosage,
      p_outcome,
      v_head_count,
      coalesce(p_vaccinated_on, current_date),
      p_remarks
    )
    returning * into v_record;

    v_record_json := to_jsonb(v_record);
  end if;

  return jsonb_build_object(
    'schedule', to_jsonb(v_schedule),
    'record', v_record_json
  );
end;
$$;

revoke all on function public.update_vaccination_schedule_status(
  uuid, uuid, text, integer, date, text, text, text
) from public, anon;
grant execute on function public.update_vaccination_schedule_status(
  uuid, uuid, text, integer, date, text, text, text
) to authenticated;

-- ---------------------------------------------------------------------
-- Optional checks (uncomment to review what was created)
-- ---------------------------------------------------------------------
-- select tablename, policyname, cmd
-- from pg_policies
-- where schemaname = 'public'
--   and tablename in ('health_observation','observation_symptom','observation_photo',
--                     'vaccination_schedule','vaccination_record',
--                     'treatment_schedule','treatment_log')
-- order by tablename, cmd;