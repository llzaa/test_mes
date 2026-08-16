import { useQuery } from '@tanstack/react-query'
import { currentUserQuery } from '../queries/current-user-query'

/**
 * Cheap admin check derived from the cached `/auth/me` response. Returns
 * `false` while the query is loading or the user is anonymous so callers
 * can use it directly to gate UI without an extra "is loading?" branch —
 * non-admins simply don't see the admin-only affordance.
 *
 * `is_staff` is the canonical admin flag in MES (per `apps/core/api.py`
 * AuthStatusResponse). The route guard already ensures `_authenticated`
 * pages only render with a session, so the query data is in the cache by
 * the time this hook fires; no Suspense boundary is required.
 */
export function useIsAdmin(): boolean {
  const { data } = useQuery(currentUserQuery())
  return data?.user?.is_staff ?? false
}
