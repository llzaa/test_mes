import {
  appsWorkordersApiCreateProductionReportEmptyDraft,
  appsWorkordersApiDeleteProductionReportGlobal,
  appsWorkordersApiPostProductionReportGlobal,
  appsWorkordersApiUnpostProductionReportGlobal,
  appsWorkordersApiUpdateProductionReportGlobal,
  getAppsWorkordersApiGetProductionReportGlobalQueryKey,
  getAppsWorkordersApiListProductionReportsGlobalQueryKey,
} from '@/lib/api/generated/endpoints'
import type { ProductionReportUpdateIn } from '@/lib/api/generated/types.ts/productionReportUpdateIn'
import { useMutation, useQueryClient } from '@tanstack/react-query'

/**
 * Mutations for the global PR editor (Phase 13 mockup parity).
 *
 * Global endpoints (not WO-nested):
 *  - `POST /api/production-reports/drafts/` — empty body, defaults created_by=current_user
 *  - `PATCH /api/production-reports/{id}/`  — sentinel for project/WO
 *  - `POST /api/production-reports/{id}/post/`, `/unpost/`, `DELETE`
 */

function invalidatePr(qc: ReturnType<typeof useQueryClient>, productionReportId?: number) {
  qc.invalidateQueries({
    queryKey: getAppsWorkordersApiListProductionReportsGlobalQueryKey(),
    exact: false,
  })
  if (productionReportId !== undefined) {
    qc.invalidateQueries({
      queryKey: getAppsWorkordersApiGetProductionReportGlobalQueryKey(productionReportId),
    })
  }
  qc.invalidateQueries({ queryKey: ['phase12', 'reports'] })
}

export function useCreateProductionReportEmptyDraft() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => appsWorkordersApiCreateProductionReportEmptyDraft(),
    onSuccess: () => invalidatePr(qc),
  })
}

export function useUpdateProductionReport() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({
      productionReportId,
      data,
    }: { productionReportId: number; data: ProductionReportUpdateIn }) =>
      appsWorkordersApiUpdateProductionReportGlobal(productionReportId, data),
    onSuccess: (_data, vars) => invalidatePr(qc, vars.productionReportId),
  })
}

export function usePostProductionReport() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ productionReportId }: { productionReportId: number }) =>
      appsWorkordersApiPostProductionReportGlobal(productionReportId),
    onSuccess: (_data, vars) => invalidatePr(qc, vars.productionReportId),
  })
}

export function useUnpostProductionReport() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ productionReportId }: { productionReportId: number }) =>
      appsWorkordersApiUnpostProductionReportGlobal(productionReportId),
    onSuccess: (_data, vars) => invalidatePr(qc, vars.productionReportId),
  })
}

export function useDeleteProductionReport() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ productionReportId }: { productionReportId: number }) =>
      appsWorkordersApiDeleteProductionReportGlobal(productionReportId),
    onSuccess: () => invalidatePr(qc),
  })
}
