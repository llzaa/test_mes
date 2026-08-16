import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import { TanStackRouterVite } from '@tanstack/router-plugin/vite'
import react from '@vitejs/plugin-react'
import { visualizer } from 'rollup-plugin-visualizer'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [
    TanStackRouterVite({
      routesDirectory: './src/routes',
      generatedRouteTree: './src/routeTree.gen.ts',
      autoCodeSplitting: true,
    }),
    react({
      babel: {
        plugins: [['babel-plugin-react-compiler', { target: '19' }]],
      },
    }),
    tailwindcss(),
    visualizer({
      filename: './stats.html',
      open: false,
      gzipSize: true,
      brotliSize: true,
    }),
  ],
  resolve: {
    alias: {
      '@': path.resolve(import.meta.dirname, './src'),
    },
  },
  server: {
    port: 5173,
    strictPort: true,
    host: true,
    allowedHosts: true,
    // Bind-mounted source from the host into the docker container does not
    // reliably emit inotify events on every Linux/Docker combination, so HMR
    // can silently miss edits. Polling makes the watcher reliable at the cost
    // of a small idle CPU draw — acceptable for dev-only.
    watch: { usePolling: true, interval: 300 },
    proxy: (() => {
      const target = process.env.VITE_DEV_PROXY_TARGET ?? 'http://localhost:8000'
      const opts = { target, changeOrigin: true, secure: false }
      return {
        '/api': opts,
        '/admin': opts,
        '/static': opts,
        '/media': opts,
      }
    })(),
  },
  build: {
    target: 'es2022',
    sourcemap: true,
    // Raise from 500 → 600 kB: the entry vendor chunk (TanStack Router/Query +
    // Zod + React) is ~503 kB raw / 152 kB gzip — well within Lighthouse budgets.
    // The raw-size threshold is advisory and misleading for a gzip-served app.
    chunkSizeWarningLimit: 600,
  },
  optimizeDeps: {
    // @atlaskit/pragmatic-drag-and-drop ships subpath entry points via
    // deeply-nested package.json files (e.g. `element/adapter/package.json`
    // points to `../../dist/esm/...`). Vite's native resolver doesn't follow
    // this layout for ESM imports — esbuild prebundling does. Listing the
    // exact entry points we use lets dev mode resolve them cleanly.
    include: ['@atlaskit/pragmatic-drag-and-drop/element/adapter'],
  },
})
