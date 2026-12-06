do $$
declare
  v_farm1 constant uuid := '11111111-1111-4111-8111-111111111111';
  v_farm2 constant uuid := '22222222-2222-4222-8222-222222222222';

  v_o1_f1 uuid;  -- owner1 as Owner on Farm 1
  v_w1_f1 uuid;  -- worker1 as Worker on Farm 1
  v_o2_f2 uuid;  -- owner2 as Owner on Farm 2
  v_o1_f2 uuid;  -- owner1 as Worker on Farm 2

  v_sp_swine   smallint;
  v_sp_chicken smallint;
  v_sp_cattle  smallint;
  v_sp_goat    smallint;
  v_sp_duck    smallint;
begin
  -- memberships from the farm seed
  select m.id into v_o1_f1 from public.farm_membership m join auth.users u on u.id = m.user_id
   where u.email = 'owner1@lima.test'  and m.farm_id = v_farm1;
  select m.id into v_w1_f1 from public.farm_membership m join auth.users u on u.id = m.user_id
   where u.email = 'worker1@lima.test' and m.farm_id = v_farm1;
  select m.id into v_o2_f2 from public.farm_membership m join auth.users u on u.id = m.user_id
   where u.email = 'owner2@lima.test'  and m.farm_id = v_farm2;
  select m.id into v_o1_f2 from public.farm_membership m join auth.users u on u.id = m.user_id
   where u.email = 'owner1@lima.test'  and m.farm_id = v_farm2;

  if v_o1_f1 is null or v_w1_f1 is null or v_o2_f2 is null or v_o1_f2 is null then
    raise exception 'Run the farm seed first (users, farms and memberships are missing).';
  end if;

  -- species ids (from the registry DDL)
  select species_id into v_sp_swine   from public.species where species_name = 'Swine';
  select species_id into v_sp_chicken from public.species where species_name = 'Chicken';
  select species_id into v_sp_cattle  from public.species where species_name = 'Cattle';
  select species_id into v_sp_goat    from public.species where species_name = 'Goat';
  select species_id into v_sp_duck    from public.species where species_name = 'Duck';

  if v_sp_swine is null or v_sp_chicken is null or v_sp_cattle is null
     or v_sp_goat is null or v_sp_duck is null then
    raise exception 'Species are missing. Run the species seed at the end of the registry DDL.';
  end if;

  -- -------------------------------------------------------------------
  -- sample breeds (test data only)
  -- -------------------------------------------------------------------
  insert into public.breed (species_id, breed_name) values
    (v_sp_swine,   'Large White'),
    (v_sp_swine,   'Landrace'),
    (v_sp_swine,   'Duroc'),
    (v_sp_chicken, 'Native'),
    (v_sp_chicken, 'Rhode Island Red'),
    (v_sp_cattle,  'Brahman'),
    (v_sp_goat,    'Boer'),
    (v_sp_duck,    'Pekin')
  on conflict (species_id, breed_name) do nothing;

  -- -------------------------------------------------------------------
  -- animal groups
  -- -------------------------------------------------------------------
  insert into public.animal_group
    (animal_group_id, farm_id, species_id, breed_id, group_name, sex,
     date_established, initial_head_count, current_head_count, status, remarks)
  values
    -- Farm 1
    ('a0000000-0000-4000-8000-000000000001', v_farm1, v_sp_swine,
     (select breed_id from public.breed where species_id = v_sp_swine and breed_name = 'Large White'),
     'Piglets Batch 1', 'mixed', '2026-08-15', 8, 7, 'active',
     'Offspring of the sow Inday. One piglet died (see events).'),
    ('a0000000-0000-4000-8000-000000000002', v_farm1, v_sp_chicken,
     (select breed_id from public.breed where species_id = v_sp_chicken and breed_name = 'Native'),
     'Free-range Chickens', 'mixed', '2026-06-01', 8, 6, 'active',
     'Two sold in October.'),
    ('a0000000-0000-4000-8000-000000000003', v_farm1, v_sp_duck,
     null,
     'Ducks', 'mixed', '2026-07-10', 3, 3, 'active', null),
    -- Farm 2
    ('a0000000-0000-4000-8000-000000000004', v_farm2, v_sp_chicken,
     (select breed_id from public.breed where species_id = v_sp_chicken and breed_name = 'Rhode Island Red'),
     'Layer Flock A', 'female', '2026-05-01', 50, 48, 'active',
     'Two died in September.'),
    ('a0000000-0000-4000-8000-000000000005', v_farm2, v_sp_chicken,
     null,
     'Offspring Batch 3', 'female', '2026-09-01', 23, 23, 'active',
     'All female, tracked as a batch.')
  on conflict (animal_group_id) do nothing;

  -- -------------------------------------------------------------------
  -- individual animals
  -- -------------------------------------------------------------------
  insert into public.animal
    (animal_id, farm_id, species_id, breed_id, animal_group_id,
     identifier_number, name, sex, birth_date, current_status, remarks)
  values
    ('b0000000-0000-4000-8000-000000000001', v_farm1, v_sp_swine,
     (select breed_id from public.breed where species_id = v_sp_swine and breed_name = 'Large White'),
     null, 'F1-SOW-001', 'Inday', 'female', '2024-03-10', 'active', 'Mother of Piglets Batch 1'),
    ('b0000000-0000-4000-8000-000000000002', v_farm1, v_sp_cattle,
     (select breed_id from public.breed where species_id = v_sp_cattle and breed_name = 'Brahman'),
     null, 'F1-COW-001', 'Mutya', 'female', '2023-05-01', 'active', null),
    ('b0000000-0000-4000-8000-000000000003', v_farm1, v_sp_cattle,
     (select breed_id from public.breed where species_id = v_sp_cattle and breed_name = 'Brahman'),
     null, 'F1-COW-002', 'Bunso', 'male', '2025-02-20', 'active', 'Born on the farm'),
    ('b0000000-0000-4000-8000-000000000004', v_farm1, v_sp_goat,
     (select breed_id from public.breed where species_id = v_sp_goat and breed_name = 'Boer'),
     null, 'F1-GOAT-001', 'Bining', 'female', '2025-01-15', 'active', null),
    ('b0000000-0000-4000-8000-000000000005', v_farm1, v_sp_goat,
     (select breed_id from public.breed where species_id = v_sp_goat and breed_name = 'Boer'),
     null, 'F1-GOAT-002', 'Ambo', 'male', '2025-01-15', 'sold', 'Sold in October'),
    ('b0000000-0000-4000-8000-000000000006', v_farm2, v_sp_chicken,
     null, null, 'F2-ROOSTER-001', 'Tandang', 'male', '2026-01-10', 'active', null)
  on conflict (animal_id) do nothing;

  -- -------------------------------------------------------------------
  -- photo (placeholder path only; no file exists in Storage)
  -- -------------------------------------------------------------------
  insert into public.animal_photos (animal_photo_id, animal_id, farm_id, file_path, is_primary) values
    ('d0000000-0000-4000-8000-000000000001',
     'b0000000-0000-4000-8000-000000000001', v_farm1,
     'test/farm1/sow-inday.jpg', true)
  on conflict (animal_photo_id) do nothing;

  -- -------------------------------------------------------------------
  -- lifecycle events
  -- every individual animal has an entry event; groups only have changes
  -- -------------------------------------------------------------------
  insert into public.lifecycle_event
    (lifecycle_event_id, farm_id, animal_id, animal_group_id,
     event_type, event_date, head_count_affected, recorded_by_membership_id, remarks)
  values
    -- Farm 1: entries of individual animals
    ('c0000000-0000-4000-8000-000000000001', v_farm1, 'b0000000-0000-4000-8000-000000000001', null,
     'purchased', '2024-04-01', null, v_o1_f1, null),
    ('c0000000-0000-4000-8000-000000000002', v_farm1, 'b0000000-0000-4000-8000-000000000002', null,
     'purchased', '2024-01-15', null, v_o1_f1, null),
    ('c0000000-0000-4000-8000-000000000003', v_farm1, 'b0000000-0000-4000-8000-000000000003', null,
     'born',      '2025-02-20', null, v_o1_f1, null),
    ('c0000000-0000-4000-8000-000000000004', v_farm1, 'b0000000-0000-4000-8000-000000000004', null,
     'purchased', '2025-09-01', null, v_o1_f1, null),
    ('c0000000-0000-4000-8000-000000000005', v_farm1, 'b0000000-0000-4000-8000-000000000005', null,
     'purchased', '2025-09-01', null, v_o1_f1, null),
    -- Farm 1: exit of one animal
    ('c0000000-0000-4000-8000-000000000006', v_farm1, 'b0000000-0000-4000-8000-000000000005', null,
     'sold',      '2026-10-05', null, v_o1_f1, null),
    -- Farm 1: partial group changes
    ('c0000000-0000-4000-8000-000000000007', v_farm1, null, 'a0000000-0000-4000-8000-000000000001',
     'died',      '2026-09-20', 1, v_w1_f1, 'Vomiting and dehydration'),
    ('c0000000-0000-4000-8000-000000000008', v_farm1, null, 'a0000000-0000-4000-8000-000000000002',
     'sold',      '2026-10-10', 2, v_o1_f1, null),
    -- Farm 2
    ('c0000000-0000-4000-8000-000000000009', v_farm2, null, 'a0000000-0000-4000-8000-000000000004',
     'died',      '2026-09-12', 2, v_o1_f2, 'Recorded by owner1 in the Worker role'),
    ('c0000000-0000-4000-8000-000000000010', v_farm2, 'b0000000-0000-4000-8000-000000000006', null,
     'purchased', '2026-01-10', null, v_o2_f2, null)
  on conflict (lifecycle_event_id) do nothing;
end $$;


-- delete from public.lifecycle_event where lifecycle_event_id::text like 'c0000000-%';
-- delete from public.animal_photos   where animal_photo_id::text   like 'd0000000-%';
-- delete from public.animal          where animal_id::text         like 'b0000000-%';
-- delete from public.animal_group    where animal_group_id::text   like 'a0000000-%';
-- breeds are shared lookups: remove only if you want to start over
-- delete from public.breed;