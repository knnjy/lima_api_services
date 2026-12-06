do $$
declare
  v_owner1  uuid;
  v_worker1 uuid;
  v_owner2  uuid;

  v_farm1   constant uuid := '11111111-1111-4111-8111-111111111111';
  v_farm2   constant uuid := '22222222-2222-4222-8222-222222222222';

  r_owner   constant smallint := 1;  -- role.role_id for Owner
  r_worker  constant smallint := 2;  -- role.role_id for Worker
begin
  select id into v_owner1  from auth.users where email = 'owner1@lima.test';
  select id into v_worker1 from auth.users where email = 'worker1@lima.test';
  select id into v_owner2  from auth.users where email = 'owner2@lima.test';

  if v_owner1 is null or v_worker1 is null or v_owner2 is null then
    raise exception 'Create owner1@lima.test, worker1@lima.test and owner2@lima.test in Authentication > Users first.';
  end if;

  -- profiles (first_name and last_name are required)
  insert into public.profile (user_id, first_name, last_name) values
    (v_owner1,  'Test', 'OwnerOne'),
    (v_worker1, 'Test', 'WorkerOne'),
    (v_owner2,  'Test', 'OwnerTwo')
  on conflict (user_id) do nothing;

  insert into public.user_preferences (user_id) values
    (v_owner1), (v_worker1), (v_owner2)
  on conflict (user_id) do nothing;

  -- farms
  insert into public.farm (farm_id, farm_name, created_by) values
    (v_farm1, 'Test Farm 1 (mixed, Camarines Sur)', v_owner1),
    (v_farm2, 'Test Farm 2 (poultry, Pasig)',       v_owner2)
  on conflict (farm_id) do nothing;

  -- memberships (invitation_id stays null: creator's Owner membership, plus direct test joins)
  insert into public.farm_membership (user_id, farm_id, role_id) values
    (v_owner1,  v_farm1, r_owner),   -- owner1 owns Farm 1
    (v_worker1, v_farm1, r_worker),  -- worker1 works on Farm 1
    (v_owner2,  v_farm2, r_owner),   -- owner2 owns Farm 2
    (v_owner1,  v_farm2, r_worker)   -- owner1 is only a Worker on Farm 2
  on conflict (user_id, farm_id) do nothing;
end $$;



select f.farm_name,
       u.email,
       r.role_name,
       m.status
from public.farm_membership m
join public.farm f      on f.farm_id = m.farm_id
join auth.users u       on u.id = m.user_id
join public.role r      on r.role_id = m.role_id
order by f.farm_name, r.role_id, u.email;


select * from species;