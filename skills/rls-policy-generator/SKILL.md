---
name: rls-policy-generator
description: Conventions for Supabase migrations and RLS policies — migration files, SECURITY DEFINER helper functions, policies, and how to test them. Use when creating a migration, adding or changing a table, writing or fixing an RLS policy or database function, or when rows are visible to the wrong user.
---

# Supabase Migrations & RLS Policies

## Before writing SQL

- **Tenancy:** follow the tenancy model in the project CLAUDE.md's Database section (user-, team-, org-scoped or single-tenant), and the helper and role names it gives. The examples below use an org-scoped `organization_id`; swap in the project's own.
- **Never assume column names** — check the existing migrations in `supabase/migrations/`.
- **Unsure of syntax?** Check it against the docs via Jina Reader first: `https://r.jina.ai/https://supabase.com/docs/guides/database/postgres/row-level-security`, `https://r.jina.ai/https://www.postgresql.org/docs/current/sql-createpolicy.html`.

## Migrations

- Create the file with `supabase migration new <descriptive_name>` → `supabase/migrations/YYYYMMDDHHMMSS_descriptive_name.sql` (e.g. `…_create_checklists_table.sql`, `…_fix_observations_rls.sql`).
- Idempotent: `create table if not exists`, `create index if not exists`, `create or replace function`, and `drop policy if exists` / `drop trigger if exists` before re-creating (there is no `create policy if not exists`).
- Every table: `id uuid primary key default gen_random_uuid()`; `created_at` and `updated_at timestamptz not null default now()`, with the project's existing `updated_at` trigger function (find its name in the migrations); explicit `on delete` on every foreign key; an index on every foreign key and every column a policy filters on; `enable row level security` in the same migration.
- End with rollback instructions as comments:
  ```sql
  -- ROLLBACK:
  -- drop table if exists public.checklists cascade;
  ```
- Run it locally first: `supabase db reset` applies every migration to the local stack; then run the policy tests there.
- Apply through the project's own `supabase` MCP server (`.mcp.json`) or its linked CLI. Never through an account-level Supabase connector unless you've confirmed it targets this project — it can reach every project in the account, production included.
- Check `supabase --version` first. CLI 3.x targets the **local** database unless you pass `--remote` (2.x targets the linked project by default — run the same steps without `--remote`). On 3.x:
  1. `supabase db push --remote --dry-run` — show the user which migrations will run.
  2. `supabase db push --remote` once they approve; it asks for confirmation, and non-interactive runs need `--yes`, so add it only after that approval.
  3. `supabase migration list --remote` — every local migration should show in the Remote column.

## Helper functions

A policy that needs data from another table, or from its own, goes through a helper:

```sql
create schema if not exists private;

-- The caller's org. Adapt table/column to the project's tenancy model.
create or replace function private.current_org_id()
returns uuid
language sql
stable
security definer
set search_path = ''
as $$
  select p.organization_id
  from public.profiles p
  where p.id = (select auth.uid())
$$;

revoke execute on function private.current_org_id() from public, anon;
grant usage on schema private to authenticated;
grant execute on function private.current_org_id() to authenticated;
```

- **Schema:** `private` for helpers that only policies call (not exposed through the Data API, so clients can't call them); `public` only for functions the app calls as RPCs. Never `auth`.
- **`security definer` + `set search_path = ''`**, with every name schema-qualified (`public.profiles`, `auth.uid()`); an unqualified name fails with "relation does not exist", and an unpinned search path lets a caller substitute their own object.
- **Revoke EXECUTE from `public, anon`:** Supabase grants `anon` and `authenticated` EXECUTE on new `public` functions explicitly, so revoking from `public` alone leaves them callable. Then grant USAGE on the schema and EXECUTE on the function to the roles whose policies call the helper — policies run as the querying role, and without the grants they fail with "permission denied for schema private" or "permission denied for function".
- **Auth check inside:** derive the caller from `(select auth.uid())` instead of trusting an argument, so a direct call reveals nothing beyond the caller's own data.
- **Call it as `(select private.current_org_id())`** in policies: the `select` makes Postgres evaluate it once per statement instead of once per row.
- **No same-table subqueries inside RLS:** a policy on `profiles` that selects from `profiles` — or two tables whose policies read each other — fails with "infinite recursion detected in policy for relation". Put the lookup in a helper: it runs as its owner, `postgres`, which bypasses RLS, so the policy doesn't re-apply. (It stays recursive if the owner lacks `bypassrls` or the table has `force row level security`.)

## Policies

```sql
alter table public.observations enable row level security;

drop policy if exists "observations_select" on public.observations;
create policy "observations_select" on public.observations
  for select to authenticated
  using (organization_id = (select private.current_org_id()));

drop policy if exists "observations_insert" on public.observations;
create policy "observations_insert" on public.observations
  for insert to authenticated
  with check (organization_id = (select private.current_org_id()));

drop policy if exists "observations_update" on public.observations;
create policy "observations_update" on public.observations
  for update to authenticated
  using (organization_id = (select private.current_org_id()))
  with check (organization_id = (select private.current_org_id()));

drop policy if exists "observations_delete" on public.observations;
create policy "observations_delete" on public.observations
  for delete to authenticated
  using (organization_id = (select private.current_org_id()));
```

- Name the role on every policy (`to authenticated`). A policy without `to` also runs for `anon`, which has no EXECUTE on the helper, so anon requests error instead of returning nothing.
- UPDATE: `using` picks the rows, `with check` validates the new row; omit `with check` and Postgres reuses `using` for it. An UPDATE that reads columns (`where`, `returning`) also needs a SELECT policy that lets the row through.
- Role checks (e.g. admin-only delete) go through a helper that reads the project's own role names.
- Views bypass RLS by default (they run as their owner, `postgres`). Create them `with (security_invoker = true)` so the underlying tables' policies apply to the caller.

### Restrictions are `as restrictive`

Permissive policies are OR'ed, so a permissive "can't edit" policy restricts nothing — the regular update policy still lets the row through. Restrictive policies are AND'ed onto the permissive ones (and need at least one permissive policy to grant access at all):

```sql
-- Rows older than 30 days are read-only
drop policy if exists "observations_update_recent_only" on public.observations;
create policy "observations_update_recent_only" on public.observations
  as restrictive for update to authenticated
  using (created_at > now() - interval '30 days');

-- Verified rows can't be edited. `with check (true)`: without it the `using`
-- is reused for the new row, which would also block verifying a row.
drop policy if exists "observations_verified_locked" on public.observations;
create policy "observations_verified_locked" on public.observations
  as restrictive for update to authenticated
  using (status <> 'verified')
  with check (true);
```

### Public lookups go through an RPC, never an anon SELECT policy

RLS filters rows, not columns: an anon policy like `using (status = 'pending')` hands every column (email, code) of every pending invitation to anyone. Give `invitations` no anon policy; the invite screen calls an RPC that returns only what it shows:

```sql
create or replace function public.validate_invite(code text)
returns table (organization_name text, role text, expires_at timestamptz)
language sql
stable
security definer
set search_path = ''
as $$
  select o.name, i.role, i.expires_at
  from public.invitations i
  join public.organizations o on o.id = i.organization_id
  where i.code = validate_invite.code  -- qualified: a bare `code` is the column and matches every row
    and i.status = 'pending'
    and i.expires_at > now()
$$;

revoke execute on function public.validate_invite(text) from public;
grant execute on function public.validate_invite(text) to anon, authenticated;
```

Client: `supabase.rpc('validate_invite', { code })`.

Supabase warns against `security definer` functions in an exposed schema: anyone who may EXECUTE them runs them with the owner's rights. A public RPC like this one is the deliberate exception — it takes the secret as input, returns fixed columns, never writes, and every other definer function stays in `private`.

## Testing policies

Impersonate a user inside a transaction, then roll back:

```sql
begin;
set local role authenticated;
set local request.jwt.claims = '{"sub": "<user-uuid>", "role": "authenticated"}';
select auth.uid();                          -- the impersonated user
select count(*) from public.observations;   -- only that user's tenant
update public.observations set title = 'x' where status = 'verified';  -- expect UPDATE 0
rollback;
```

Run it as two users in different tenants and as `anon` (`set local role anon;`). `row_security = off` is not a bypass: for normal roles it makes any RLS-affected query error.

Keep the cases as a regression suite: `supabase test new observations_rls` creates a pgTAP file under `supabase/tests/`, and `supabase test db` runs the suite against the local stack.

List a table's policies (`permissive` shows PERMISSIVE or RESTRICTIVE):

```sql
select policyname, permissive, roles, cmd, qual, with_check
from pg_policies
where schemaname = 'public' and tablename = 'observations';
```

## Checklist

- [ ] Column names checked in the migrations; tenancy per the project CLAUDE.md
- [ ] Migration made with `supabase migration new`, idempotent, rollback comment at the end
- [ ] RLS enabled; a policy per operation the app performs, each with `to <role>`
- [ ] UPDATE policies have `using` and `with check`; restrictions are `as restrictive`
- [ ] No policy queries its own table; helpers are `security definer`, `set search_path = ''`, fully qualified, EXECUTE revoked from `public, anon`, schema USAGE and EXECUTE granted where policies need them
- [ ] Functions in policies wrapped in `(select …)`; foreign keys and policy columns indexed
- [ ] No anon SELECT policy on a table — public lookups go through a narrow RPC; views use `security_invoker = true`
- [ ] Tested locally as two tenants and as `anon`; applied with a dry run first (`--remote` on CLI 3.x), through the project's own MCP/CLI
