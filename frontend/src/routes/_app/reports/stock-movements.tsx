import { createFileRoute } from '@tanstack/react-router'
import { z } from 'zod'

import { StockMovementsPage } from '@/features/reports/pages/stock-movements-page'
import { PresetEnum, ViewEnum } from '@/features/reports/schemas'
import { messages } from '@/lib/i18n/messages'

const now = new Date()
const currentYear = now.getFullYear()
const currentMonth = String(now.getMonth() + 1).padStart(2, '0')
const firstDay = `${currentYear}-${currentMonth}-01`
const lastDay = new Date(currentYear, now.getMonth() + 1, 0).toISOString().slice(0, 10)

const SearchSchema = z.object({
  period_from: z.string().default(firstDay),
  period_to: z.string().default(lastDay),
  preset: PresetEnum.default('by_warehouse'),
  view: ViewEnum.default('movements'),
  warehouse_ids: z.array(z.coerce.number()).optional(),
  project_ids: z.array(z.coerce.number()).optional(),
  group_ids: z.array(z.coerce.number()).optional(),
})

// `<Shell>` and `requireAuth` live on the shared `/_app` layout, so this leaf
// renders only the page — the sidebar stays mounted across every global
// navigation (see routes/_app.tsx).
export const Route = createFileRoute('/_app/reports/stock-movements')({
  validateSearch: SearchSchema,
  staticData: { crumb: messages.reports.stockMovements.title },
  component: StockMovementsPage,
})
