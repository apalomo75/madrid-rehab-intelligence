-- Run once in a dedicated Supabase project. Never expose the mri schema.
begin;
create schema mri;
revoke all on schema mri from public, anon, authenticated;
create table mri.members (
  slot smallint primary key check (slot between 1 and 4),
  user_id uuid unique not null references auth.users(id) on delete cascade,
  enabled boolean not null default true,
  municipalities boolean not null default false,
  figures boolean not null default false,
  granted_at timestamptz not null default clock_timestamp()
);
alter table mri.members enable row level security;
revoke all on table mri.members from public, anon, authenticated;

-- Re-enabling or moving a user must never bring back an old browser session.
create function mri.bump() returns trigger language plpgsql set search_path = '' as $$
begin
  new.granted_at := clock_timestamp();
  return new;
end;
$$;
create trigger changed before update on mri.members
for each row execute function mri.bump();

-- PostgREST verifies the bearer JWT. No subject, role or session supplied as RPC parameters.
create function public.mri_access() returns jsonb
language sql stable security definer set search_path = '' as $$
  select jsonb_build_object(
    'role', case when m.slot = 1 then 'owner' else 'reader' end,
    'uid', m.user_id,
    'municipalities', m.municipalities,
    'figures', m.figures,
    'expires', (auth.jwt()->>'exp')::bigint
  )
  from mri.members m
  join auth.users u on u.id=m.user_id
  join auth.sessions s on s.user_id=m.user_id
  where m.user_id=auth.uid() and m.enabled
    and auth.role()='authenticated'
    and u.email_confirmed_at is not null and u.deleted_at is null
    and (u.banned_until is null or u.banned_until <= now())
    and s.id=(auth.jwt()->>'session_id')::uuid
    and s.created_at >= m.granted_at
    and (s.not_after is null or s.not_after > now())
    and (auth.jwt()->>'exp')::bigint > extract(epoch from now())
    and auth.jwt()->'amr' @> '[{"method":"password"}]'::jsonb;
$$;
revoke all on function public.mri_access() from public, anon, authenticated;
grant execute on function public.mri_access() to authenticated;
commit;
