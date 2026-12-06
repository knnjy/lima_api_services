-- =====================================================================
-- LiMa: Livestock Registry (run once, in order)
-- Requires PostgreSQL 15+ (ON DELETE SET NULL with a column list)
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. species  (shared lookup)
-- ---------------------------------------------------------------------
create table public.species (
  species_id    smallint    generated always as identity primary key,
  species_name  text        not null unique
                            check (length(btrim(species_name)) > 0),
  created_at    timestamptz not null default now()
);

-- ---------------------------------------------------------------------
-- 2. breed  (shared lookup; belongs to one species)
-- ---------------------------------------------------------------------
create table public.breed (
  breed_id     integer     generated always as identity primary key,
  species_id   smallint    not null references public.species (species_id),
  breed_name   text        not null check (length(btrim(breed_name)) > 0),
  created_at   timestamptz not null default now(),

  constraint uq_breed_species_name unique (species_id, breed_name),
  -- target for "breed must match species" foreign keys
  constraint uq_breed_id_species   unique (breed_id, species_id)
);

-- ---------------------------------------------------------------------
-- 3. animal_group  (a batch tracked by head count)
-- ---------------------------------------------------------------------
create table public.animal_group (
  animal_group_id     uuid        primary key default gen_random_uuid(),
  farm_id             uuid        not null references public.farm (farm_id) on delete cascade,
  species_id          smallint    not null references public.species (species_id),
  breed_id            integer,    -- optional
  group_name          text        not null check (length(btrim(group_name)) > 0),
  sex                 text        not null default 'mixed'
                                  check (sex in ('male', 'female', 'mixed')),
  date_established    date        not null default current_date,
  initial_head_count  integer     not null check (initial_head_count > 0),
  current_head_count  integer     not null check (current_head_count >= 0),
  status              text        not null default 'active'
                                  check (status in ('active', 'closed')),
  remarks             text,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now(),

  -- breed must belong to the same species (skipped when breed_id is null)
  constraint fk_group_breed
    foreign key (breed_id, species_id)
    references public.breed (breed_id, species_id),

  -- one group name per farm
  constraint uq_group_name_farm       unique (farm_id, group_name),
  -- targets for same-farm / same-species foreign keys
  constraint uq_group_id_farm         unique (animal_group_id, farm_id),
  constraint uq_group_id_farm_species unique (animal_group_id, farm_id, species_id)
);

-- ---------------------------------------------------------------------
-- 4. animal  (individually tracked head)
-- ---------------------------------------------------------------------
create table public.animal (
  animal_id          uuid        primary key default gen_random_uuid(),
  farm_id            uuid        not null references public.farm (farm_id) on delete cascade,
  species_id         smallint    not null references public.species (species_id),
  breed_id           integer,    -- optional
  animal_group_id    uuid,       -- optional: individual may belong to one group
  identifier_number  text,       -- tag or ring number, optional
  name               text,
  sex                text        not null default 'unknown'
                                 check (sex in ('male', 'female', 'unknown')),
  birth_date         date,
  current_status     text        not null default 'active'
                                 check (current_status in
                                   ('active', 'sold', 'dead', 'harvested', 'culled', 'lost')),
  remarks            text,
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now(),

  constraint chk_animal_identifier
    check (identifier_number is null or length(btrim(identifier_number)) > 0),

  -- breed must belong to the same species
  constraint fk_animal_breed
    foreign key (breed_id, species_id)
    references public.breed (breed_id, species_id),

  -- group must be in the same farm and the same species;
  -- deleting a group only clears the link
  constraint fk_animal_group
    foreign key (animal_group_id, farm_id, species_id)
    references public.animal_group (animal_group_id, farm_id, species_id)
    on delete set null (animal_group_id),

  -- target for same-farm foreign keys
  constraint uq_animal_id_farm unique (animal_id, farm_id)
);

-- identifier unique within a farm when given
create unique index uq_animal_identifier
  on public.animal (farm_id, identifier_number)
  where identifier_number is not null;



create table public.weight_record (
  weight_id                  uuid        primary key default gen_random_uuid(),
  animal_id                  uuid        references public.animal (animal_id),
  animal_group_id            uuid        references public.animal_group (animal_group_id),
  weight_kg                  numeric(8,2) not null check (weight_kg > 0),
  weighed_on                 date        not null default current_date
                                         check (weighed_on <= current_date),
  head_count_sampled         integer     check (head_count_sampled > 0),
  recorded_by_membership_id  uuid        not null references public.farm_membership (id),
  remarks                    text,
  created_at                 timestamptz not null default now(),

  -- a weighing is for exactly one animal OR one group
  constraint weight_one_target_chk
    check (num_nonnulls(animal_id, animal_group_id) = 1),
  -- sample size only makes sense for a group
  constraint weight_sample_group_only_chk
    check (head_count_sampled is null or animal_group_id is not null)
);

create index idx_weight_animal_date on public.weight_record (animal_id, weighed_on desc);
create index idx_weight_group_date  on public.weight_record (animal_group_id, weighed_on desc);

-- ---------------------------------------------------------------------
-- 5. animal_photos
-- ---------------------------------------------------------------------
create table public.animal_photos (
  animal_photo_id  uuid        primary key default gen_random_uuid(),
  animal_id        uuid        not null,
  farm_id          uuid        not null references public.farm (farm_id) on delete cascade,
  file_path        text        not null check (length(btrim(file_path)) > 0),
  is_primary       boolean     not null default false,
  uploaded_at      timestamptz not null default now(),

  constraint fk_photo_animal
    foreign key (animal_id, farm_id)
    references public.animal (animal_id, farm_id)
    on delete cascade
);

-- at most one primary photo per animal
create unique index uq_photo_primary
  on public.animal_photos (animal_id)
  where is_primary;

-- ---------------------------------------------------------------------
-- 6. lifecycle_event  (one shared history for animals and groups)
--    Entry events: born, purchased. Exit events: sold, died,
--    harvested, culled, lost.
-- ---------------------------------------------------------------------
create table public.lifecycle_event (
  lifecycle_event_id         uuid        primary key default gen_random_uuid(),
  farm_id                    uuid        not null references public.farm (farm_id) on delete cascade,
  animal_id                  uuid,
  animal_group_id            uuid,
  event_type                 text        not null
                                         check (event_type in (
                                        'initial', 'born', 'purchased', 'sold', 'died',
                                        'harvested', 'culled', 'lost',
                                        'correction_increase', 'correction_decrease'),
  event_date                 date        not null default current_date,
  head_count_affected        integer,
  recorded_by_membership_id  uuid        not null,
  remarks                    text,
  created_at                 timestamptz not null default now(),

  -- exactly one target: an animal OR a group
  constraint chk_event_target
    check (num_nonnulls(animal_id, animal_group_id) = 1),

  -- animal events affect one head; group events must say how many
  constraint chk_event_head_count
    check (
      (animal_id is not null
         and (head_count_affected is null or head_count_affected = 1))
      or
      (animal_group_id is not null
         and head_count_affected is not null and head_count_affected >= 1)
    ),

  -- everything must belong to the same farm as the event
  constraint fk_event_animal
    foreign key (animal_id, farm_id)
    references public.animal (animal_id, farm_id),

  constraint fk_event_group
    foreign key (animal_group_id, farm_id)
    references public.animal_group (animal_group_id, farm_id),

  constraint fk_event_recorder
    foreign key (recorded_by_membership_id, farm_id)
    references public.farm_membership (id, farm_id)
);

-- 1. only one initial event per group
create unique index if not exists uq_group_initial_event
  on public.lifecycle_event (animal_group_id)
  where event_type = 'initial';

-- 2. history can't be edited or deleted by app users
revoke update, delete on public.lifecycle_event from authenticated;

-- 3. backfill an initial event for existing groups that don't have one
insert into public.lifecycle_event
  (farm_id, animal_group_id, event_type, event_date,
   head_count_affected, recorded_by_membership_id, remarks)
select g.farm_id, g.animal_group_id, 'initial', g.date_established,
       g.initial_head_count,
       (select m.id from public.farm_membership m where m.farm_id = g.farm_id limit 1),
       'Backfilled initial count'
from public.animal_group g
where not exists (
  select 1 from public.lifecycle_event e
  where e.animal_group_id = g.animal_group_id and e.event_type = 'initial');

-- 4. history view (for checking in the SQL editor)
create or replace view public.animal_group_head_count_history
with (security_invoker = true) as
with src as (
  select e.lifecycle_event_id, e.farm_id,
         coalesce(e.animal_group_id, a.animal_group_id) as animal_group_id,
         e.event_type, e.event_date, e.created_at,
         case
           when e.animal_group_id is null then -1
           when e.event_type in ('initial','born','purchased','correction_increase')
             then e.head_count_affected
           else -e.head_count_affected
         end as signed_change
  from public.lifecycle_event e
  left join public.animal a
         on a.animal_id = e.animal_id and a.farm_id = e.farm_id
  where e.animal_group_id is not null
     or (e.event_type in ('sold','died','harvested','culled','lost')
         and a.animal_group_id is not null)
)
select *, sum(signed_change) over (
  partition by animal_group_id
  order by event_date, created_at, lifecycle_event_id) as head_count_after
from src;


select c.conrelid::regclass as table_name,
       c.conname,
       case c.contype when 'c' then 'check' when 'p' then 'primary key'
                      when 'f' then 'foreign key' when 'u' then 'unique' end as type,
       pg_get_constraintdef(c.oid) as definition
from pg_constraint c
where c.conrelid in ('public.lifecycle_event'::regclass,
                     'public.animal_group'::regclass,
                     'public.animal'::regclass)
order by table_name::text, type, c.conname;
-- ---------------------------------------------------------------------
-- 7. Indexes
-- ---------------------------------------------------------------------
create index ix_breed_species            on public.breed (species_id);

create index ix_group_farm_status        on public.animal_group (farm_id, status);
create index ix_group_species            on public.animal_group (species_id);
create index ix_group_breed              on public.animal_group (breed_id);

create index ix_animal_farm_status       on public.animal (farm_id, current_status);
create index ix_animal_group             on public.animal (animal_group_id);
create index ix_animal_species           on public.animal (species_id);
create index ix_animal_breed             on public.animal (breed_id);

create index ix_photo_animal             on public.animal_photos (animal_id);
create index ix_photo_farm               on public.animal_photos (farm_id);

create index ix_event_animal_date        on public.lifecycle_event (animal_id, event_date desc);
create index ix_event_group_date         on public.lifecycle_event (animal_group_id, event_date desc);
create index ix_event_farm_date          on public.lifecycle_event (farm_id, event_date desc);
create index ix_event_recorder           on public.lifecycle_event (recorded_by_membership_id);

-- ---------------------------------------------------------------------
-- 8. Triggers
-- ---------------------------------------------------------------------
create trigger trg_group_updated
  before update on public.animal_group
  for each row execute function public.set_updated_at();

create trigger trg_animal_updated
  before update on public.animal
  for each row execute function public.set_updated_at();

-- ---------------------------------------------------------------------
-- 9. Head-count reconciliation view
--    expected = initial + entries - exits. Rows with mismatch = true mean
--    the stored current_head_count and the events disagree.
-- ---------------------------------------------------------------------
create view public.v_animal_group_headcount_check
with (security_invoker = true) as
select
  g.animal_group_id,
  g.farm_id,
  g.group_name,
  g.initial_head_count,
  g.current_head_count,
  g.initial_head_count + coalesce(sum(
    case
      when e.event_type in ('born', 'purchased') then  e.head_count_affected
      when e.event_type in ('sold', 'died', 'harvested', 'culled', 'lost')
                                                 then -e.head_count_affected
    end), 0)                                           as expected_head_count,
  g.current_head_count <> g.initial_head_count + coalesce(sum(
    case
      when e.event_type in ('born', 'purchased') then  e.head_count_affected
      when e.event_type in ('sold', 'died', 'harvested', 'culled', 'lost')
                                                 then -e.head_count_affected
    end), 0)                                           as mismatch
from public.animal_group g
left join public.lifecycle_event e on e.animal_group_id = g.animal_group_id
group by g.animal_group_id;

-- ---------------------------------------------------------------------
-- 10. Row-level security
-- ---------------------------------------------------------------------
alter table public.species        enable row level security;
alter table public.breed          enable row level security;
alter table public.animal_group   enable row level security;
alter table public.animal         enable row level security;
alter table public.animal_photos  enable row level security;
alter table public.lifecycle_event enable row level security;

-- lookups: everyone signed in can read; only your API writes
create policy species_select on public.species
  for select to authenticated using (true);
create policy breed_select on public.breed
  for select to authenticated using (true);

-- animal_group
create policy group_select on public.animal_group
  for select to authenticated
  using (public.is_farm_member(farm_id));
create policy group_insert on public.animal_group
  for insert to authenticated
  with check (public.has_farm_role(farm_id, array['Owner', 'Worker']));
create policy group_update on public.animal_group
  for update to authenticated
  using      (public.has_farm_role(farm_id, array['Owner', 'Worker']))
  with check (public.has_farm_role(farm_id, array['Owner', 'Worker']));
create policy group_delete on public.animal_group
  for delete to authenticated
  using (public.has_farm_role(farm_id, array['Owner']));

-- animal
create policy animal_select on public.animal
  for select to authenticated
  using (public.is_farm_member(farm_id));
create policy animal_insert on public.animal
  for insert to authenticated
  with check (public.has_farm_role(farm_id, array['Owner', 'Worker']));
create policy animal_update on public.animal
  for update to authenticated
  using      (public.has_farm_role(farm_id, array['Owner', 'Worker']))
  with check (public.has_farm_role(farm_id, array['Owner', 'Worker']));
create policy animal_delete on public.animal
  for delete to authenticated
  using (public.has_farm_role(farm_id, array['Owner']));

-- animal_photos
create policy photo_select on public.animal_photos
  for select to authenticated
  using (public.is_farm_member(farm_id));
create policy photo_insert on public.animal_photos
  for insert to authenticated
  with check (public.has_farm_role(farm_id, array['Owner', 'Worker']));
create policy photo_update on public.animal_photos
  for update to authenticated
  using      (public.has_farm_role(farm_id, array['Owner']))
  with check (public.has_farm_role(farm_id, array['Owner']));
create policy photo_delete on public.animal_photos
  for delete to authenticated
  using (public.has_farm_role(farm_id, array['Owner']));

-- lifecycle_event: workers record, owners correct
create policy event_select on public.lifecycle_event
  for select to authenticated
  using (public.is_farm_member(farm_id));
create policy event_insert on public.lifecycle_event
  for insert to authenticated
  with check (public.has_farm_role(farm_id, array['Owner', 'Worker']));
create policy event_update on public.lifecycle_event
  for update to authenticated
  using      (public.has_farm_role(farm_id, array['Owner']))
  with check (public.has_farm_role(farm_id, array['Owner']));
create policy event_delete on public.lifecycle_event
  for delete to authenticated
  using (public.has_farm_role(farm_id, array['Owner']));

-- ---------------------------------------------------------------------
-- 11. Seed: species from the survey
-- ---------------------------------------------------------------------


-- LIFECYCLE EVENT
create or replace function public.record_animal_initial_lifecycle_event()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_recorded_by_membership_id uuid;
begin
  select m.id
    into v_recorded_by_membership_id
  from public.farm_membership m
  where m.farm_id = new.farm_id
    and m.user_id = (select auth.uid())
    and m.status = 'active';

  if v_recorded_by_membership_id is null then
    raise exception 'An active farm membership is required to create an animal lifecycle event'
      using errcode = '42501';
  end if;

  insert into public.lifecycle_event (
    farm_id,
    animal_id,
    event_type,
    event_date,
    recorded_by_membership_id
  )
  values (
    new.farm_id,
    new.animal_id,
    'initial',
    current_date,
    v_recorded_by_membership_id
  );

  return new;
end;
$$;

drop trigger if exists trg_animal_initial_lifecycle_event on public.animal;

create trigger trg_animal_initial_lifecycle_event
  after insert on public.animal
  for each row
  execute function public.record_animal_initial_lifecycle_event();


alter table public.lifecycle_event
  drop constraint if exists chk_event_group_only;

create or replace function public.guard_terminal_animal_lifecycle_event()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_terminal_event_type text;
begin
  if new.animal_id is null then
    return new;
  end if;

  perform 1
  from public.animal a
  where a.animal_id = new.animal_id
    and a.farm_id = new.farm_id
  for update;

  if not found then
    return new;
  end if;

  select e.event_type
    into v_terminal_event_type
  from public.lifecycle_event e
  where e.animal_id = new.animal_id
    and e.farm_id = new.farm_id
    and e.event_type in ('sold', 'died', 'harvested', 'culled', 'lost')
  limit 1;

  if v_terminal_event_type is not null then
    raise exception 'Cannot create lifecycle event after terminal event: %',
      v_terminal_event_type
      using errcode = 'P0001';
  end if;

  return new;
end;
$$;

drop trigger if exists trg_guard_terminal_animal_lifecycle_event
  on public.lifecycle_event;

create trigger trg_guard_terminal_animal_lifecycle_event
  before insert on public.lifecycle_event
  for each row
  execute function public.guard_terminal_animal_lifecycle_event();



alter table public.animal
  add column if not exists deleted_at timestamptz;

create index if not exists ix_animal_active_farm_species_created
  on public.animal (farm_id, species_id, created_at desc)
  where deleted_at is null;



create or replace view public.animal_species_counts
with (security_invoker = true) as
with per_species as (
  select
    farm_id,
    species_id,
    count(*)::bigint as animal_count
  from public.animal
  where deleted_at is null
  group by farm_id, species_id
)
select
  farm_id,
  species_id,
  animal_count,
  sum(animal_count) over (partition by farm_id)::bigint
    as total_animal_count
from per_species;

create or replace view public.animal_group_species_counts
with (security_invoker = true) as
with per_species as (
  select
    farm_id,
    species_id,
    sum(current_head_count)::bigint as animal_count,
    count(*)::bigint as animal_group_count
  from public.animal_group
  group by farm_id, species_id
)
select
  farm_id,
  species_id,
  animal_count,
  animal_group_count,
  sum(animal_count) over (partition by farm_id)::bigint
    as total_animal_count,
  sum(animal_group_count) over (partition by farm_id)::bigint
    as total_animal_group_count
from per_species;

revoke all on public.animal_species_counts from public, anon;
revoke all on public.animal_group_species_counts from public, anon;

grant select on public.animal_species_counts to authenticated;
grant select on public.animal_group_species_counts to authenticated;


create or replace function public.record_animal_group_initial_lifecycle_event()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_recorded_by_membership_id uuid;
begin
  select m.id
    into v_recorded_by_membership_id
  from public.farm_membership m
  where m.farm_id = new.farm_id
    and m.user_id = (select auth.uid())
    and m.status = 'active';

  if v_recorded_by_membership_id is null then
    raise exception 'An active farm membership is required to create an animal-group lifecycle event'
      using errcode = '42501';
  end if;

  insert into public.lifecycle_event (
    farm_id,
    animal_group_id,
    event_type,
    event_date,
    head_count_affected,
    recorded_by_membership_id
  )
  values (
    new.farm_id,
    new.animal_group_id,
    'initial',
    new.date_established,
    new.initial_head_count,
    v_recorded_by_membership_id
  );

  return new;
end;
$$;

drop trigger if exists trg_animal_group_initial_lifecycle_event
  on public.animal_group;

create trigger trg_animal_group_initial_lifecycle_event
  after insert on public.animal_group
  for each row
  execute function public.record_animal_group_initial_lifecycle_event();


create or replace function public.record_animal_group_head_count_change()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_recorded_by_membership_id uuid;
begin
  select m.id
    into v_recorded_by_membership_id
  from public.farm_membership m
  where m.farm_id = new.farm_id
    and m.user_id = (select auth.uid())
    and m.status = 'active';

  if v_recorded_by_membership_id is null then
    raise exception 'An active farm membership is required to record an animal-group head-count change'
      using errcode = '42501';
  end if;

  insert into public.lifecycle_event (
    farm_id,
    animal_group_id,
    event_type,
    event_date,
    head_count_affected,
    recorded_by_membership_id,
    remarks
  )
  values (
    new.farm_id,
    new.animal_group_id,
    case
      when new.current_head_count > old.current_head_count
        then 'correction_increase'
      else 'correction_decrease'
    end,
    current_date,
    abs(new.current_head_count - old.current_head_count),
    v_recorded_by_membership_id,
    'Head count changed from '
      || old.current_head_count::text
      || ' to '
      || new.current_head_count::text
      || '.'
  );

  return new;
end;
$$;

drop trigger if exists trg_animal_group_head_count_lifecycle_event
  on public.animal_group;

create trigger trg_animal_group_head_count_lifecycle_event
  after update of current_head_count on public.animal_group
  for each row
  when (old.current_head_count is distinct from new.current_head_count)
  execute function public.record_animal_group_head_count_change();


create or replace function public.record_animal_group_head_count_change()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_recorded_by_membership_id uuid;
begin
  select m.id
    into v_recorded_by_membership_id
  from public.farm_membership m
  where m.farm_id = new.farm_id
    and m.user_id = (select auth.uid())
    and m.status = 'active';

  if v_recorded_by_membership_id is null then
    raise exception 'An active farm membership is required to record an animal-group head-count change'
      using errcode = '42501';
  end if;

  insert into public.lifecycle_event (
    farm_id,
    animal_group_id,
    event_type,
    event_date,
    head_count_affected,
    recorded_by_membership_id,
    remarks
  )
  values (
    new.farm_id,
    new.animal_group_id,
    case
      when new.current_head_count > old.current_head_count
        then 'correction_increase'
      else 'correction_decrease'
    end,
    current_date,
    abs(new.current_head_count - old.current_head_count),
    v_recorded_by_membership_id,
    'Head count changed from '
      || old.current_head_count::text
      || ' to '
      || new.current_head_count::text
      || '.'
  );

  return new;
end;
$$;


-- WEIGHT RECORD ADD
drop policy if exists weight_record_insert_active_member
  on public.weight_record;

create policy weight_record_insert_active_member
  on public.weight_record
  for insert
  to authenticated
  with check (
    exists (
      select 1
      from public.farm_membership as membership
      where membership.id = weight_record.recorded_by_membership_id
        and membership.user_id = (select auth.uid())
        and membership.status = 'active'
        and (
          (
            weight_record.animal_id is not null
            and exists (
              select 1
              from public.animal as animal
              where animal.animal_id = weight_record.animal_id
                and animal.farm_id = membership.farm_id
                and animal.deleted_at is null
            )
          )
          or (
            weight_record.animal_group_id is not null
            and exists (
              select 1
              from public.animal_group as animal_group
              where animal_group.animal_group_id =
                weight_record.animal_group_id
                and animal_group.farm_id = membership.farm_id
            )
          )
        )
    )
  );


create schema if not exists app_private;

revoke all on schema app_private from public, anon, authenticated;
grant usage on schema app_private to authenticated;

create or replace function app_private.can_insert_weight_record(
  p_animal_id uuid,
  p_animal_group_id uuid,
  p_recorded_by_membership_id uuid
)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from public.farm_membership as membership
    where membership.id = p_recorded_by_membership_id
      and membership.user_id = (select auth.uid())
      and membership.status = 'active'
      and (
        (
          p_animal_id is not null
          and exists (
            select 1
            from public.animal as animal
            where animal.animal_id = p_animal_id
              and animal.farm_id = membership.farm_id
              and animal.deleted_at is null
          )
        )
        or (
          p_animal_group_id is not null
          and exists (
            select 1
            from public.animal_group as animal_group
            where animal_group.animal_group_id = p_animal_group_id
              and animal_group.farm_id = membership.farm_id
          )
        )
      )
  );
$$;

revoke all on function app_private.can_insert_weight_record(uuid, uuid, uuid)
  from public, anon;
grant execute on function app_private.can_insert_weight_record(uuid, uuid, uuid)
  to authenticated;

drop policy if exists weight_record_insert_active_member
  on public.weight_record;

create policy weight_record_insert_active_member
  on public.weight_record
  for insert
  to authenticated
  with check (
    app_private.can_insert_weight_record(
      animal_id,
      animal_group_id,
      recorded_by_membership_id
    )
  );




select policyname, cmd, with_check
from pg_policies
where schemaname = 'public' and tablename = 'weight_record';

select to_regprocedure('app_private.can_insert_weight_record(uuid,uuid,uuid)');



create or replace function app_private.can_access_weight_record(
  p_animal_id uuid,
  p_animal_group_id uuid
)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from public.farm_membership as membership
    where membership.user_id = (select auth.uid())
      and membership.status = 'active'
      and (
        (
          p_animal_id is not null
          and exists (
            select 1
            from public.animal as animal
            where animal.animal_id = p_animal_id
              and animal.farm_id = membership.farm_id
          )
        )
        or (
          p_animal_group_id is not null
          and exists (
            select 1
            from public.animal_group as animal_group
            where animal_group.animal_group_id = p_animal_group_id
              and animal_group.farm_id = membership.farm_id
          )
        )
      )
  );
$$;

revoke all on function app_private.can_access_weight_record(uuid, uuid)
  from public, anon;
grant execute on function app_private.can_access_weight_record(uuid, uuid)
  to authenticated;

drop policy if exists weight_record_select_active_member
  on public.weight_record;

create policy weight_record_select_active_member
  on public.weight_record
  for select
  to authenticated
  using (
    app_private.can_access_weight_record(animal_id, animal_group_id)
  );



select to_regprocedure(
  'public.create_weight_record(uuid,uuid,numeric,date,integer,uuid,text)'
);