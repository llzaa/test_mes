import {
  appsWorkordersApiListCutPlanSources,
  getAppsWorkordersApiListCutPlanSourcesQueryKey,
} from '@/lib/api/generated/endpoints'
import { queryOptions } from '@tanstack/react-query'

/**
 * Picker options для «Додати джерело» у cut-plan-editor.
 *
 * Server-side filtered по wo.project_id + material_id IN task_lines.material_id.
 * Returns flat list з обома типами джерел (lot + msi) для одного picker-у.
 *
 * Each option має `available` = pieces available (для lot, MaterialStockLot.quantity;
 * для msi, 1), щоб UI міг показати "(доступно N шт.)" і disable-нути коли available=0.
 */
export interface SourceOption {
  kind: 'lot' | 'msi'
  source_id: number
  material_id: number
  material_code: string
  material_name: string
  length_mm: number
  available: number
}

/**
 * `GET /api/work-orders/{id}/cut-plan/sources`. Server повертає `[]` коли немає task_lines.
 */
export const cutPlanSourcesQuery = (workOrderId: number) =>
  queryOptions({
    queryKey: getAppsWorkordersApiListCutPlanSourcesQueryKey(workOrderId),
    queryFn: async ({ signal }) =>
      (await appsWorkordersApiListCutPlanSources(workOrderId, {
        signal,
      })) as unknown as SourceOption[],
    staleTime: 15_000,
  })
