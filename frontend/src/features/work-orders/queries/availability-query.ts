import {
  appsBomApiListAssembliesAvailability,
  appsBomApiListPartsAvailability,
  getAppsBomApiListAssembliesAvailabilityQueryKey,
  getAppsBomApiListPartsAvailabilityQueryKey,
} from '@/lib/api/generated/endpoints'
import { queryOptions } from '@tanstack/react-query'

/**
 * Stock availability hint for the task-line picker (cutter Part).
 *
 * Returns sum of lengths (mm) of unreserved MaterialStockItems for each
 * Part's material. Two Parts on one material report the same number — they
 * share a pool. `excludeWoId` keeps own-WO reservations out of the
 * subtraction (a draft has none anyway, but matters when re-issuing).
 */
export const partsAvailabilityQuery = (projectId: number, excludeWoId: number) =>
  queryOptions({
    queryKey: getAppsBomApiListPartsAvailabilityQueryKey(projectId, {
      exclude_wo_id: excludeWoId,
    }),
    queryFn: async ({ signal }) =>
      (await appsBomApiListPartsAvailability(
        projectId,
        { exclude_wo_id: excludeWoId },
        { signal },
      )) as unknown as ReadonlyArray<{ part_id: number; available_material_mm: number }>,
    staleTime: 5 * 60_000,
  })

/**
 * Stock availability hint for the task-line picker (welder/fitter Assembly).
 *
 * `max_buildable=null` ⇒ BOM contains a sub-assembly (defensive — domain
 * disallows nesting). `0` ⇒ no buildable units (component stock empty,
 * BOM empty, or component count not enough for one unit).
 */
export const assembliesAvailabilityQuery = (projectId: number, excludeWoId: number) =>
  queryOptions({
    queryKey: getAppsBomApiListAssembliesAvailabilityQueryKey(projectId, {
      exclude_wo_id: excludeWoId,
    }),
    queryFn: async ({ signal }) =>
      (await appsBomApiListAssembliesAvailability(
        projectId,
        { exclude_wo_id: excludeWoId },
        { signal },
      )) as unknown as ReadonlyArray<{ assembly_id: number; max_buildable: number | null }>,
    staleTime: 5 * 60_000,
  })
