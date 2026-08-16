import type { ProductionReportOut } from '@/features/work-orders/queries/phase12-queries'
import { customFetch } from '@/lib/api/fetcher'
import { useMutation, useQueryClient } from '@tanstack/react-query'

/**
 * Розпровести Виробничий звіт: POSTED → DRAFT.
 *
 * Backend (ADR-0005 — global URL): `POST /api/production-reports/{report_id}/unpost/` → 200
 *
 * PR — pure work-log (0 stock-мутацій per ADR-0003 Iter 1), тому unpost
 * лише флипає статус назад у DRAFT. `projectId` / `workOrderId` лишаються
 * у сигнатурі для cache-invalidate ключів.
 */
export function useUnpostProductionReport(projectId: number, workOrderId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (productionReportId: number) =>
      customFetch<ProductionReportOut>(`/api/production-reports/${productionReportId}/unpost/`, {
        method: 'POST',
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['phase12', 'reports', projectId, workOrderId] })
      qc.invalidateQueries({ queryKey: ['phase12', 'wip', projectId, workOrderId] })
      qc.invalidateQueries({ queryKey: ['work-orders'] })
    },
  })
}
