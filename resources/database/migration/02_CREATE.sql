-- ---------------------------------------------------------------------
-- 5. farm_membership
--    The invitation FK is added in step 7 (circular reference).
-- ---------------------------------------------------------------------
create table public.farm_membership (
  id             uuid        primary key default gen_random_uuid(),
  user_id        uuid        not null references auth.users (id) on delete restrict,
  farm_id        uuid        not null references public.farm (farm_id) on delete cascade,
  role_id        smallint    not null references public.role (role_id),
  invitation_id  uuid        unique,   -- null for the farm creator's own Owner membership
  status         text        not null default 'active'
                             check (status in ('active', 'removed')),
  joined_at      timestamptz not null default now(),
  updated_at     timestamptz not null default now(),

  -- one membership per person per farm
  constraint uq_membership_user_farm unique (user_id, farm_id),
  -- lets other tables prove "this membership belongs to this farm"
  constraint uq_membership_id_farm   unique (id, farm_id)
);

-- ---------------------------------------------------------------------
-- 6. farm_invitation
--    invited_by is checked against the SAME farm via (id, farm_id).
-- ---------------------------------------------------------------------
create table public.farm_invitation (
  invitation_id  uuid        primary key default gen_random_uuid(),
  farm_id        uuid        not null references public.farm (farm_id) on delete cascade,
  role_id        smallint    not null references public.role (role_id),
  invited_by     uuid        not null,  -- membership id of the inviter
  email          text,
  phone          text,
  token_hash     text        not null unique,  -- store only the hash of the link token
  status         text        not null default 'pending'
                             check (status in ('pending', 'accepted', 'expired', 'cancelled')),
  expires_at     timestamptz not null,
  created_at     timestamptz not null default now(),
  accepted_at    timestamptz,

  constraint chk_invitation_contact
    check (email is not null or phone is not null),
  constraint chk_invitation_email_lower
    check (email is null or email = lower(email)),
  constraint chk_invitation_expiry
    check (expires_at > created_at),
  constraint chk_invitation_accepted
    check ((status = 'accepted') = (accepted_at is not null)),

  -- lets farm_membership prove "this invitation belongs to this farm"
  constraint uq_invitation_id_farm unique (invitation_id, farm_id),

  -- inviter must be a membership in the same farm
  constraint fk_invitation_inviter
    foreign key (invited_by, farm_id)
    references public.farm_membership (id, farm_id)
);

-- ---------------------------------------------------------------------
-- 7. Close the circle: membership -> invitation (same farm)
--    Skipped automatically when invitation_id is null.
-- ---------------------------------------------------------------------
alter table public.farm_membership
  add constraint fk_membership_invitation
  foreign key (invitation_id, farm_id)
  references public.farm_invitation (invitation_id, farm_id);



create or replace function public.remove_farm_membership(
  p_farm_id uuid,
  p_membership_id uuid
)
returns setof public.farm_membership
language sql
security definer
set search_path = ''
as $$
  update public.farm_membership as target
  set status = 'removed'
  where target.farm_id = p_farm_id
    and target.id = p_membership_id
    and target.status = 'active'
    and target.role_id <> 1
    and target.user_id <> (select auth.uid())
    and exists (
      select 1
      from public.farm_membership as owner_membership
      where owner_membership.farm_id = p_farm_id
        and owner_membership.user_id = (select auth.uid())
        and owner_membership.role_id = 1
        and owner_membership.status = 'active'
    )
  returning target.*;
$$;

revoke all on function public.remove_farm_membership(uuid, uuid) from public;
revoke all on function public.remove_farm_membership(uuid, uuid) from anon;
grant execute on function public.remove_farm_membership(uuid, uuid) to authenticated;
