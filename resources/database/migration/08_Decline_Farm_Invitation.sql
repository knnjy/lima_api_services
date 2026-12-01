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