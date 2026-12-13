# [Project name]

[One line: what it is and who it's for.]

| | |
|-|-|
| Domain | `example.com` |
| Database | Supabase `[project-ref]` via this repo's `.mcp.json` or linked CLI |
| Deploy | [Vercel team / Netlify / EAS …] |
| Stack | [Next.js 16 + React 19 + Tailwind 4 / Expo SDK … / Flutter …] |

## Commands

```bash
npm run dev
npm run type-check
npm run lint
npm test
npm run build
```

Done = type-check, lint, test and build all pass. [Edit to this project's real gate — one definition, here only.]

## Conventions

[Only rules specific to this codebase that Claude would not infer from reading it. Delete lines that don't apply. Examples:]
- [i18n: all UI text via `useTranslations()`; locales fi, en, sv]
- [Mutations: toast on success and error; `disabled={isPending}` + spinner + loading text]
- [Errors: `catch (error: unknown)` + `instanceof Error`]
- [Data: TanStack Query — invalidate after mutations; guard `isLoading` and `isError`]
- [Responsive: mobile-first, `lg:` breakpoints]

## Database

[Tenancy model · RLS helpers (schema + name) · key tables · how migrations get applied — 3 to 6 lines.]

## Gotchas

[Traps that still exist today, one line each. Fixed bugs and their stories go to `tasks/lessons.md`.]

## Now

[At most 5 lines, overwritten each session — never appended: what's in flight, what's next. History goes to `tasks/changelog.md`.]

## Pointers

- Lessons `tasks/lessons.md` · Changelog `tasks/changelog.md` · Handoff `tasks/handoff.md`
- [Non-obvious files only — Claude can find `src/components/` by itself]
