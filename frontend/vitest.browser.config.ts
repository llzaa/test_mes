import path from 'node:path'
import react from '@vitejs/plugin-react'
import { playwright } from '@vitest/browser-playwright'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, './src') },
    // Prevent duplicate React instances when CJS deps (e.g. @tanstack/react-table)
    // are pre-bundled alongside ESM deps in the browser test environment.
    dedupe: ['react', 'react-dom'],
  },
  test: {
    globals: true,
    include: ['src/**/*.browser.test.{ts,tsx}'],
    browser: {
      enabled: true,
      provider: playwright(),
      headless: true,
      instances: [{ browser: 'chromium' }],
    },
    coverage: {
      provider: 'v8',
      reporter: ['text', 'html', 'json-summary'],
      include: ['src/**/*.{ts,tsx}'],
      exclude: [
        'src/lib/api/generated/**',
        'src/routeTree.gen.ts',
        'src/main.tsx',
        'src/test/**',
        '**/*.d.ts',
        '**/__tests__/**',
        '**/*.test.{ts,tsx}',
      ],
    },
  },
})
