import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { render } from 'vitest-browser-react'

import { ReportFiltersPanel } from '../ReportFiltersPanel'
import type { StockMovementsFilter } from '../schemas'

// The panel loads filter options via useQuery; wrap in a QueryClient.
// Option queries hit no server in tests (they stay loading/error) — the
// date inputs and grouping tabs render regardless, which is what we assert.
function WithQuery({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>
}

describe('ReportFiltersPanel', () => {
  const value: StockMovementsFilter = {
    period_from: '2026-01-01',
    period_to: '2026-12-31',
    preset: 'by_warehouse',
    warehouse_ids: null,
    project_ids: null,
    group_ids: null,
  }

  it('renders date inputs and grouping tabs, with no submit button', async () => {
    const screen = render(
      <WithQuery>
        <ReportFiltersPanel value={value} onChange={() => {}} />
      </WithQuery>,
    )
    await expect.element(screen.getByText('Період з')).toBeVisible()
    await expect.element(screen.getByLabelText('Період з')).toHaveValue('2026-01-01')
    await expect.element(screen.getByText('За складом')).toBeVisible()
    await expect.element(screen.getByText('За матеріалом')).toBeVisible()
    // Live filters — the old "Сформувати" submit button must be gone.
    expect(screen.getByText('Сформувати')).not.toBeInTheDocument()
  })

  it('calls onChange when a grouping tab is clicked (live, no submit)', async () => {
    const onChange = vi.fn()
    const screen = render(
      <WithQuery>
        <ReportFiltersPanel value={value} onChange={onChange} />
      </WithQuery>,
    )
    await screen.getByText('За матеріалом').click()
    expect(onChange).toHaveBeenCalledTimes(1)
    expect(onChange.mock.calls[0]?.[0]).toMatchObject({ preset: 'by_material' })
  })
})
