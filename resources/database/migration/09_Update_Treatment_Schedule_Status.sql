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
