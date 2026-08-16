import {
  appsDeficitsApiGetProjectDeficits,
  getAppsDeficitsApiGetProjectDeficitsQueryKey,
} from '@/lib/api/generated/endpoints'
import type { DeficitsResponse } from '@/lib/api/generated/types.ts/deficitsResponse'
import { queryOptions } from '@tanstack/react-query'

/**
 * Project deficits query — canonical home of the deficits endpoint wrapper.
 *
 * Why hand-rolled (not orval `*QueryOptions` factories): same friction as the
 * BOM and dashboard wrappers. orval models the response as `{ data, status,
 * headers }`, but `customFetch` returns the parsed JSON body directly. We cast
 * at queryFn level so the runtime shape matches the type.
 *
 * Backend contract (apps/deficits/api.py):
 *   GET /api/projects/{project_id}/deficits → DeficitsResponse {
 *     project, summary, tree, parts_index
 *   }
 *
 * Cache deduplication: TanStack Query keys are shared across `dashboard`,
 * `bom`, and `deficits` features (all derive the key from the same orval
 * helper) — multiple `useSuspenseQuery` calls for the same project share one
 * fetch. The BOM tree decoration re-exports `projectDeficitsQuery` from this
 * module to keep BOM imports stable; `buildPartDeficitMap` stays in the BOM
 * feature since it's BOM-specific reshaping.
 */
export const projectDeficitsQuery = (projectId: number) =>
  queryOptions({
    queryKey: getAppsDeficitsApiGetProjectDeficitsQueryKey(projectId),
    queryFn: async ({ signal }) =>
      (await appsDeficitsApiGetProjectDeficits(projectId, {
        signal,
      })) as unknown as DeficitsResponse,
    staleTime: 30_000,
    enabled: Number.isFinite(projectId) && projectId > 0,
  })
