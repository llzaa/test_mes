import {
  appsBomApiListPartsAvailabilityByWarehouse,
  getAppsBomApiListPartsAvailabilityByWarehouseQueryKey,
} from '@/lib/api/generated/endpoints'
import type { PartStockByWarehouse } from '@/lib/api/generated/types.ts/partStockByWarehouse'
import { queryOptions } from '@tanstack/react-query'

/**
 * Наявні штуки деталей проєкту, згруповані по складах — колонка «Склад» у
 * плані видачі наряду зварювальника (звідки FIFO візьме штуки на розхідний
 * ордер). Дзеркало `availability-query.ts`: customFetch повертає тіло напряму.
 */
export const partsStockByWarehouseQuery = (projectId: number) =>
  queryOptions({
    queryKey: getAppsBomApiListPartsAvailabilityByWarehouseQueryKey(projectId),
    queryFn: async ({ signal }) =>
      (await appsBomApiListPartsAvailabilityByWarehouse(projectId, {
        signal,
      })) as unknown as readonly PartStockByWarehouse[],
    staleTime: 30_000,
    enabled: Number.isFinite(projectId) && projectId > 0,
  })
