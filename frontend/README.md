# MES Frontend

React 19 + TanStack Router file-based + TanStack Query Suspense queries + Base UI + Tailwind v4 + Bun.

## Quick start

```bash
bun install
bun run dev          # http://localhost:5173
bun run typecheck    # tsc --noEmit
bun run lint         # biome check
bun run test         # vitest unit tests
bun run test:browser # vitest browser-mode component tests
bun run test:e2e     # playwright golden paths
bun run build        # production build → dist/
bun run lighthouse   # LHCI budgets gate
```

## Architecture

- **Routing:** file-based; routes under `src/routes/`. Auth guard at `_authenticated.tsx`. Project context at `_authenticated/projects/$projectId/_layout.tsx`.
- **Data:** TanStack Query Suspense queries triggered from route `loader`s. Auth via Django Session cookies; CSRF via `lib/api/fetcher.ts`.
- **UI:** Base UI Components (Combobox, etc.) + shadcn/ui (Dialog, Tooltip, Select). Tailwind v4 (`@theme` in `src/index.css`). IBM Plex Sans/Mono self-hosted via @fontsource.
- **Forms:** React Hook Form + Zod (multi-field); Zod safeParse + form actions (single-purpose).
- **Inline edit:** `useOptimistic` + RHF `onBlur` per cell.
- **State:** TQ for server state, Zustand for ephemeral UI; no Redux.

## Testing

- Unit + browser: vitest. Browser tests use `@vitest/browser-playwright` provider; render via `src/test/router-stub.tsx::renderWithRouter()` for any component using `<Link>` / route hooks.
- E2E: Playwright. 10 golden paths documented in `tests/e2e/README.md`. WCAG AA enforced via `@axe-core/playwright`.
- Coverage: vitest browser-mode `--coverage` (V8 provider). Per-file >70% on critical components.

## Tooling

- **Bun** as runtime + package manager.
- **Biome** for format + lint.
- **Husky + lint-staged + commitlint** for git hooks. Conventional Commits style.
- **Knip** for dead-code sweep (`bun knip`).
- **Lighthouse CI** for perf budgets (`bun run lighthouse`).

## See also

- `docs/superpowers/specs/2026-04-26-frontend-redesign-v3-architecture.md` — architecture spec
- `docs/superpowers/specs/2026-04-26-frontend-redesign-v2-brief.md` — UI/UX brief
- `AGENTS.md` — project conventions (root)
