-- allows an authenticated user to retrieve a farm's name only if their email address matches an invitation for that farm.
create or replace function public.get_invited_farm_name(p_farm_id uuid)
returns table (farm_name text)
language sql
stable
security definer
set search_path = ''
as $function$
    select f.farm_name::text
    from public.farm as f
    where f.farm_id = p_farm_id
      and auth.uid() is not null
      and exists (
          select 1
          from public.farm_invitation as i
          where i.farm_id = f.farm_id
            and pg_catalog.lower(pg_catalog.btrim(i.email))
                = pg_catalog.lower(
                    pg_catalog.btrim(auth.jwt() ->> 'email')
                )
      )
    limit 1
$function$;

revoke all on function public.get_invited_farm_name(uuid) from public, anon;
grant execute on function public.get_invited_farm_name(uuid) to authenticated;
