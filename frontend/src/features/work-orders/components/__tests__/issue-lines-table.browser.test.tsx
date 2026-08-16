import { IssueLinesTable } from '@/features/work-orders/components/issue-lines-table'
import { partsStockByWarehouseQuery } from '@/features/work-orders/queries/parts-stock-by-warehouse-query'
import type { IssueLineOut } from '@/lib/api/generated/types.ts/issueLineOut'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { expect, test } from 'vitest'
import { render } from 'vitest-browser-react'

const PROJECT_ID = 1

// Welder issue line = деталь (part) + qty; без material/length.
const WELDER_LINE: IssueLineOut = {
  id: 1,
  work_order_id: 1,
  material_stock_lot_id: null,
  material_stock_item_id: null,
  stock_item_id: null,
  part_id: 50,
  quantity: 3,
  actual_quantity: null,
  required_quantity_snapshot: 3,
  available_quantity_snapshot: 2,
  deficit_quantity_snapshot: 1,
  notes: '',
  material_name: null,
  material_code: null,
  material_length_mm: null,
  material_unit_short_name: null,
  part_name: 'Деталь А',
  part_code: 'P-A',
  assembly_name: null,
  assembly_code: null,
}

function createTestQueryClient() {
  const c = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Number.POSITIVE_INFINITY } },
  })
  c.setQueryData(partsStockByWarehouseQuery(PROJECT_ID).queryKey, [
    {
      part_id: 50,
      warehouses: [{ warehouse_id: 1, warehouse_code: 'W-1', warehouse_name: 'Склад 1', qty: 2 }],
    },
  ])
  return c
}

function wrapper(c: QueryClient) {
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={c}>{children}</QueryClientProvider>
  )
}

test('welder issue table shows part, шт unit and source warehouse from query', async () => {
  const screen = render(
    <IssueLinesTable lines={[WELDER_LINE]} woType="welder" projectId={PROJECT_ID} />,
    { wrapper: wrapper(createTestQueryClient()) },
  )
  await expect.element(screen.getByText('Деталь А')).toBeVisible()
  await expect.element(screen.getByText('шт')).toBeVisible()
  // Склад береться з partsStockByWarehouseQuery (де лежать наявні штуки).
  await expect.element(screen.getByText('W-1')).toBeVisible()
})
