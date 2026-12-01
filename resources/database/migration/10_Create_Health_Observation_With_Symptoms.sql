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
