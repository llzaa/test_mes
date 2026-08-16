import { ensureCsrf } from '@/lib/api/auth'
import { appsCoreApiAuthLogout } from '@/lib/api/generated/endpoints'
import type { QueryClient } from '@tanstack/react-query'

/**
 * Sign the user out: warm CSRF, POST /auth/logout, then drop every cached
 * query and hard-redirect to /login. We don't keep the session-bearing
 * cache around because TanStack Router's auth guard would otherwise
 * resolve from stale data on the next navigation.
 *
 * Hard redirect (window.location) instead of router.navigate so that any
 * Suspense boundary holding pre-fetched authed data is unmounted cleanly.
 */
export async function logout(queryClient: QueryClient): Promise<void> {
  await ensureCsrf()
  await appsCoreApiAuthLogout()
  queryClient.clear()
  window.location.href = '/login'
}
