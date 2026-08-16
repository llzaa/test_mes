import { MaterialAutoFillDialog } from '@/features/work-orders/components/material-auto-fill-dialog'
import {
  getAppsBomApiListPartsQueryKey,
  getAppsCatalogApiListMaterialsQueryKey,
  getAppsDeficitsApiGetProjectDeficitsQueryKey,
  getAppsInventoryApiListMaterialStockLotsQueryKey,
} from '@/lib/api/generated/endpoints'
import type { DeficitsResponse } from '@/lib/api/generated/types.ts/deficitsResponse'
import type { MaterialOut } from '@/lib/api/generated/types.ts/materialOut'
import type { PaginatedMaterialStockLots } from '@/lib/api/generated/types.ts/paginatedMaterialStockLots'
import type { PartSchema } from '@/lib/api/generated/types.ts/partSchema'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { afterEach, expect, test, vi } from 'vitest'
import { render } from 'vitest-browser-react'

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

const WO_ID = 42
const PROJECT_ID = 7

const MATERIAL_A: MaterialOut = {
  id: 1,
  code: 'M-A',
  name: 'Smuga 100x3',
  default_unit_id: null,
  group_id: null,
  group_path: [],
  notes: '',
  is_active: true,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}
const MATERIAL_B: MaterialOut = { ...MATERIAL_A, id: 2, code: 'M-B', name: 'Truba 50x50' }
const MATERIAL_C: MaterialOut = { ...MATERIAL_A, id: 3, code: 'M-C', name: 'Bez deficitu' }

const PART_A1: PartSchema = {
  id: 101,
  code: 'PA-1',
  name: 'Балка A1',
  material_id: 1,
  length_mm: 1500,
  unit_weight_kg: null,
  drawing_sheet_id: null,
}
const PART_A2: PartSchema = { ...PART_A1, id: 102, code: 'PA-2', name: 'Балка A2', length_mm: 2000 }
const PART_B1: PartSchema = { ...PART_A1, id: 201, code: 'PB-1', name: 'Труба B1', material_id: 2 }
const PART_C1: PartSchema = { ...PART_A1, id: 301, code: 'PC-1', name: 'Деталь C1', material_id: 3 }

const DEFICITS: DeficitsResponse = {
  project: { id: PROJECT_ID, code: 'XX', name: 'Test' },
  summary: {
    distinct_parts_required: 4,
    parts_with_deficit: 3,
    total_part_required_units: 15,
    total_part_deficit_units: 12,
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
      id: PART_A1.id,
      code: PART_A1.code,
      name: PART_A1.name,
      material_code: 'M-A',
      required: 5,
      made: 1,
      deficit: 4,
    },
    {
      id: PART_A2.id,
      code: PART_A2.code,
      name: PART_A2.name,
      material_code: 'M-A',
      required: 3,
      made: 0,
      deficit: 3,
    },
    {
      id: PART_B1.id,
      code: PART_B1.code,
      name: PART_B1.name,
      material_code: 'M-B',
      required: 5,
      made: 0,
      deficit: 5,
    },
    {
      id: PART_C1.id,
      code: PART_C1.code,
      name: PART_C1.name,
      material_code: 'M-C',
      required: 2,
      made: 2,
      deficit: 0,
    },
  ],
  assemblies_index: [],
}

const STOCK_LOTS: PaginatedMaterialStockLots = {
  items: [
    {
      id: 1,
      project_id: PROJECT_ID,
      material_id: 1,
      warehouse_id: null,
      quantity: 7,
      length_mm: 6000,
      width_mm: null,
      height_mm: null,
      weight_kg: null,
      origin: 'receipt',
      notes: '',
      is_deleted: false,
      receipt_line_id: null,
      created_at: '2026-01-01T00:00:00Z',
    },
    {
      id: 2,
      project_id: PROJECT_ID,
      material_id: 3,
      warehouse_id: null,
      quantity: 9,
      length_mm: 4000,
      width_mm: null,
      height_mm: null,
      weight_kg: null,
      origin: 'receipt',
      notes: '',
      is_deleted: false,
      receipt_line_id: null,
      created_at: '2026-01-01T00:00:00Z',
    },
  ],
  total: 2,
  limit: 1000,
  offset: 0,
}

function makeQc() {
  return new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
}

const LOTS_QUERY_PARAMS = {
  limit: 1000,
  include_cross_project_warehouses: true,
} as const

function seed(qc: QueryClient, lots: PaginatedMaterialStockLots = STOCK_LOTS) {
  qc.setQueryData(getAppsBomApiListPartsQueryKey(PROJECT_ID), [PART_A1, PART_A2, PART_B1, PART_C1])
  qc.setQueryData(getAppsCatalogApiListMaterialsQueryKey(), [MATERIAL_A, MATERIAL_B, MATERIAL_C])
  qc.setQueryData(getAppsDeficitsApiGetProjectDeficitsQueryKey(PROJECT_ID), DEFICITS)
  qc.setQueryData(
    getAppsInventoryApiListMaterialStockLotsQueryKey(PROJECT_ID, LOTS_QUERY_PARAMS),
    lots,
  )
}

function withQc(qc: QueryClient) {
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  )
}

afterEach(() => {
  vi.restoreAllMocks()
})

test('renders materials filtered to those with deficit (default toggle ON), sorted desc', async () => {
  const qc = makeQc()
  seed(qc)
  const screen = render(
    <MaterialAutoFillDialog
      open={true}
      onOpenChange={() => {}}
      workOrderId={WO_ID}
      projectId={PROJECT_ID}
      existingPartIds={new Set()}
    />,
    { wrapper: withQc(qc) },
  )

  // M-A (deficit 7) and M-B (deficit 5) shown; M-C (deficit 0) hidden by toggle.
  await expect.element(screen.getByText('Smuga 100x3')).toBeVisible()
  await expect.element(screen.getByText('Truba 50x50')).toBeVisible()
  expect(screen.container.ownerDocument.body.textContent).not.toContain('Bez deficitu')
})

test('selecting a material populates preview with deficit parts and default-all-checked', async () => {
  const qc = makeQc()
  seed(qc)
  const screen = render(
    <MaterialAutoFillDialog
      open={true}
      onOpenChange={() => {}}
      workOrderId={WO_ID}
      projectId={PROJECT_ID}
      existingPartIds={new Set()}
    />,
    { wrapper: withQc(qc) },
  )

  const row = screen.container.ownerDocument.querySelector(
    `[data-testid="autofill-material-row-${MATERIAL_A.id}"]`,
  ) as HTMLElement
  expect(row).not.toBeNull()
  row.click()

  await expect.element(screen.getByText('Балка A1')).toBeVisible()
  await expect.element(screen.getByText('Балка A2')).toBeVisible()
  // Submit label includes count = 2 (both parts pre-selected).
  await expect.element(screen.getByText('Додати 2 деталі')).toBeVisible()
})

test('preview skips Parts already in task_lines (existingPartIds)', async () => {
  const qc = makeQc()
  seed(qc)
  const screen = render(
    <MaterialAutoFillDialog
      open={true}
      onOpenChange={() => {}}
      workOrderId={WO_ID}
      projectId={PROJECT_ID}
      existingPartIds={new Set([PART_A1.id])}
    />,
    { wrapper: withQc(qc) },
  )

  const row = screen.container.ownerDocument.querySelector(
    `[data-testid="autofill-material-row-${MATERIAL_A.id}"]`,
  ) as HTMLElement
  row.click()

  await expect.element(screen.getByText('Балка A2')).toBeVisible()
  expect(screen.container.ownerDocument.body.textContent).not.toContain('Балка A1')
  await expect.element(screen.getByText('Додати 1 деталь')).toBeVisible()
})

test('submits bulk-from-material payload with selected parts + deficit qty', async () => {
  const fetchSpy = vi.spyOn(window, 'fetch').mockResolvedValueOnce(
    new Response(
      JSON.stringify({
        created: [
          { id: 5001, work_order_id: WO_ID, part_id: PART_A1.id, quantity: 4 },
          { id: 5002, work_order_id: WO_ID, part_id: PART_A2.id, quantity: 3 },
        ],
        skipped_part_ids: [],
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } },
    ),
  )

  const onOpenChange = vi.fn()
  const qc = makeQc()
  seed(qc)
  const screen = render(
    <MaterialAutoFillDialog
      open={true}
      onOpenChange={onOpenChange}
      workOrderId={WO_ID}
      projectId={PROJECT_ID}
      existingPartIds={new Set()}
    />,
    { wrapper: withQc(qc) },
  )

  const row = screen.container.ownerDocument.querySelector(
    `[data-testid="autofill-material-row-${MATERIAL_A.id}"]`,
  ) as HTMLElement
  row.click()

  await screen.getByTestId('autofill-submit').click()

  await vi.waitFor(() => {
    expect(fetchSpy).toHaveBeenCalledTimes(1)
  })
  const call = fetchSpy.mock.calls[0]
  if (!call) throw new Error('fetch not called')
  const url = typeof call[0] === 'string' ? call[0] : (call[0] as URL).toString()
  expect(url).toContain(`/api/work-orders/${WO_ID}/task-lines/bulk-from-material`)
  const init = call[1] as RequestInit
  const body = JSON.parse(init.body as string)
  expect(body.material_id).toBe(MATERIAL_A.id)
  const partIds = body.part_quantities.map((p: { part_id: number }) => p.part_id).sort()
  expect(partIds).toEqual([PART_A1.id, PART_A2.id])
  // qty == deficit
  const qtyByPart = new Map(
    body.part_quantities.map((p: { part_id: number; quantity: number }) => [p.part_id, p.quantity]),
  )
  expect(qtyByPart.get(PART_A1.id)).toBe(4)
  expect(qtyByPart.get(PART_A2.id)).toBe(3)
})

test('deficit-only toggle off reveals materials without deficit', async () => {
  const qc = makeQc()
  seed(qc)
  const screen = render(
    <MaterialAutoFillDialog
      open={true}
      onOpenChange={() => {}}
      workOrderId={WO_ID}
      projectId={PROJECT_ID}
      existingPartIds={new Set()}
    />,
    { wrapper: withQc(qc) },
  )

  // Click the deficit-only toggle to disable it.
  const toggle = screen.container.ownerDocument.getElementById(
    'autofill-toggle-deficit',
  ) as HTMLElement
  toggle.click()

  await expect.element(screen.getByText('Bez deficitu')).toBeVisible()
})

test('T11: cross-project material shows badge and disables row when stock is only cross-project', async () => {
  // Material A has all stock in foreign-project warehouse (requires_transfer=true).
  // Material B has its own-project stock.
  const lotsWithCross: PaginatedMaterialStockLots = {
    items: [
      {
        id: 10,
        project_id: PROJECT_ID,
        material_id: MATERIAL_A.id,
        warehouse_id: 99,
        lot_project_id: 999,
        quantity: 5,
        length_mm: 6000,
        width_mm: null,
        height_mm: null,
        weight_kg: null,
        origin: 'receipt',
        notes: '',
        is_deleted: false,
        receipt_line_id: null,
        created_at: '2026-01-01T00:00:00Z',
        requires_transfer: true,
      },
      {
        id: 11,
        project_id: PROJECT_ID,
        material_id: MATERIAL_B.id,
        warehouse_id: 7,
        lot_project_id: PROJECT_ID,
        quantity: 8,
        length_mm: 4000,
        width_mm: null,
        height_mm: null,
        weight_kg: null,
        origin: 'receipt',
        notes: '',
        is_deleted: false,
        receipt_line_id: null,
        created_at: '2026-01-01T00:00:00Z',
        requires_transfer: false,
      },
    ],
    total: 2,
    limit: 1000,
    offset: 0,
  }

  const qc = makeQc()
  seed(qc, lotsWithCross)
  const screen = render(
    <MaterialAutoFillDialog
      open={true}
      onOpenChange={() => {}}
      workOrderId={WO_ID}
      projectId={PROJECT_ID}
      existingPartIds={new Set()}
    />,
    { wrapper: withQc(qc) },
  )

  // Row for cross-only material A has badge + aria-disabled.
  const rowA = screen.container.ownerDocument.querySelector(
    `[data-testid="autofill-material-row-${MATERIAL_A.id}"]`,
  ) as HTMLElement
  expect(rowA).not.toBeNull()
  expect(rowA.getAttribute('aria-disabled')).toBe('true')
  expect(rowA.getAttribute('data-requires-transfer')).toBe('true')
  const badgeA = screen.container.ownerDocument.querySelector(
    `[data-testid="autofill-cross-badge-${MATERIAL_A.id}"]`,
  )
  expect(badgeA).not.toBeNull()
  // Clicking the disabled row must not populate preview.
  rowA.click()
  expect(rowA.getAttribute('data-selected')).toBe('false')

  // Material B (own-project) has no badge and stays selectable.
  const rowB = screen.container.ownerDocument.querySelector(
    `[data-testid="autofill-material-row-${MATERIAL_B.id}"]`,
  ) as HTMLElement
  expect(rowB).not.toBeNull()
  expect(rowB.getAttribute('aria-disabled')).toBeNull()
  expect(
    screen.container.ownerDocument.querySelector(
      `[data-testid="autofill-cross-badge-${MATERIAL_B.id}"]`,
    ),
  ).toBeNull()
})
