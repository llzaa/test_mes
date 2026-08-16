/**
 * Minimal router stub for vitest-browser-react tests that render components
 * containing TanStack Router `<Link>` elements.
 *
 * Background: vitest-browser-react's `render()` does not provide a
 * RouterProvider, so `<Link>` throws when its internal `useRouter()` hook
 * finds no context. Wrapping with this stub gives Link the minimal context
 * it needs while remaining a pure presentational test (no real routing).
 *
 * Usage:
 *   import { renderWithRouter } from '@/test/router-stub'
 *   const screen = renderWithRouter(<MyComponent />)
 *
 * The stub router uses an in-memory history starting at '/'. It has NO
 * route definitions, so actual navigation is a no-op. The only goal is to
 * satisfy Link's context requirement so hrefs render correctly.
 *
 * T5.1 decision: table rows restored from <a href> to <Link>; this
 * stub replaces the bare render() for tests that assert anchor hrefs.
 */
import {
  RouterContextProvider,
  createMemoryHistory,
  createRootRoute,
  createRouter,
} from '@tanstack/react-router'
import type { ReactNode } from 'react'
import { render } from 'vitest-browser-react'

/**
 * Build a throwaway router that satisfies Link's context requirements.
 * A new router instance is created per call to avoid state bleed between tests.
 */
function createStubRouter() {
  const rootRoute = createRootRoute()
  return createRouter({
    routeTree: rootRoute,
    history: createMemoryHistory({ initialEntries: ['/'] }),
    // Mirror the production router's trailingSlash setting so Link hrefs
    // generated in tests match the expectedHref assertions in test files.
    trailingSlash: 'always',
  })
}

/**
 * Renders `children` wrapped in a minimal RouterContextProvider.
 * Returns the same screen object as vitest-browser-react's `render()`.
 */
export function renderWithRouter(children: ReactNode) {
  const router = createStubRouter()
  return render(<RouterContextProvider router={router}>{children}</RouterContextProvider>)
}
