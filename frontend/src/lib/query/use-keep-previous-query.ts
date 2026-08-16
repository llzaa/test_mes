import { keepPreviousData, useQuery } from '@tanstack/react-query'
import type {
  DefaultError,
  QueryKey,
  UseQueryOptions,
  UseQueryResult,
} from '@tanstack/react-query'

/**
 * Anti-flicker query — keeps the previous data on screen while a new query key
 * fetches, so changing a URL-driven filter never blanks the page with a
 * Suspense fallback.
 *
 * Use this instead of `useSuspenseQuery` for the *filter-dependent* query on a
 * report/list page (the one whose `queryKey` changes when the user edits a
 * filter). Stable route-level queries (project list, project header) can stay
 * on `useSuspenseQuery`.
 *
 * Accepts the `queryOptions(...)` object the feature query factories already
 * produce (e.g. `stockListQuery`, `projectDeficitsQuery`).
 *
 * Behaviour:
 *  - `placeholderData: keepPreviousData` — on a key change, the prior result
 *    stays as `data` (flagged `isPlaceholderData`) until the new fetch settles,
 *    so the caller can dim instead of unmount.
 *  - `throwOnError` only on the *first* load (`data === undefined`) — this
 *    preserves the `useSuspenseQuery` contract of surfacing load errors to the
 *    nearest ErrorBoundary, while a *refetch* error keeps the stale data
 *    visible rather than blowing the page away.
 *
 * Why not `useSuspenseQuery` + `placeholderData`: TanStack Query v5 disallows
 * `placeholderData` with the suspense hook. Why not `useTransition` around
 * `navigate()`: the router commits location via an external store
 * (`useSyncExternalStore`), an urgent update React won't defer into a
 * transition, so it does not suppress the Suspense fallback.
 */
export function useKeepPreviousQuery<
  TQueryFnData = unknown,
  TError = DefaultError,
  TData = TQueryFnData,
  TQueryKey extends QueryKey = QueryKey,
>(
  options: UseQueryOptions<TQueryFnData, TError, TData, TQueryKey>,
): UseQueryResult<TData, TError> {
  return useQuery({
    ...options,
    placeholderData: keepPreviousData,
    throwOnError: (_error, query) => query.state.data === undefined,
  })
}
