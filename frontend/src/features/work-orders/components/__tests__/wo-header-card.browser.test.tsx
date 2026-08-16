import { WoHeaderCard } from '@/features/work-orders/components/wo-header-card'
import { WoHeaderTitle } from '@/features/work-orders/components/wo-header-title'
import { WoStatusRail } from '@/features/work-orders/components/wo-status-rail'
import type { WorkOrderOut } from '@/lib/api/generated/types.ts/workOrderOut'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  RouterContextProvider,
  createMemoryHistory,
  createRootRoute,
  createRouter,
} from '@tanstack/react-router'
import type { ReactNode } from 'react'
import { Suspense } from 'react'
import { afterEach, expect, test, vi } from 'vitest'
import { render } from 'vitest-browser-react'

// Sonner is global in app shell; tests don't need a real Toaster — calls
// no-op without a host. Stubbing keeps headless runs stable.
vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

// --- Fixtures ---------------------------------------------------------------

// ADR-0004: WorkOrderOut shape trimmed to two-state lifecycle — `issued_at`
// and `cancelled_at` removed; only `posted_at` remains as a transition stamp.
const WO_DRAFT: WorkOrderOut = {
  id: 42,
  project_id: 1,
  number: 'WO-DRAFT-042',
  work_order_type: 'cutter',
  status: 'draft',
  posted_at: null,
  work_date: '2026-04-26',
  kerf_mm: '3.0',
  remnant_threshold_mm: 500,
  allow_join_from_two: false,
  notes: 'Ручна перевірка геометрії.',
  created_by_id: 1,
  created_at: '2026-04-25T10:00:00.000Z',
}

const WO_POSTED: WorkOrderOut = {
  ...WO_DRAFT,
  id: 43,
  number: 'WO-POSTED-043',
  status: 'posted',
  posted_at: '2026-04-25T17:00:00.000Z',
}

// --- Helpers ---------------------------------------------------------------

function createTestQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: Number.POSITIVE_INFINITY },
      mutations: { retry: false },
    },
  })
}

function withQueryClient(qc: QueryClient) {
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>
      <Suspense fallback={null}>{children}</Suspense>
    </QueryClientProvider>
  )
}

function createStubRouter() {
  const rootRoute = createRootRoute()
  return createRouter({
    routeTree: rootRoute,
    history: createMemoryHistory({ initialEntries: ['/'] }),
    trailingSlash: 'always',
  })
}

/**
 * WoHeaderTitle renders a TanStack `<Link>` (back-to-list); wrap with a
 * stub router context so the link's `useRouter()` hook resolves.
 */
function withQueryClientAndRouter(qc: QueryClient) {
  const router = createStubRouter()
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>
      <RouterContextProvider router={router}>
        <Suspense fallback={null}>{children}</Suspense>
      </RouterContextProvider>
    </QueryClientProvider>
  )
}

afterEach(() => {
  vi.clearAllMocks()
})

// --- Tests -----------------------------------------------------------------

test('header renders WO number, type pill and status badge for a draft', async () => {
  const qc = createTestQueryClient()
  // WO number + type pill + status badge live in WoHeaderTitle (post-refactor),
  // not WoHeaderCard. Render the title alongside the card so the assertions
  // still cover the canonical header chrome a draft user sees.
  const screen = render(
    <>
      <WoHeaderTitle wo={WO_DRAFT} />
      <WoHeaderCard wo={WO_DRAFT} />
    </>,
    { wrapper: withQueryClientAndRouter(qc) },
  )

  await expect.element(screen.getByText(WO_DRAFT.number)).toBeVisible()
  // Type pill — "Різальний" via messages.woType.cutter
  await expect.element(screen.getByText('Різальний')).toBeVisible()
  // Status badge — "Чернетка" (CSS `uppercase` is visual-only; DOM keeps the
  // canonical message). messages.status.draft === 'Чернетка'.
  await expect.element(screen.getByText('Чернетка')).toBeVisible()
})

test('disables editable inputs when WO is posted (read-only window)', async () => {
  const qc = createTestQueryClient()
  const screen = render(<WoHeaderCard wo={WO_POSTED} />, { wrapper: withQueryClient(qc) })

  // Pull all inline-cell inputs that the card renders (Date + Text fields).
  // canEditNotes('posted') → false → every InlineCell should be `disabled`.
  const inputs = Array.from(
    screen.container.querySelectorAll('input[data-slot="inline-cell"]'),
  ) as HTMLInputElement[]
  expect(inputs.length).toBeGreaterThan(0)
  for (const input of inputs) {
    expect(input.disabled).toBe(true)
  }
})

test('rail renders draft state machine: post + delete present, unpost hidden', async () => {
  const qc = createTestQueryClient()
  // ADR-0004: rail buttons are conditionally mounted via canPost/canUnpost/
  // canDelete predicates — the inapplicable ones are dropped from the DOM,
  // not rendered-disabled. `draft` should show post + delete only.
  const screen = render(
    <>
      <WoHeaderCard wo={WO_DRAFT} />
      <WoStatusRail wo={WO_DRAFT} />
    </>,
    { wrapper: withQueryClient(qc) },
  )

  const postBtn = screen.container.querySelector('[data-testid="wo-action-post"]')
  const unpostBtn = screen.container.querySelector('[data-testid="wo-action-unpost"]')
  const deleteBtn = screen.container.querySelector('[data-testid="wo-action-delete"]')

  expect(postBtn).not.toBeNull()
  expect(deleteBtn).not.toBeNull()
  expect(unpostBtn).toBeNull()
})

test('rail renders posted state machine: unpost present, post + delete hidden', async () => {
  const qc = createTestQueryClient()
  // `posted` mirrors the draft case — only the reversible `unpost` should
  // mount; post/delete drop from the DOM until the user pulls the WO back
  // into draft.
  const screen = render(
    <>
      <WoHeaderCard wo={WO_POSTED} />
      <WoStatusRail wo={WO_POSTED} />
    </>,
    { wrapper: withQueryClient(qc) },
  )

  const postBtn = screen.container.querySelector('[data-testid="wo-action-post"]')
  const unpostBtn = screen.container.querySelector('[data-testid="wo-action-unpost"]')
  const deleteBtn = screen.container.querySelector('[data-testid="wo-action-delete"]')

  expect(unpostBtn).not.toBeNull()
  expect(postBtn).toBeNull()
  expect(deleteBtn).toBeNull()
})
