import { CutterWoDetail } from '@/features/work-orders/components/cutter-wo-detail'
import {
  woGoodsReceiptsQuery,
  woMaterialIssuesQuery,
  woProductionReportsQuery,
} from '@/features/work-orders/queries/phase12-queries'
import {
  getAppsDeficitsApiGetProjectDeficitsQueryKey,
  getAppsWorkordersApiListCutPlanLinesQueryKey,
  getAppsWorkordersApiListCutPlanPlacementsQueryKey,
  getAppsWorkordersApiListIssueLinesQueryKey,
  getAppsWorkordersApiListOutputLinesQueryKey,
  getAppsWorkordersApiListTaskLinesQueryKey,
} from '@/lib/api/generated/endpoints'
import type { CutPlanLineOut } from '@/lib/api/generated/types.ts/cutPlanLineOut'
import type { CutPlanPlacementOut } from '@/lib/api/generated/types.ts/cutPlanPlacementOut'
import type { DeficitsResponse } from '@/lib/api/generated/types.ts/deficitsResponse'
import type { IssueLineOut } from '@/lib/api/generated/types.ts/issueLineOut'
import type { OutputLineOut } from '@/lib/api/generated/types.ts/outputLineOut'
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

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

// --- Fixtures ---------------------------------------------------------------

const WO_ID = 1

// ADR-0004: two-state WorkOrderOut — `issued_at` / `cancelled_at` пішли,
// тримаємо лише `posted_at` як єдиний transition-stamp.
const WO_CUTTER: WorkOrderOut = {
  id: WO_ID,
  project_id: 1,
  number: 'WO-CUT-001',
  work_order_type: 'cutter',
  status: 'draft',
  posted_at: null,
  work_date: '2026-04-26',
  kerf_mm: '3.0',
  remnant_threshold_mm: 500,
  allow_join_from_two: false,
  notes: '',
  created_by_id: 1,
  created_at: '2026-04-25T10:00:00.000Z',
}

const ISSUE_LINE: IssueLineOut = {
  id: 1001,
  work_order_id: WO_ID,
  material_stock_lot_id: null,
  material_stock_item_id: 100,
  stock_item_id: null,
  quantity: 5,
  actual_quantity: null,
  required_quantity_snapshot: 5,
  available_quantity_snapshot: 12,
  deficit_quantity_snapshot: 0,
  notes: '',
  material_name: 'Лист 4 мм',
  material_code: 'M-001',
  material_length_mm: 6000,
  material_unit_short_name: 'шт',
  part_id: null,
  part_name: null,
  part_code: null,
  assembly_name: null,
  assembly_code: null,
}

const OUTPUT_LINE: OutputLineOut = {
  id: 2001,
  work_order_id: WO_ID,
  part_id: 50,
  assembly_id: null,
  quantity: 4,
  actual_quantity: null,
  storekeeper_id: null,
  notes: '',
  part_name: 'Стійка-А',
  part_code: 'P-101',
  part_length_mm: 1500,
  part_drawing_sheet_no: 'СБ-12',
  part_drawing_pdf_page: 3,
  part_drawing_pdf_url: '/media/drawings/test.pdf',
  assembly_name: null,
  assembly_code: null,
}

const DEFICITS: DeficitsResponse = {
  project: { id: 1, code: 'P1', name: 'Test' },
  summary: {
    distinct_parts_required: 1,
    parts_with_deficit: 1,
    total_part_required_units: 4,
    total_part_deficit_units: 2,
    total_part_deficit_weight_kg: '0',
    total_part_made_units: 0,
    distinct_assemblies_required: 0,
    total_assemblies_required_units: 0,
    total_assemblies_made_units: 0,
    total_assemblies_on_stock_units: 0,
    total_assemblies_buildable_units: 0,
    assemblies_with_deficit: 0,
    top_level_assemblies_deficit: 0,
  },
  tree: [],
  parts_index: [
    {
      id: 50,
      code: 'P-101',
      name: 'Стійка-А',
      material_code: 'M-001',
      required: 4,
      made: 2,
      deficit: 2,
    },
  ],
  assemblies_index: [],
}

const CUT_PLAN_LINE: CutPlanLineOut = {
  id: 4001,
  work_order_id: WO_ID,
  task_line_id: null,
  output_line_id: 2001,
  source_material_stock_lot_id: null,
  source_material_stock_item_id: 100,
  source_length_mm: 6000,
  segment_length_mm: 4500,
  kerf_mm: '3.0',
  remnant_length_mm: 1200,
  scrap_length_mm: 300,
  sort_order: 0,
}

const CUT_PLAN_PLACEMENT: CutPlanPlacementOut = {
  id: 5001,
  cut_plan_line_id: CUT_PLAN_LINE.id,
  // Backend schema reports `task_line_id` as a non-nullable number on
  // placements (cutter ops always tie back to a task line). Use a sentinel
  // for the test fixture; the cutter view ignores it for rendering.
  task_line_id: 0,
  output_line_id: 2001,
  part_id: 50,
  part_code_snapshot: 'P-101',
  part_length_mm: 1500,
  is_join_segment: false,
  sort_order: 0,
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

function seed(qc: QueryClient): void {
  qc.setQueryData(getAppsWorkordersApiListIssueLinesQueryKey(WO_ID), [ISSUE_LINE])
  qc.setQueryData(getAppsWorkordersApiListOutputLinesQueryKey(WO_ID), [OUTPUT_LINE])
  qc.setQueryData(getAppsWorkordersApiListCutPlanLinesQueryKey(WO_ID), [CUT_PLAN_LINE])
  // Cutter detail also renders a TaskLines section now (post-Phase 11) — seed
  // empty so the suspense query resolves without hitting the network.
  qc.setQueryData(getAppsWorkordersApiListTaskLinesQueryKey(WO_ID), [])
  // Per-row placements — must be seeded for each cut-plan line ID.
  qc.setQueryData(getAppsWorkordersApiListCutPlanPlacementsQueryKey(CUT_PLAN_LINE.id), [
    CUT_PLAN_PLACEMENT,
  ])
  // OutputLinesTable reads deficits via projectDeficitsQuery — seed the
  // project-scoped data so the «Кількість якої не вистачає» column resolves.
  qc.setQueryData(getAppsDeficitsApiGetProjectDeficitsQueryKey(WO_CUTTER.project_id), DEFICITS)
  // CutterWoDetail also renders MIN / PR / GR document sections, each of
  // which runs `useSuspenseQuery` on its per-WO list + the shared users list.
  // Seed empty arrays so the suspense boundaries resolve without hitting the
  // network (otherwise the global Suspense fallback blanks the whole tree).
  qc.setQueryData(woMaterialIssuesQuery(WO_CUTTER.project_id, WO_ID).queryKey, [])
  qc.setQueryData(woProductionReportsQuery(WO_CUTTER.project_id, WO_ID).queryKey, [])
  qc.setQueryData(woGoodsReceiptsQuery(WO_ID).queryKey, [])
  qc.setQueryData(['references', 'users'], [])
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
 * CutterWoDetail renders WoHeaderTitle which uses TanStack `<Link>` for the
 * back-to-list anchor. Without RouterContextProvider, `useRouter()` returns
 * null and the entire tree throws. Wrap with the stub.
 */
function withQueryClient(qc: QueryClient) {
  const router = createStubRouter()
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>
      <RouterContextProvider router={router}>
        <Suspense fallback={<div>loading</div>}>{children}</Suspense>
      </RouterContextProvider>
    </QueryClientProvider>
  )
}

afterEach(() => {
  vi.clearAllMocks()
})

// --- Tests -----------------------------------------------------------------

test('renders core sections (cut plan + issue + output)', async () => {
  const qc = createTestQueryClient()
  seed(qc)
  const screen = render(<CutterWoDetail wo={WO_CUTTER} />, { wrapper: withQueryClient(qc) })

  // ADR-0003 removed the legacy "Повернення на склад" inline section — returns
  // тепер живуть у `WoGoodsReceiptsSection` як прийом з цеху, асерт-якорь
  // переходить на reality post-refactor.
  await expect.element(screen.getByText('План розкрою')).toBeVisible()
  await expect.element(screen.getByText('Видача матеріалів')).toBeVisible()
  await expect.element(screen.getByText('Випуск')).toBeVisible()
  // Cut-plan row uses the placement label "P-101"
  await expect.element(screen.getByText('P-101').first()).toBeVisible()
  // Issue row anchor
  await expect.element(screen.getByText('Лист 4 мм').first()).toBeVisible()
  // Output row anchor
  await expect.element(screen.getByText('Стійка-А')).toBeVisible()
})

test('clicking the Optimize trigger opens the OptimizeModal', async () => {
  const qc = createTestQueryClient()
  seed(qc)
  const screen = render(<CutterWoDetail wo={WO_CUTTER} />, { wrapper: withQueryClient(qc) })

  await screen.getByTestId('cutter-optimize-trigger').click()
  // Modal title is "Запустити оптимізацію розкрою?" — assert via portal'd dialog content.
  await expect.element(screen.getByText('Запустити оптимізацію розкрою?').first()).toBeVisible()
})
