import {
  RouterContextProvider,
  createMemoryHistory,
  createRootRoute,
  createRouter,
} from '@tanstack/react-router'
import type { ReactNode } from 'react'
import { describe, expect, it } from 'vitest'
import { render } from 'vitest-browser-react'

import { ReportTable } from '../ReportTable'
import type { StockMovementsRow } from '../schemas'

// ---------------------------------------------------------------------------
// Router stub — ReportTable contains <Link> which needs router context
// ---------------------------------------------------------------------------

function createStubRouter() {
  const rootRoute = createRootRoute()
  return createRouter({
    routeTree: rootRoute,
    history: createMemoryHistory({ initialEntries: ['/'] }),
    trailingSlash: 'always',
  })
}

function WithRouter({ children }: { children: ReactNode }) {
  const router = createStubRouter()
  return <RouterContextProvider router={router}>{children}</RouterContextProvider>
}

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

const sampleRows: StockMovementsRow[] = [
  {
    level: 0,
    group_type: 'warehouse',
    group_id: 1,
    label: 'Козівка',
    unit_code: null,
    opening_balance: '0',
    receipt_qty: '5',
    issue_qty: '0',
    closing_balance: '5',
    drill_url: null,
  },
  {
    level: 1,
    group_type: 'nomenclature_group',
    group_id: 10,
    label: 'Лист',
    unit_code: 'м²',
    opening_balance: '0',
    receipt_qty: '5',
    issue_qty: '0',
    closing_balance: '5',
    drill_url: null,
  },
  {
    level: 2,
    group_type: 'material',
    group_id: 100,
    label: 'Лист 10мм',
    unit_code: 'м²',
    opening_balance: '0',
    receipt_qty: '5',
    issue_qty: '0',
    closing_balance: '5',
    drill_url: null,
  },
  {
    level: 3,
    group_type: 'document',
    group_id: 1000,
    label: 'KOZA-SR-0001 від 01.03.2026',
    unit_code: 'м²',
    opening_balance: '0',
    receipt_qty: '5',
    issue_qty: '0',
    closing_balance: '5',
    drill_url: '/stock-receipts/1000',
  },
]

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe('ReportTable', () => {
  it('renders groups and positions initially; documents hidden until expanded', async () => {
    const screen = render(
      <WithRouter>
        <ReportTable rows={sampleRows} />
      </WithRouter>,
    )
    await expect.element(screen.getByText('Козівка')).toBeVisible()
    await expect.element(screen.getByText('Лист 10мм')).toBeVisible()
    // Documents are the leaf detail — hidden by default, not exploded on load.
    expect(screen.getByText('KOZA-SR-0001 від 01.03.2026')).not.toBeInTheDocument()
  })

  it('clicking a position caret reveals its documents', async () => {
    const screen = render(
      <WithRouter>
        <ReportTable rows={sampleRows} />
      </WithRouter>,
    )
    // Position rows are collapsed by default → labelled "Розгорнути" (groups are
    // open → "Згорнути"; the toolbar buttons carry the "…все" suffix). exact
    // keeps them apart. Only the material is collapsed here.
    await screen.getByRole('button', { name: 'Розгорнути', exact: true }).click()
    await expect.element(screen.getByText('KOZA-SR-0001 від 01.03.2026')).toBeVisible()
  })

  it('collapsing a single group caret hides its descendants', async () => {
    const screen = render(
      <WithRouter>
        <ReportTable rows={sampleRows} />
      </WithRouter>,
    )
    await expect.element(screen.getByText('Лист 10мм')).toBeVisible()
    // Open groups are labelled exactly "Згорнути"; first = warehouse.
    const carets = screen.getByRole('button', { name: 'Згорнути', exact: true })
    await carets.first().click()
    await expect.element(screen.getByText('Лист 10мм')).not.toBeInTheDocument()
  })

  it('toolbar collapse-all folds groups; expand-all opens to positions, not documents', async () => {
    const screen = render(
      <WithRouter>
        <ReportTable rows={sampleRows} />
      </WithRouter>,
    )
    await expect.element(screen.getByText('Лист 10мм')).toBeVisible()
    // exact: substring matching would let "Згорнути все" also hit "роЗГОРНУТИ все".
    await screen.getByRole('button', { name: 'Згорнути все', exact: true }).click()
    await expect.element(screen.getByText('Козівка')).toBeVisible() // root group stays
    await expect.element(screen.getByText('Лист 10мм')).not.toBeInTheDocument() // folded away
    await screen.getByRole('button', { name: 'Розгорнути все', exact: true }).click()
    await expect.element(screen.getByText('Лист 10мм')).toBeVisible() // positions back…
    // …but documents stay collapsed (expand-all stops before the leaf detail).
    expect(screen.getByText('KOZA-SR-0001 від 01.03.2026')).not.toBeInTheDocument()
  })

  it('shows unit_code in its own column, not appended to each number', async () => {
    const row: StockMovementsRow = {
      level: 2,
      group_type: 'material',
      group_id: 1,
      label: 'Труба',
      unit_code: 'м',
      opening_balance: '816',
      receipt_qty: '540',
      issue_qty: '192',
      closing_balance: '1164',
      drill_url: null,
    }
    const screen = render(
      <WithRouter>
        <ReportTable rows={[row]} />
      </WithRouter>,
    )
    // Numbers render bare (no unit suffix). 1164 groups as "1 164" (NBSP).
    await expect.element(screen.getByText('540')).toBeVisible()
    await expect.element(screen.getByText('192')).toBeVisible()
    await expect.element(screen.getByText(/1\s?164/)).toBeVisible()
    // Unit lives in a dedicated cell.
    await expect.element(screen.getByText('м', { exact: true })).toBeVisible()
    // The old appended form must be gone.
    expect(screen.getByText('540 м')).not.toBeInTheDocument()
    // …and there IS a dedicated "Од." header.
    const headers = await headerTexts(screen)
    expect(headers).toContain('Од.')
  })

  const osvRow: StockMovementsRow = {
    level: 2,
    group_type: 'material',
    group_id: 1,
    label: 'Труба',
    unit_code: 'м',
    opening_balance: '816',
    receipt_qty: '540',
    issue_qty: '192',
    closing_balance: '1164',
    drill_url: null,
  }

  // Read column headers straight from the DOM: this engine's getByRole
  // ('columnheader') doesn't match the <th>, and render() exposes no container.
  // Await a header first so the table has mounted; auto-cleanup keeps the DOM
  // scoped to the current test.
  async function headerTexts(screen: ReturnType<typeof render>): Promise<(string | null)[]> {
    await expect.element(screen.getByText('Назва')).toBeVisible()
    return Array.from(document.querySelectorAll('thead th'), (th) => th.textContent)
  }

  it('movements view shows Назва · Од. + full ОСВ columns', async () => {
    const screen = render(
      <WithRouter>
        <ReportTable rows={[osvRow]} view="movements" />
      </WithRouter>,
    )
    const texts = await headerTexts(screen)
    expect(texts).toEqual(['Назва', 'Од.', 'Початок', 'Прихід', 'Витрата', 'Залишок'])
  })

  it('balances view shows Назва · Од. + only the closing-balance column', async () => {
    const screen = render(
      <WithRouter>
        <ReportTable rows={[osvRow]} view="balances" />
      </WithRouter>,
    )
    const texts = await headerTexts(screen)
    expect(texts).toEqual(['Назва', 'Од.', 'Залишок'])
    await expect.element(screen.getByText(/1\s?164/)).toBeVisible()
    expect(screen.getByText('540')).not.toBeInTheDocument()
  })

  it('consumption view shows Назва · Од. + only the issue column', async () => {
    const screen = render(
      <WithRouter>
        <ReportTable rows={[osvRow]} view="consumption" />
      </WithRouter>,
    )
    const texts = await headerTexts(screen)
    expect(texts).toEqual(['Назва', 'Од.', 'Витрата'])
    await expect.element(screen.getByText('192')).toBeVisible()
    expect(screen.getByText(/1\s?164/)).not.toBeInTheDocument()
  })

  it('group row with null unit_code leaves the unit cell empty', async () => {
    const groupRow: StockMovementsRow = {
      level: 0,
      group_type: 'warehouse',
      group_id: 1,
      label: 'Склад Головний',
      unit_code: null,
      opening_balance: '0',
      receipt_qty: '1200',
      issue_qty: '800',
      closing_balance: '400',
      drill_url: null,
    }
    const screen = render(
      <WithRouter>
        <ReportTable rows={[groupRow]} />
      </WithRouter>,
    )
    await expect.element(screen.getByText(/1\s?200/)).toBeVisible()
    await expect.element(screen.getByText('800')).toBeVisible()
    await expect.element(screen.getByText('400')).toBeVisible()
    // unit_code is null → no unit text rendered anywhere.
    expect(screen.getByText('м', { exact: true })).not.toBeInTheDocument()
  })
})
