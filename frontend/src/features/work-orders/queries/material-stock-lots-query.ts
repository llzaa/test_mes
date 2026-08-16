import {
  appsInventoryApiListMaterialStockLots,
  getAppsInventoryApiListMaterialStockLotsQueryKey,
} from '@/lib/api/generated/endpoints'
import type { AppsInventoryApiListMaterialStockLotsParams } from '@/lib/api/generated/types.ts/appsInventoryApiListMaterialStockLotsParams'
import type { PaginatedMaterialStockLots } from '@/lib/api/generated/types.ts/paginatedMaterialStockLots'
import { queryOptions } from '@tanstack/react-query'

/**
 * Raw aggregated material stock list (post-Phase 11.5).
 *
 * Backend contract:
 *  - `GET /api/projects/{project_id}/material-stock-lots` →
 *    `{ items: MaterialStockLotOut[], total, limit, offset }`
 *
 * Це **агрегований** raw stock: 1 рядок = N однакових хлистів (material +
 * length). Створюється при post `StockReceipt` (material lines).
 *
 * Передайте `include_cross_project_warehouses: true` (T11) щоб отримати лоти
 * матеріалу з усіх складів — кожен item матиме `requires_transfer`
 * (`true` якщо `lot.project_id != reference project_id`: нічийний/NULL і чужий
 * матеріал потребують Transfer) і `lot_project_id`.
 */
export const materialStockLotsListQuery = (
  projectId: number,
  params?: AppsInventoryApiListMaterialStockLotsParams,
) =>
  queryOptions({
    queryKey: getAppsInventoryApiListMaterialStockLotsQueryKey(projectId, params),
    queryFn: async ({ signal }) =>
      (await appsInventoryApiListMaterialStockLots(projectId, params, {
        signal,
      })) as unknown as PaginatedMaterialStockLots,
    staleTime: 30_000,
    enabled: Number.isFinite(projectId) && projectId > 0,
  })
