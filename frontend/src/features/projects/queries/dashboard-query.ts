import {
  appsCatalogApiListMaterials,
  appsDeficitsApiGetProjectDeficits,
  appsWorkordersApiListWorkOrders,
  getAppsCatalogApiListMaterialsQueryKey,
  getAppsDeficitsApiGetProjectDeficitsQueryKey,
  getAppsWorkordersApiListWorkOrdersQueryKey,
} from '@/lib/api/generated/endpoints'
import type { DeficitsResponse } from '@/lib/api/generated/types.ts/deficitsResponse'
import type { MaterialOut } from '@/lib/api/generated/types.ts/materialOut'
import type { PaginatedWorkOrders } from '@/lib/api/generated/types.ts/paginatedWorkOrders'
import { queryOptions } from '@tanstack/react-query'

/**
 * Dashboard queries — three independent KPIs fetched in parallel.
 *
 * Why hand-rolled (not orval `*QueryOptions` factories):
 *  - Same friction as `projects-query.ts`. Orval models the response as
 *    `{ data: T, status, headers }`, but our `customFetch` returns the parsed
 *    JSON body directly. Cast at queryFn level matches the actual runtime shape.
 *  - Orval factories type `queryFn` as `QueryFunction | typeof skipToken`,
 *    incompatible with `useSuspenseQuery`.
 *
 * Endpoint inventory (verified against generated/endpoints.ts):
 *  - `appsCatalogApiListMaterials()` → `MaterialOut[]` — global material
 *    catalog. The KPI label says "Матеріалів у BOM", but post global-catalog
 *    refactor it counts ALL catalog materials, not just those used by parts
 *    in the project. Acceptable for MVP — a project-scoped count would
 *    require a backend aggregation (TBD post-Phase 14).
 *  - `appsWorkordersApiListWorkOrders({ project_id, limit: 1 })` → `PaginatedWorkOrders.total`.
 *  - `appsDeficitsApiGetProjectDeficits(projectId)` → `DeficitsResponse` —
 *    `summary.parts_with_deficit` and `summary.distinct_assemblies_required`
 *    cover two KPIs from one request.
 */

export const dashboardMaterialsQuery = (_projectId: number) =>
  queryOptions({
    queryKey: getAppsCatalogApiListMaterialsQueryKey(),
    queryFn: async ({ signal }) =>
      (await appsCatalogApiListMaterials(undefined, {
        signal,
      })) as unknown as readonly MaterialOut[],
    staleTime: 30_000,
  })

export const dashboardWorkOrdersQuery = (projectId: number) =>
  queryOptions({
    queryKey: getAppsWorkordersApiListWorkOrdersQueryKey({
      project_id: projectId,
      limit: 1,
      offset: 0,
    }),
    queryFn: async ({ signal }) =>
      (await appsWorkordersApiListWorkOrders(
        { project_id: projectId, limit: 1, offset: 0 },
        { signal },
      )) as unknown as PaginatedWorkOrders,
    staleTime: 30_000,
    enabled: Number.isFinite(projectId) && projectId > 0,
  })

export const dashboardDeficitsQuery = (projectId: number) =>
  queryOptions({
    queryKey: getAppsDeficitsApiGetProjectDeficitsQueryKey(projectId),
    queryFn: async ({ signal }) =>
      (await appsDeficitsApiGetProjectDeficits(projectId, {
        signal,
      })) as unknown as DeficitsResponse,
    staleTime: 30_000,
    enabled: Number.isFinite(projectId) && projectId > 0,
  })
