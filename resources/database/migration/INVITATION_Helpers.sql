ALTER TABLE public.farm_invitation ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Farm owners can read invitations"
    ON public.farm_invitation;
CREATE POLICY "Farm owners can read invitations"
    ON public.farm_invitation
    FOR SELECT
    TO authenticated
    USING (
        EXISTS (
            SELECT 1
            FROM public.farm_membership AS membership
            WHERE membership.farm_id = farm_invitation.farm_id
              AND membership.user_id = (SELECT auth.uid())
              AND membership.role_id = 1
              AND membership.status = 'active'
        )
    );

DROP POLICY IF EXISTS "Farm owners can create invitations"
    ON public.farm_invitation;
CREATE POLICY "Farm owners can create invitations"
    ON public.farm_invitation
    FOR INSERT
    TO authenticated
    WITH CHECK (
        EXISTS (
            SELECT 1
            FROM public.farm_membership AS membership
            WHERE membership.id = farm_invitation.invited_by
              AND membership.farm_id = farm_invitation.farm_id
              AND membership.user_id = (SELECT auth.uid())
              AND membership.role_id = 1
              AND membership.status = 'active'
        )
    );

DROP POLICY IF EXISTS "Farm owners can delete invitations"
    ON public.farm_invitation;
CREATE POLICY "Farm owners can delete invitations"
    ON public.farm_invitation
    FOR DELETE
    TO authenticated
    USING (
        EXISTS (
            SELECT 1
            FROM public.farm_membership AS membership
            WHERE membership.farm_id = farm_invitation.farm_id
              AND membership.user_id = (SELECT auth.uid())
              AND membership.role_id = 1
              AND membership.status = 'active'
        )
    );


DROP POLICY IF EXISTS farm_invitation_select_recipient_email
ON public.farm_invitation;

CREATE POLICY farm_invitation_select_recipient_email
ON public.farm_invitation
FOR SELECT
TO authenticated
USING (
    email IS NOT NULL
    AND lower(email) = lower((SELECT auth.jwt() ->> 'email'))
);




create or replace function public.accept_farm_invitation(p_token_hash text)
returns jsonb
language plpgsql
security definer
set search_path = pg_catalog, public, auth
as $$
declare
    invitation_row public.farm_invitation%rowtype;
    current_user_id uuid := auth.uid();
    current_email text := lower(
        nullif(trim(coalesce(auth.jwt() ->> 'email', '')), '')
    );
    current_phone text := nullif(
        trim(coalesce(auth.jwt() ->> 'phone', '')),
        ''
    );
begin
    if current_user_id is null then
        raise exception 'Authentication is required'
            using errcode = '28000';
    end if;

    select *
    into invitation_row
    from public.farm_invitation
    where token_hash = p_token_hash
    for update;

    if not found then
        return jsonb_build_object('result', 'not_found');
    end if;

    if invitation_row.status <> 'pending' then
        return jsonb_build_object('result', 'invalid_state');
    end if;

    if invitation_row.expires_at <= now() then
        return jsonb_build_object('result', 'expired');
    end if;

    if not (
        (
            invitation_row.email is not null
            and current_email is not null
            and lower(trim(invitation_row.email)) = current_email
        )
        or (
            invitation_row.phone is not null
            and current_phone is not null
            and trim(invitation_row.phone) = current_phone
        )
    ) then
        return jsonb_build_object('result', 'contact_mismatch');
    end if;

    insert into public.farm_membership (
        user_id,
        farm_id,
        role_id,
        invitation_id,
        status
    )
    values (
        current_user_id,
        invitation_row.farm_id,
        invitation_row.role_id,
        invitation_row.invitation_id,
        'active'
    );

    update public.farm_invitation
    set status = 'accepted',
        accepted_at = now()
    where invitation_id = invitation_row.invitation_id
    returning * into invitation_row;

    return jsonb_build_object(
        'result', 'accepted',
        'invitation', to_jsonb(invitation_row) - 'token_hash'
    );
end;
$$;

revoke all on function public.accept_farm_invitation(text) from public;
revoke all on function public.accept_farm_invitation(text) from anon;
grant execute on function public.accept_farm_invitation(text) to authenticated;


create or replace function public.decline_farm_invitation(
    p_token_hash text
)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
    v_invitation public.farm_invitation%rowtype;
    v_jwt_email text;
    v_jwt_phone text;
begin
    select *
    into v_invitation
    from public.farm_invitation
    where token_hash = p_token_hash
    limit 1;

    if not found then
        return jsonb_build_object('result', 'not_found');
    end if;

    v_jwt_email := lower(trim(coalesce(auth.jwt() ->> 'email', '')));
    v_jwt_phone := trim(coalesce(auth.jwt() ->> 'phone', ''));

    if not (
        (
            v_invitation.email is not null
            and lower(trim(v_invitation.email)) = v_jwt_email
            and v_jwt_email <> ''
        )
        or
        (
            v_invitation.phone is not null
            and trim(v_invitation.phone) = v_jwt_phone
            and v_jwt_phone <> ''
        )
    ) then
        return jsonb_build_object('result', 'contact_mismatch');
    end if;

    if v_invitation.expires_at <= now() then
        return jsonb_build_object('result', 'expired');
    end if;

    if v_invitation.status <> 'pending' then
        return jsonb_build_object('result', 'invalid_state');
    end if;

    update public.farm_invitation
    set status = 'declined'
    where invitation_id = v_invitation.invitation_id
      and status = 'pending';

    if not found then
        return jsonb_build_object('result', 'invalid_state');
    end if;

    select *
    into v_invitation
    from public.farm_invitation
    where invitation_id = v_invitation.invitation_id;

    return jsonb_build_object(
        'result', 'declined',
        'invitation', to_jsonb(v_invitation)
    );

end;
$$;

revoke all on function public.decline_farm_invitation(text) from public;

grant execute on function public.decline_farm_invitation(text) to authenticated;


alter table public.farm_invitation
  drop constraint if exists farm_invitation_status_check;

alter table public.farm_invitation
  add constraint farm_invitation_status_check
  check (
    status in (
      'pending',
      'accepted',
      'declined',
      'expired',
      'cancelled'
    )
  );
