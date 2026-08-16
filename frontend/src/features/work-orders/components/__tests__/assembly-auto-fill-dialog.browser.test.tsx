import { nomenclatureTreeQuery } from '@/features/bom/queries/nomenclature-tree-query'
import { AssemblyAutoFillDialog } from '@/features/work-orders/components/assembly-auto-fill-dialog'
import { assembliesAvailabilityQuery } from '@/features/work-orders/queries/availability-query'
import type { StructureTreeOut } from '@/lib/api/generated/types.ts/structureTreeOut'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { afterEach, expect, test, vi } from 'vitest'
import { render } from 'vitest-browser-react'

// Capture fill payload без мережі — хук замоканий. `vi.hoisted` бо vi.mock
// підіймається над оголошеннями (інакше TDZ на `fillMutate`).
const { fillMutate } = vi.hoisted(() => ({
  fillMutate: vi.fn().mockResolvedValue({ task_lines: [], issue_lines: [] }),
}))
vi.mock('@/features/work-orders/hooks/use-fill-from-assemblies', () => ({
  useFillFromAssemblies: () => ({ mutateAsync: fillMutate, isPending: false }),
}))

const PROJECT_ID = 1
const WO_ID = 7

// A-1 = {P-A×2, P-B×1}; A-2 = {P-A×3}; A-SUP містить під-вузол A-1.
const TREE: StructureTreeOut = {
  project_id: PROJECT_ID,
  top_level_assembly_ids: [10, 11, 12],
  orphan_part_ids: [],
  materials: [],
  parts: [
    {
      id: 50,
      code: 'P-A',
      name: 'Деталь А',
      material_id: 1,
      unit_weight_kg: null,
      is_active: true,
      group_id: null,
    },
    {
      id: 51,
      code: 'P-B',
      name: 'Деталь Б',
      material_id: 1,
      unit_weight_kg: null,
      is_active: true,
      group_id: null,
    },
  ],
  assemblies: [
    {
      id: 10,
      code: 'A-1',
      name: 'Вузол Один',
      quantity_planned: 1,
      unit_weight_kg: null,
      is_active: true,
      group_id: null,
      components: [
        { id: 1, quantity: 2, component_kind: 'DET', component_id: 50 },
        { id: 2, quantity: 1, component_kind: 'DET', component_id: 51 },
      ],
    },
    {
      id: 11,
      code: 'A-2',
      name: 'Вузол Два',
      quantity_planned: 1,
      unit_weight_kg: null,
      is_active: true,
      group_id: null,
      components: [{ id: 3, quantity: 3, component_kind: 'DET', component_id: 50 }],
    },
    {
      id: 12,
      code: 'A-SUP',
      name: 'Вузол з під-вузлом',
      quantity_planned: 1,
      unit_weight_kg: null,
      is_active: true,
      group_id: null,
      components: [{ id: 4, quantity: 1, component_kind: 'ASM', component_id: 10 }],
    },
  ],
}

const AVAIL = [
  { assembly_id: 10, max_buildable: 5 },
  { assembly_id: 11, max_buildable: 3 },
  { assembly_id: 12, max_buildable: null },
]

function createTestQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: Number.POSITIVE_INFINITY },
      mutations: { retry: false },
    },
  })
}

function seed(qc: QueryClient): void {
  qc.setQueryData(nomenclatureTreeQuery(PROJECT_ID).queryKey, TREE)
  qc.setQueryData(assembliesAvailabilityQuery(PROJECT_ID, WO_ID).queryKey, AVAIL)
}

function wrapper(qc: QueryClient) {
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  )
}

afterEach(() => {
  vi.clearAllMocks()
})

test('lists assemblies, blocks sub-assembly, groups shared parts, submits full set', async () => {
  const qc = createTestQueryClient()
  seed(qc)
  const screen = render(
    <AssemblyAutoFillDialog
      open
      onOpenChange={() => {}}
      workOrderId={WO_ID}
      projectId={PROJECT_ID}
      hasExistingTaskLines={false}
    />,
    { wrapper: wrapper(qc) },
  )

  await expect.element(screen.getByText('Вузол Один')).toBeVisible()
  await expect.element(screen.getByText('Вузол Два')).toBeVisible()
  // Вузол з під-вузлом — позначений бейджем (заблокований).
  await expect.element(screen.getByTestId('assembly-autofill-sub-badge-12')).toBeVisible()

  // Обрати A-1 → деталі P-A×2, P-B×1.
  await screen.getByTestId('assembly-autofill-row-10').click()
  await expect.element(screen.getByTestId('assembly-autofill-preview-50')).toBeVisible()
  await expect.element(screen.getByTestId('assembly-autofill-preview-51')).toBeVisible()

  // Додати A-2 → спільна деталь P-A групується у 2 + 3 = 5.
  await screen.getByTestId('assembly-autofill-row-11').click()
  await expect
    .element(screen.getByTestId('assembly-autofill-preview-50').getByText('5'))
    .toBeVisible()

  // Submit шле повний набір вузлів.
  await screen.getByTestId('assembly-autofill-submit').click()
  expect(fillMutate).toHaveBeenCalledWith({
    workOrderId: WO_ID,
    data: {
      assemblies: [
        { assembly_id: 10, quantity: 1 },
        { assembly_id: 11, quantity: 1 },
      ],
    },
  })
})

test('clicking the sub-assembly row does not add it to the cart', async () => {
  const qc = createTestQueryClient()
  seed(qc)
  const screen = render(
    <AssemblyAutoFillDialog
      open
      onOpenChange={() => {}}
      workOrderId={WO_ID}
      projectId={PROJECT_ID}
      hasExistingTaskLines={false}
    />,
    { wrapper: wrapper(qc) },
  )

  await screen.getByTestId('assembly-autofill-row-12').click()
  // Кошик лишається порожнім (плейсхолдер видно) → нічого не додалось.
  await expect
    .element(screen.getByText('Оберіть вузли зліва, щоб додати їх до завдання'))
    .toBeVisible()
  expect(fillMutate).not.toHaveBeenCalled()
})
