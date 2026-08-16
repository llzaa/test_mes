# E2E golden paths (per W6 plan §T6.2)

Ten golden paths cover the core user flows in the MES frontend. Each path maps to one or more Playwright tests in the files below.

| # | Description | File | Test name |
|---|---|---|---|
| 1 | Login flow | `auth.spec.ts` | `"valid credentials login → /projects"` |
| 2 | Projects list → dashboard | `smoke.spec.ts` | `"click project row navigates to dashboard (golden path #2)"` |
| 3 | WO list filter → URL state | `w3-read-screens.spec.ts` | `"WO list 'Тип' filter changes URL search params + reset clears them"` |
| 4 | Create cutter WO → opens detail | `w4-wo-mutations.spec.ts` | `"Create cutter WO opens detail in draft"` |
| 5 | Inline edit WO line qty | `w4-wo-mutations.spec.ts` | `"Inline edit planned qty on draft autosaves on blur"` *(skipped if no seeded draft with lines)* |
| 6 | Issue WO → state amber | `w4-wo-mutations.spec.ts` | `"Issue button transitions draft → issued"` |
| 7 | Post WO → state emerald | `w4-wo-mutations.spec.ts` | `"Post button transitions issued → posted"` |
| 8 | Cancel WO with reason → state red | `w4-wo-mutations.spec.ts` | `"Cancel with reason transitions to cancelled"` |
| 9 | BOM tree expand/collapse | `w3-read-screens.spec.ts` | `"BOM tree expand/collapse reveals child rows (golden path #9)"` |
| 10 | Theme toggle | `smoke.spec.ts` | `"theme toggle changes data-theme attribute"` |

## Notes

- Path #5 (inline edit) is conditionally skipped when no seeded draft WO with issue lines is present. This is expected behaviour — run `./scripts/dev-reset.sh` to restore deterministic seed state. All other 9 paths run unconditionally against any backend state.
- All tests except the W4 serial describe run in parallel (`fullyParallel: true` in `playwright.config.ts`). The W4 describe is `test.describe.serial` because the create→issue→post chain shares backend state.

## Axe a11y assertions (T6.3)

All golden paths run `scanA11y()` after final state. The helper lives at `tests/e2e/axe-helper.ts`.

**Standard:** WCAG 2.0 + 2.1 AA (tags: `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`). 0 violations gate.

**Surfaces scanned (14 axe assertions across 4 files):**
- `/login` — standalone form (no shell), and with inline error state
- `/projects` — authenticated shell (sidebar + header + projects table), and after theme toggle
- `/projects/:id` — project dashboard (KPI cards)
- `/projects/:id/bom` — BOM tree (initial render + after expand/collapse)
- `/projects/:id/deficits` — deficits tree with KPI cards
- `/stock` — global stock page (warehouse strip + filters + table)
- `/projects/:id/receipts` — receipts list
- `/projects/:id/transactions` — transactions log
- `/projects/:id/work-orders` — WO list (default state)
- `/projects/:id/work-orders/:id` — WO detail in draft, issued (with confirm dialog open), posted, and cancelled states

**a11y fixes applied (T6.3):**
- `--muted-foreground` darkened 47%→40%: table header contrast 4.28→≥5.2:1 ✓
- `--status-draft` darkened to 40%: badge contrast ≥5.2:1 ✓
- `--status-issued` darkened to 30%: badge contrast ≥5.4:1 ✓
- `--status-posted` darkened to 23%: badge contrast ≥5.5:1 ✓
- `--status-cancelled` darkened to 38%: badge contrast ≥5.1:1 ✓
- `--primary` darkened 50%→45%: submit button white text contrast ≥4.5:1 ✓
- `--destructive` darkened 55%→40%: error text on white ≥4.5:1 ✓
- `deficits-tree.tsx`: `text-amber-600`→`text-amber-700` (shortfall caret + value) ✓
- `transactions-log-table.tsx`: all colored type badges `text-*-700`→`text-*-800` ✓
- `index.css`: Sonner `richColors` success toast text overridden to `hsl(140, 100%, 18%)` ≥4.5:1 ✓
- W4 cancel test: `waitForSelector([data-slot="cancel-wo-dialog"], detached)` before axe scan to avoid scanning animating-out ghost button
