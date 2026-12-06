-- Helper that keeps updated_at current (used by later tables)
create or replace function public.set_updated_at()
returns trigger language plpgsql as $$
begin
  new.updated_at := now();
  return new;
end $$;

-- role: fixed list (Owner, Worker)
create table public.role (
  role_id     smallint primary key,
  role_name   text not null unique,
  role_desc   text,
  created_at  timestamptz not null default now()
);

-- farm
create table public.farm (
  farm_id            uuid primary key default gen_random_uuid(),
  farm_name          text        not null,
  created_by         uuid        references auth.users(id) on delete set null,
  province           text        not null,
  city_municipality  text        not null,
  address_line       text,
  is_active          boolean     not null default true,
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now(),

  constraint farm_name_chk     check (length(btrim(farm_name))         > 0),
  constraint farm_province_chk check (length(btrim(province))          > 0),
  constraint farm_city_chk     check (length(btrim(city_municipality)) > 0)
);


create index farm_created_by_idx on public.farm (created_by);

create trigger trg_farm_updated before update on public.farm
  for each row execute function public.set_updated_at();


-- profile: personal details, one per account
create table public.profile (
  user_id             uuid primary key references auth.users(id) on delete cascade,
  first_name          text not null,
  middle_name         text,
  last_name           text not null,
  suffix              text,
  birth_date          date,
  gender              text,
  profile_photo_path  text,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now()
);

-- user_preferences: personal settings, one per account
create table public.user_preferences (
  user_id        uuid primary key references auth.users(id) on delete cascade,
  language_code  text not null default 'fil',
  timezone       text not null default 'Asia/Manila',
  updated_at     timestamptz not null default now()
);

-- keep updated_at current
create trigger trg_profile_updated before update on public.profile
  for each row execute function public.set_updated_at();

create trigger trg_prefs_updated before update on public.user_preferences
  for each row execute function public.set_updated_at();


insert into public.role (role_id, role_name, role_desc) values
  (1, 'Owner',  'Manages the farm, its members and all records'),
  (2, 'Worker', 'Records daily work on the farm');
