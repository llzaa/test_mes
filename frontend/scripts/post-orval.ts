/**
 * Run after `orval` to regenerate broken barrel exports.
 *
 * Orval 8.6 emits `frontend/src/lib/api/generated/index.ts` containing
 * `export * from './.'` (a path that TypeScript can't resolve). It also
 * emits `types.ts/` as a directory of one-file-per-schema with no barrel
 * `index.ts`. We rewrite both barrels deterministically here.
 */
import { readdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const ROOT = 'src/lib/api/generated'
const TYPES_DIR = join(ROOT, 'types.ts')

// 1. Rebuild types.ts/index.ts barrel
const typeFiles = readdirSync(TYPES_DIR)
  .filter((f) => f.endsWith('.ts') && f !== 'index.ts')
  .map((f) => f.replace(/\.ts$/, ''))
  .sort()

const typesBarrel = [
  '// Auto-generated barrel (post-orval hook, do not edit by hand)',
  ...typeFiles.map((m) => `export * from './${m}'`),
  '',
].join('\n')

writeFileSync(join(TYPES_DIR, 'index.ts'), typesBarrel)

// 2. Rewrite top-level index.ts to point to types barrel + endpoints
const topBarrel = [
  '// Auto-generated barrel (post-orval hook, do not edit by hand)',
  "export * from './endpoints'",
  "export * from './types.ts/index'",
  '',
].join('\n')

writeFileSync(join(ROOT, 'index.ts'), topBarrel)

console.log(`post-orval: regenerated barrels for ${typeFiles.length} type modules`)
