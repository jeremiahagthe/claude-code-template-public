# Lessons Learned

> One line per non-obvious bug or correction: `YYYY-MM-DD | root cause | prevention`. Grep before adding; skip duplicates. (Rule: `~/.claude/CLAUDE.md` → Project memory.)

| Date | Root cause | Prevention |
|------|------------|------------|
| YYYY-MM-DD | [What actually caused it] | [What stops it happening again] |

---

## Known gotchas (seed — delete what doesn't apply to this stack)

### React / TanStack Query
- Async side effects in a `useState` initializer never re-run — use `useEffect`.
- DB mutations on every `onChange` of a text input — debounce, or save `onBlur`.
- TanStack mutation objects in a `useEffect` dependency array re-trigger the effect every render.
- `mutateAsync()` without try/catch swallows the error — wrap it and show a user-visible error.

### Supabase / Postgres
See the `rls-policy-generator` skill: same-table subqueries in RLS, `search_path = ''`, SECURITY DEFINER grants, checking column names before writing a migration.
