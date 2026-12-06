-- =====================================================================
-- LiMa: Health module (v2, structural fixes applied)
-- For the Supabase SQL Editor (PostgreSQL 15+)
--
-- ASSUMES these tables already exist, EACH WITH a farm_id column:
--   farm(farm_id), species(species_id), animal(animal_id, farm_id),
--   animal_group(animal_group_id, farm_id), farm_membership(id, farm_id)
-- If your key or column names differ, change them below.
--
-- Fixes applied from the review:
--   #2  Composite FKs (farm_id, x_id) so a row cannot point at another farm's data
--   #3  Animal / group FKs no longer cascade: health history is kept.
--       Archive animals (status / deleted_at) instead of deleting them.
--   #4  recorded_by / created_by use NO ACTION (checked at end of statement),
--       so deleting a farm is not blocked. Deactivate memberships, don't delete.
--   #5  updated_at (+ trigger) on every table, deleted_at on farm-owned tables
--   #7  vaccination_record.schedule_id is no longer unique
--   #8  vaccine and medicine catalogs replace free-text names
--   #9  treatment_schedule added (deworming and other planned treatments)
--   #10 health_observation.status + resolved_at
--
-- NOT in this script: farm-member policies (run them as a separate script).
-- Tables have RLS enabled with no policy on farm-owned tables, so the API
-- returns nothing until you add them. Service role / SQL Editor still work.
-- =====================================================================

-- ---------------------------------------------------------------------
-- 0. DEV RESET (optional). Uncomment ONLY if the old draft tables exist.
--    This permanently deletes the data in these tables.
-- ---------------------------------------------------------------------
-- drop table if exists public.treatment_log         cascade;
-- drop table if exists public.treatment_schedule    cascade;
-- drop table if exists public.vaccination_record    cascade;
-- drop table if exists public.vaccination_schedule  cascade;
-- drop table if exists public.observation_photo     cascade;
-- drop table if exists public.observation_symptom   cascade;
-- drop table if exists public.health_observation    cascade;
-- drop table if exists public.symptom_species       cascade;
-- drop table if exists public.symptom               cascade;
-- drop table if exists public.vaccine               cascade;
-- drop table if exists public.medicine              cascade;

-- ---------------------------------------------------------------------
-- 1. Parent-table keys needed by the composite FKs (#2)
--    Harmless extra unique indexes: (farm_id, id) is already unique
--    because id alone is unique.
-- ---------------------------------------------------------------------
create unique index if not exists animal_farm_animal_uq
  on public.animal (farm_id, animal_id);
create unique index if not exists animal_group_farm_group_uq
  on public.animal_group (farm_id, animal_group_id);
create unique index if not exists farm_membership_farm_member_uq
  on public.farm_membership (farm_id, id);

-- ---------------------------------------------------------------------
-- 2. updated_at trigger function (#5)
-- ---------------------------------------------------------------------
create or replace function public.set_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

-- =====================================================================
-- CATALOGS (system-managed, shared by all farms)
-- =====================================================================

-- symptom -------------------------------------------------------------
create table if not exists public.symptom (
  symptom_id    uuid primary key default gen_random_uuid(),
  name          text not null unique,
  name_english  text not null,
  name_filipino text,
  description   text,
  updated_at    timestamptz not null default now()
);

-- symptom_species -----------------------------------------------------
create table if not exists public.symptom_species (
  symptom_species_id uuid primary key default gen_random_uuid(),
  symptom_id         uuid not null references public.symptom(symptom_id) on delete cascade,
  species_id         smallint not null references public.species(species_id) on delete cascade,
  is_serious         boolean not null default false,
  is_reportable      boolean not null default false,
  updated_at         timestamptz not null default now(),
  constraint symptom_species_unique unique (symptom_id, species_id)
);

-- vaccine (#8) ----------------------------------------------------------
-- species_id null = applies to more than one species.
-- Keep an "Other / not listed" row so offline entry is never blocked.
create table if not exists public.vaccine (
  vaccine_id    uuid primary key default gen_random_uuid(),
  name          text not null unique,
  name_filipino text,
  species_id    smallint references public.species(species_id) on delete set null,
  description   text,
  updated_at    timestamptz not null default now()
);

-- medicine (#8) -----------------------------------------------------------
create table if not exists public.medicine (
  medicine_id            uuid primary key default gen_random_uuid(),
  name                   text not null unique,
  name_filipino          text,
  default_withdrawal_days int check (default_withdrawal_days is null or default_withdrawal_days >= 0),
  description            text,
  updated_at             timestamptz not null default now()
);

-- =====================================================================
-- FARM-OWNED TABLES
-- =====================================================================

-- health_observation ----------------------------------------------------
-- id may be generated on the device (offline entry) and synced later.
create table if not exists public.health_observation (
  observation_id     uuid primary key default gen_random_uuid(),
  farm_id            uuid not null references public.farm(farm_id) on delete cascade,
  animal_id          uuid,
  animal_group_id    uuid,
  recorded_by        uuid not null,
  severity           text not null default 'mild'
                     check (severity in ('mild', 'moderate', 'severe')),
  status             text not null default 'active'                      -- ADDED (#10)
                     check (status in ('active', 'recovering', 'resolved', 'died')),
  resolved_at        timestamptz,                                        -- ADDED (#10)
  notes              text,
  affected_count     int not null default 1 check (affected_count > 0),
  symptom_start_date date,
  observed_at        timestamptz not null default now(),
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now(),
  deleted_at         timestamptz,
  constraint health_observation_farm_obs_uq unique (farm_id, observation_id),
  constraint health_observation_one_target
    check (num_nonnulls(animal_id, animal_group_id) = 1),
  constraint health_observation_animal_fk
    foreign key (farm_id, animal_id)
    references public.animal (farm_id, animal_id),
  constraint health_observation_group_fk
    foreign key (farm_id, animal_group_id)
    references public.animal_group (farm_id, animal_group_id),
  constraint health_observation_recorder_fk
    foreign key (farm_id, recorded_by)
    references public.farm_membership (farm_id, id)
);

-- observation_symptom ---------------------------------------------------
create table if not exists public.observation_symptom (
  observation_id uuid not null references public.health_observation(observation_id) on delete cascade,
  symptom_id     uuid not null references public.symptom(symptom_id) on delete restrict,
  notes          text,
  updated_at     timestamptz not null default now(),
  deleted_at     timestamptz,
  primary key (observation_id, symptom_id)
);

-- observation_photo (files live in Supabase Storage) ----------------------
create table if not exists public.observation_photo (
  photo_id       uuid primary key default gen_random_uuid(),
  observation_id uuid not null references public.health_observation(observation_id) on delete cascade,
  file_path      text not null,
  uploaded_at    timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  deleted_at     timestamptz
);

-- vaccination_schedule ----------------------------------------------------
create table if not exists public.vaccination_schedule (
  schedule_id      uuid primary key default gen_random_uuid(),
  farm_id          uuid not null references public.farm(farm_id) on delete cascade,
  animal_id        uuid,
  animal_group_id  uuid,
  created_by       uuid not null,
  vaccine_id       uuid not null references public.vaccine(vaccine_id) on delete restrict,   -- CHANGED (#8)
  dosage           text,
  due_date         date not null,
  interval_days    int check (interval_days is null or interval_days > 0),
  status           text not null default 'pending'
                   check (status in ('pending', 'done', 'skipped')),
  remarks          text,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  deleted_at       timestamptz,
  constraint vaccination_schedule_farm_sched_uq unique (farm_id, schedule_id),
  constraint vaccination_schedule_one_target
    check (num_nonnulls(animal_id, animal_group_id) = 1),
  constraint vaccination_schedule_animal_fk
    foreign key (farm_id, animal_id)
    references public.animal (farm_id, animal_id),
  constraint vaccination_schedule_group_fk
    foreign key (farm_id, animal_group_id)
    references public.animal_group (farm_id, animal_group_id),
  constraint vaccination_schedule_creator_fk
    foreign key (farm_id, created_by)
    references public.farm_membership (farm_id, id)
);

-- vaccination_record (#7: schedule_id is NOT unique anymore) --------------
-- schedule_id is nullable: a vaccination can happen off-plan, and one
-- schedule can have several records (e.g. a group vaccinated over 2 days).
create table if not exists public.vaccination_record (
  vaccination_id        uuid primary key default gen_random_uuid(),
  farm_id               uuid not null references public.farm(farm_id) on delete cascade,
  schedule_id           uuid,
  animal_id             uuid,
  animal_group_id       uuid,
  created_by            uuid not null,
  vaccine_id            uuid not null references public.vaccine(vaccine_id) on delete restrict,  -- CHANGED (#8)
  vaccinator            text,
  dosage_given          text,
  outcome               text,        -- free text for now (e.g. normal, mild reaction)
  head_count_vaccinated int not null default 1 check (head_count_vaccinated > 0),
  vaccinated_on         date not null default current_date,
  remarks               text,
  created_at            timestamptz not null default now(),
  updated_at            timestamptz not null default now(),
  deleted_at            timestamptz,
  constraint vaccination_record_one_target
    check (num_nonnulls(animal_id, animal_group_id) = 1),
  constraint vaccination_record_schedule_fk
    foreign key (farm_id, schedule_id)
    references public.vaccination_schedule (farm_id, schedule_id)
    on delete set null (schedule_id),                                    -- PG15+
  constraint vaccination_record_animal_fk
    foreign key (farm_id, animal_id)
    references public.animal (farm_id, animal_id),
  constraint vaccination_record_group_fk
    foreign key (farm_id, animal_group_id)
    references public.animal_group (farm_id, animal_group_id),
  constraint vaccination_record_creator_fk
    foreign key (farm_id, created_by)
    references public.farm_membership (farm_id, id)
);

-- treatment_schedule (#9: deworming and other planned treatments) ----------
create table if not exists public.treatment_schedule (
  treatment_schedule_id uuid primary key default gen_random_uuid(),
  farm_id               uuid not null references public.farm(farm_id) on delete cascade,
  animal_id             uuid,
  animal_group_id       uuid,
  created_by            uuid not null,
  treatment_type        text not null default 'deworming'
                        check (treatment_type in ('medicine', 'antibiotic', 'deworming', 'vitamin', 'wound_care', 'other')),
  medicine_id           uuid references public.medicine(medicine_id) on delete restrict,
  dosage                text,
  due_date              date not null,
  interval_days         int check (interval_days is null or interval_days > 0),
  status                text not null default 'pending'
                        check (status in ('pending', 'done', 'skipped')),
  remarks               text,
  created_at            timestamptz not null default now(),
  updated_at            timestamptz not null default now(),
  deleted_at            timestamptz,
  constraint treatment_schedule_farm_sched_uq unique (farm_id, treatment_schedule_id),
  constraint treatment_schedule_one_target
    check (num_nonnulls(animal_id, animal_group_id) = 1),
  constraint treatment_schedule_animal_fk
    foreign key (farm_id, animal_id)
    references public.animal (farm_id, animal_id),
  constraint treatment_schedule_group_fk
    foreign key (farm_id, animal_group_id)
    references public.animal_group (farm_id, animal_group_id),
  constraint treatment_schedule_creator_fk
    foreign key (farm_id, created_by)
    references public.farm_membership (farm_id, id)
);

-- treatment_log -------------------------------------------------------------
-- CHANGED: schedule_id (which pointed at vaccination_schedule) is replaced by
-- treatment_schedule_id. product_name is replaced by medicine_id (#8).
create table if not exists public.treatment_log (
  treatment_id          uuid primary key default gen_random_uuid(),
  farm_id               uuid not null references public.farm(farm_id) on delete cascade,
  animal_id             uuid,
  animal_group_id       uuid,
  observation_id        uuid,
  treatment_schedule_id uuid,
  symptom_id            uuid references public.symptom(symptom_id) on delete set null,
  recorded_by           uuid not null,
  treatment_type        text not null default 'medicine'
                        check (treatment_type in ('medicine', 'antibiotic', 'deworming', 'vitamin', 'wound_care', 'other')),
  status                text not null default 'ongoing'
                        check (status in ('ongoing', 'completed', 'stopped')),
  medicine_id           uuid not null references public.medicine(medicine_id) on delete restrict,
  head_count_treated    int not null default 1 check (head_count_treated > 0),
  dosage                text,
  administered_at       timestamptz not null default now(),
  withdrawal_end_date   date,
  remarks               text,
  created_at            timestamptz not null default now(),
  updated_at            timestamptz not null default now(),
  deleted_at            timestamptz,
  constraint treatment_log_one_target
    check (num_nonnulls(animal_id, animal_group_id) = 1),
  constraint treatment_log_animal_fk
    foreign key (farm_id, animal_id)
    references public.animal (farm_id, animal_id),
  constraint treatment_log_group_fk
    foreign key (farm_id, animal_group_id)
    references public.animal_group (farm_id, animal_group_id),
  constraint treatment_log_observation_fk
    foreign key (farm_id, observation_id)
    references public.health_observation (farm_id, observation_id)
    on delete set null (observation_id),                                 -- PG15+
  constraint treatment_log_schedule_fk
    foreign key (farm_id, treatment_schedule_id)
    references public.treatment_schedule (farm_id, treatment_schedule_id)
    on delete set null (treatment_schedule_id),                          -- PG15+
  constraint treatment_log_recorder_fk
    foreign key (farm_id, recorded_by)
    references public.farm_membership (farm_id, id)
);

-- ---------------------------------------------------------------------
-- updated_at triggers on every table (#5)
-- ---------------------------------------------------------------------
do $$
declare t text;
begin
  foreach t in array array[
    'symptom', 'symptom_species', 'vaccine', 'medicine',
    'health_observation', 'observation_symptom', 'observation_photo',
    'vaccination_schedule', 'vaccination_record',
    'treatment_schedule', 'treatment_log'
  ]
  loop
    execute format('drop trigger if exists set_updated_at on public.%I', t);
    execute format(
      'create trigger set_updated_at before update on public.%I
         for each row execute function public.set_updated_at()', t);
  end loop;
end $$;

-- ---------------------------------------------------------------------
-- Indexes on foreign keys and common filters
-- ---------------------------------------------------------------------
create index if not exists symptom_species_species_idx   on public.symptom_species (species_id);
create index if not exists vaccine_species_idx           on public.vaccine (species_id);

create index if not exists health_obs_farm_idx           on public.health_observation (farm_id, observed_at desc);
create index if not exists health_obs_active_idx         on public.health_observation (farm_id, observed_at desc)
  where status in ('active', 'recovering') and deleted_at is null;
create index if not exists health_obs_animal_idx         on public.health_observation (animal_id);
create index if not exists health_obs_group_idx          on public.health_observation (animal_group_id);
create index if not exists observation_symptom_sym_idx   on public.observation_symptom (symptom_id);
create index if not exists observation_photo_obs_idx     on public.observation_photo (observation_id);

create index if not exists vacc_schedule_farm_due_idx    on public.vaccination_schedule (farm_id, status, due_date);
create index if not exists vacc_schedule_pending_idx     on public.vaccination_schedule (farm_id, due_date)
  where status = 'pending' and deleted_at is null;
create index if not exists vacc_schedule_animal_idx      on public.vaccination_schedule (animal_id);
create index if not exists vacc_schedule_group_idx       on public.vaccination_schedule (animal_group_id);
create index if not exists vacc_schedule_vaccine_idx     on public.vaccination_schedule (vaccine_id);

create index if not exists vacc_record_farm_idx          on public.vaccination_record (farm_id, vaccinated_on desc);
create index if not exists vacc_record_schedule_idx      on public.vaccination_record (schedule_id);
create index if not exists vacc_record_animal_idx        on public.vaccination_record (animal_id);
create index if not exists vacc_record_group_idx         on public.vaccination_record (animal_group_id);
create index if not exists vacc_record_vaccine_idx       on public.vaccination_record (vaccine_id);

create index if not exists treat_schedule_farm_due_idx   on public.treatment_schedule (farm_id, status, due_date);
create index if not exists treat_schedule_pending_idx    on public.treatment_schedule (farm_id, due_date)
  where status = 'pending' and deleted_at is null;
create index if not exists treat_schedule_animal_idx     on public.treatment_schedule (animal_id);
create index if not exists treat_schedule_group_idx      on public.treatment_schedule (animal_group_id);
create index if not exists treat_schedule_medicine_idx   on public.treatment_schedule (medicine_id);

create index if not exists treatment_log_farm_idx        on public.treatment_log (farm_id, administered_at desc);
create index if not exists treatment_log_animal_idx      on public.treatment_log (animal_id);
create index if not exists treatment_log_group_idx       on public.treatment_log (animal_group_id);
create index if not exists treatment_log_obs_idx         on public.treatment_log (observation_id);
create index if not exists treatment_log_schedule_idx    on public.treatment_log (treatment_schedule_id);
create index if not exists treatment_log_medicine_idx    on public.treatment_log (medicine_id);
create index if not exists treatment_log_withdrawal_idx  on public.treatment_log (farm_id, withdrawal_end_date)
  where withdrawal_end_date is not null and deleted_at is null;

-- ---------------------------------------------------------------------
-- Row Level Security
-- Farm-owned tables: enabled with no policy = API returns nothing (safe default).
-- Catalog tables: readable by signed-in users.
-- ---------------------------------------------------------------------
alter table public.symptom              enable row level security;
alter table public.symptom_species      enable row level security;
alter table public.vaccine              enable row level security;
alter table public.medicine             enable row level security;
alter table public.health_observation   enable row level security;
alter table public.observation_symptom  enable row level security;
alter table public.observation_photo    enable row level security;
alter table public.vaccination_schedule enable row level security;
alter table public.vaccination_record   enable row level security;
alter table public.treatment_schedule   enable row level security;
alter table public.treatment_log        enable row level security;

drop policy if exists symptom_read on public.symptom;
create policy symptom_read on public.symptom
  for select to authenticated using (true);

drop policy if exists symptom_species_read on public.symptom_species;
create policy symptom_species_read on public.symptom_species
  for select to authenticated using (true);

drop policy if exists vaccine_read on public.vaccine;
create policy vaccine_read on public.vaccine
  for select to authenticated using (true);

drop policy if exists medicine_read on public.medicine;
create policy medicine_read on public.medicine
  for select to authenticated using (true);
