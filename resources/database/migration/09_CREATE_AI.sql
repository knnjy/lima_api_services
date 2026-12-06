create table public.ai_summary (
  id uuid primary key default gen_random_uuid(),
  farm_id uuid not null references farm(farm_id),      -- adjust to your farm PK
  summary_date date not null,
  language text not null check (language in ('en','fil')),
  content jsonb not null,        -- the validated report
  findings jsonb not null,       -- what the report was based on
  source text not null check (source in ('llm','template')),
  model text,
  prompt_version text,
  created_at timestamptz not null default now(),
  unique (farm_id, summary_date, language)
);

alter table ai_summary enable row level security;
create policy "members read ai_summary" on ai_summary
  for select using (
    exists (
      select 1
      from public.farm_membership as membership
      where membership.farm_id = ai_summary.farm_id
        and membership.user_id = (select auth.uid())
        and membership.status = 'active'
    )
  );
-- no insert/update policy: only the backend writes (service role)

create or replace function public.get_summary_metrics(p_farm_id uuid)
returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  with
  params as (
    select current_date as as_of_date
  ),
  authorized as (
    select public.is_farm_member(p_farm_id) as is_member
  ),
  animals_by_species as (
    select
      animal.species_id,
      count(*)::bigint as individual_count
    from public.animal as animal
    where animal.farm_id = p_farm_id
      and animal.current_status = 'active'
      and animal.deleted_at is null
    group by animal.species_id
  ),
  groups_by_species as (
    select
      animal_group.species_id,
      count(*)::bigint as group_count,
      sum(animal_group.current_head_count)::bigint as group_head_count
    from public.animal_group as animal_group
    where animal_group.farm_id = p_farm_id
      and animal_group.status = 'active'
    group by animal_group.species_id
  ),
  herd_by_species as (
    select
      coalesce(animals.species_id, herd_groups.species_id) as species_id,
      coalesce(animals.individual_count, 0)::bigint as individual_count,
      coalesce(herd_groups.group_count, 0)::bigint as group_count,
      coalesce(herd_groups.group_head_count, 0)::bigint as group_head_count
    from animals_by_species as animals
    full outer join groups_by_species as herd_groups
      on herd_groups.species_id = animals.species_id
  ),
  herd as (
    select
      coalesce(sum(individual_count), 0)::bigint as individual_count,
      coalesce(sum(group_count), 0)::bigint as group_count,
      coalesce(sum(group_head_count), 0)::bigint as group_head_count
    from herd_by_species
  ),
  health as (
    select
      count(*) filter (
        where observation.observed_at >= params.as_of_date - interval '29 days'
          and observation.observed_at < params.as_of_date + interval '1 day'
      )::bigint as recent_observation_count,
      count(*) filter (
        where observation.status in ('active', 'recovering')
      )::bigint as open_observation_count,
      count(*) filter (
        where observation.status in ('active', 'recovering')
          and observation.severity = 'severe'
      )::bigint as open_severe_observation_count
    from public.health_observation as observation
    cross join params
    where observation.farm_id = p_farm_id
      and observation.deleted_at is null
  ),
  vaccination as (
    select
      count(*) filter (
        where schedule.status = 'pending'
          and schedule.due_date < params.as_of_date
      )::bigint as overdue_count,
      count(*) filter (
        where schedule.status = 'pending'
          and schedule.due_date between params.as_of_date and params.as_of_date + 7
      )::bigint as due_within_7_days_count
    from public.vaccination_schedule as schedule
    cross join params
    where schedule.farm_id = p_farm_id
      and schedule.deleted_at is null
  )
  select jsonb_build_object(
    'as_of_date', params.as_of_date,
    'herd', jsonb_build_object(
      'active_individual_count', herd.individual_count,
      'active_group_count', herd.group_count,
      'group_head_count', herd.group_head_count,
      'by_species', coalesce(
        (
          select jsonb_agg(
            jsonb_build_object(
              'species', species.species_name,
              'individual_count', herd_by_species.individual_count,
              'group_count', herd_by_species.group_count,
              'group_head_count', herd_by_species.group_head_count
            )
            order by species.species_name
          )
          from herd_by_species
          join public.species as species
            on species.species_id = herd_by_species.species_id
        ),
        '[]'::jsonb
      )
    ),
    'health', jsonb_build_object(
      'recent_window_days', 30,
      'recent_observation_count', health.recent_observation_count,
      'open_observation_count', health.open_observation_count,
      'open_severe_observation_count', health.open_severe_observation_count
    ),
    'vaccination', jsonb_build_object(
      'overdue_count', vaccination.overdue_count,
      'due_within_7_days_count', vaccination.due_within_7_days_count
    ),
    'flags', coalesce(
      (
        select jsonb_agg(flag)
        from (
          select jsonb_build_object(
            'severity', 'high',
            'type', 'severe_health_observations',
            'count', health.open_severe_observation_count
          ) as flag
          where health.open_severe_observation_count > 0

          union all

          select jsonb_build_object(
            'severity', 'high',
            'type', 'overdue_vaccinations',
            'count', vaccination.overdue_count
          ) as flag
          where vaccination.overdue_count > 0
        ) as high_flags
      ),
      '[]'::jsonb
    )
  )
  from params
  cross join herd
  cross join health
  cross join vaccination
  cross join authorized
  where authorized.is_member;
$$;

create or replace function public.get_ai_summary_findings(
  p_farm_id uuid,
  p_summary_date date,
  p_language text
)
returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select summary.findings
  from public.ai_summary as summary
  where summary.farm_id = p_farm_id
    and summary.summary_date = p_summary_date
    and summary.language = p_language
  and public.is_farm_member(p_farm_id)
  limit 1;
$$;

create or replace function public.get_ai_summary_content(
  p_farm_id uuid,
  p_summary_date date,
  p_language text
)
returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select summary.content
  from public.ai_summary as summary
  where summary.farm_id = p_farm_id
    and summary.summary_date = p_summary_date
    and summary.language = p_language
  and public.is_farm_member(p_farm_id)
  limit 1;
$$;

revoke all on function public.get_ai_summary_findings(uuid, date, text) from public;
revoke all on function public.get_ai_summary_findings(uuid, date, text) from anon;
grant execute on function public.get_ai_summary_findings(uuid, date, text) to authenticated;

revoke all on function public.get_summary_metrics(uuid) from public;
revoke all on function public.get_summary_metrics(uuid) from anon;
grant execute on function public.get_summary_metrics(uuid) to authenticated;

revoke all on function public.get_ai_summary_content(uuid, date, text) from public;
revoke all on function public.get_ai_summary_content(uuid, date, text) from anon;
grant execute on function public.get_ai_summary_content(uuid, date, text) to authenticated;