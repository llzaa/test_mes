import { createFileRoute, redirect } from '@tanstack/react-router'
import { z } from 'zod'

// Legacy route — the "Складські залишки" report is now the `balances` view of
// /reports/stock-movements. Redirect (forwarding any filters in the URL) so old
// bookmarks keep working. Passthrough schema keeps every incoming query param.
const SearchSchema = z.object({}).passthrough()

export const Route = createFileRoute('/_app/reports/stock-balances')({
  validateSearch: SearchSchema,
  beforeLoad: ({ search }) => {
    throw redirect({
      to: '/reports/stock-movements/',
      search: { ...search, view: 'balances' },
    })
  },
})
