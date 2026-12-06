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




create or replace function public.update_treatment_schedule_status(
    p_farm_id uuid,
    p_treatment_schedule_id uuid,
    p_status text,
    p_medicine_id uuid,
    p_head_count_treated integer,
    p_administered_at timestamptz,
    p_withdrawal_end_date date,
    p_dosage text,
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
    v_schedule public.treatment_schedule%rowtype;
    v_log public.treatment_log%rowtype;
    v_log_json jsonb;
    v_medicine_id uuid;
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
            using message = 'Invalid treatment schedule status';
    end if;

    select s.*
    into v_schedule
    from public.treatment_schedule s
    where s.farm_id = p_farm_id
      and s.treatment_schedule_id = p_treatment_schedule_id
      and s.deleted_at is null
    for update;

    if not found then
        raise no_data_found
            using message = 'Treatment schedule not found';
    end if;

    if v_schedule.status = 'done'
       or exists (
           select 1
           from public.treatment_log l
           where l.farm_id = p_farm_id
             and l.treatment_schedule_id = p_treatment_schedule_id
             and l.deleted_at is null
       ) then
        raise unique_violation
            using message = 'Treatment schedule has already been completed';
    end if;

    if p_status = 'done' then
        v_medicine_id := coalesce(p_medicine_id, v_schedule.medicine_id);
        if v_medicine_id is null then
            raise invalid_parameter_value
                using message = 'A medicine is required to record treatment';
        end if;

        if v_schedule.animal_group_id is not null then
            if p_head_count_treated is null or p_head_count_treated <= 0 then
                raise invalid_parameter_value
                    using message = 'A positive treated head count is required for group schedules';
            end if;
            v_head_count := p_head_count_treated;
        else
            if p_head_count_treated is not null
               and p_head_count_treated <> 1 then
                raise invalid_parameter_value
                    using message = 'An individual animal schedule must have a treated head count of 1';
            end if;
            v_head_count := 1;
        end if;
    else
        if v_role_id <> 1 then
            raise insufficient_privilege
                using message = 'Only farm owners may set pending or skipped status';
        end if;
        if p_medicine_id is not null
           or p_head_count_treated is not null
           or p_administered_at is not null
           or p_withdrawal_end_date is not null
           or p_dosage is not null
           or p_remarks is not null then
            raise invalid_parameter_value
                using message = 'Treatment log details are only valid when status is done';
        end if;
    end if;

    update public.treatment_schedule s
    set status = p_status,
        updated_at = now()
    where s.farm_id = p_farm_id
      and s.treatment_schedule_id = p_treatment_schedule_id
    returning s.* into v_schedule;

    if p_status = 'done' then
        insert into public.treatment_log (
            farm_id,
            animal_id,
            animal_group_id,
            treatment_schedule_id,
            recorded_by,
            treatment_type,
            status,
            medicine_id,
            head_count_treated,
            dosage,
            administered_at,
            withdrawal_end_date,
            remarks
        )
        values (
            v_schedule.farm_id,
            v_schedule.animal_id,
            v_schedule.animal_group_id,
            v_schedule.treatment_schedule_id,
            v_membership_id,
            v_schedule.treatment_type,
            'ongoing',
            v_medicine_id,
            v_head_count,
            coalesce(p_dosage, v_schedule.dosage),
            coalesce(p_administered_at, now()),
            p_withdrawal_end_date,
            p_remarks
        )
        returning * into v_log;

        v_log_json := to_jsonb(v_log);
    end if;

    return jsonb_build_object(
        'schedule', to_jsonb(v_schedule),
        'log', v_log_json
    );
end;
$$;

revoke all on function public.update_treatment_schedule_status(
    uuid, uuid, text, uuid, integer, timestamptz, date, text, text
) from public, anon;
grant execute on function public.update_treatment_schedule_status(
    uuid, uuid, text, uuid, integer, timestamptz, date, text, text
) to authenticated;


-- CREATE OBSERVATION WITH SYMPTOMS TABLE
create or replace function public.create_health_observation_with_symptoms(
    p_farm_id uuid,
    p_recorded_by uuid,
    p_animal_id uuid,
    p_animal_group_id uuid,
    p_severity text,
    p_notes text,
    p_affected_count integer,
    p_symptom_start_date date,
    p_observed_at timestamptz,
    p_symptoms jsonb
)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
    v_observation public.health_observation%rowtype;
begin
    if p_recorded_by is distinct from public.my_membership_id(p_farm_id) then
        raise insufficient_privilege
            using message = 'Active farm membership required';
    end if;

    if (p_animal_id is null) = (p_animal_group_id is null) then
        raise invalid_parameter_value
            using message = 'Provide exactly one observation target';
    end if;

    if p_symptoms is null or jsonb_typeof(p_symptoms) <> 'array' then
        raise invalid_parameter_value
            using message = 'Symptoms must be an array';
    end if;

    if exists (
        select 1
        from jsonb_array_elements(p_symptoms) as item(value)
        where coalesce(jsonb_typeof(item.value -> 'symptom_id'), 'null')
            <> 'string'
    ) then
        raise invalid_parameter_value
            using message = 'Each symptom must include a symptom_id';
    end if;

    insert into public.health_observation (
        farm_id,
        animal_id,
        animal_group_id,
        recorded_by,
        severity,
        notes,
        affected_count,
        symptom_start_date,
        observed_at
    )
    values (
        p_farm_id,
        p_animal_id,
        p_animal_group_id,
        p_recorded_by,
        p_severity,
        p_notes,
        p_affected_count,
        p_symptom_start_date,
        coalesce(p_observed_at, now())
    )
    returning * into v_observation;

    insert into public.observation_symptom (
        observation_id,
        symptom_id,
        notes
    )
    select
        v_observation.observation_id,
        item.symptom_id,
        item.notes
    from jsonb_to_recordset(p_symptoms) as item(
        symptom_id uuid,
        notes text
    );

    return jsonb_build_object(
        'observation',
        to_jsonb(v_observation)
    );
end;
$$;

revoke all on function public.create_health_observation_with_symptoms(
    uuid, uuid, uuid, uuid, text, text, integer, date, timestamptz, jsonb
) from public, anon;
grant execute on function public.create_health_observation_with_symptoms(
    uuid, uuid, uuid, uuid, text, text, integer, date, timestamptz, jsonb
) to authenticated;
