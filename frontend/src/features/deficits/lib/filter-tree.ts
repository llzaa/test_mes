import type { AssemblyNode } from '@/lib/api/generated/types.ts/assemblyNode'
import type { PartLeaf } from '@/lib/api/generated/types.ts/partLeaf'

export type DeficitsFilterMode = 'all' | 'with-deficit'

export interface DeficitsFilter {
  mode: DeficitsFilterMode
  materials: ReadonlySet<string>
  parts: ReadonlySet<number>
  query: string
}

function textMatches(node: { code: string; name: string }, query: string): boolean {
  if (!query) return true
  const q = query.toLowerCase()
  return node.code.toLowerCase().includes(q) || node.name.toLowerCase().includes(q)
}

function partMatches(leaf: PartLeaf, f: DeficitsFilter): boolean {
  if (f.materials.size > 0 && !f.materials.has(leaf.material_code)) return false
  if (f.parts.size > 0 && !f.parts.has(leaf.id)) return false
  if (!textMatches(leaf, f.query)) return false
  if (f.mode === 'all') return true
  return leaf.project_deficit > 0
}

function isNarrowing(f: DeficitsFilter): boolean {
  return f.materials.size > 0 || f.parts.size > 0 || f.query.length > 0
}

function filterAssembly(node: AssemblyNode, f: DeficitsFilter): AssemblyNode | null {
  const filteredChildren: (AssemblyNode | PartLeaf)[] = []
  for (const child of node.children ?? []) {
    if (child.kind === 'part') {
      if (partMatches(child as PartLeaf, f)) filteredChildren.push(child)
    } else {
      const sub = filterAssembly(child as AssemblyNode, f)
      if (sub) filteredChildren.push(sub)
    }
  }
  if (filteredChildren.length > 0) return { ...node, children: filteredChildren }

  if (isNarrowing(f)) {
    if (f.query && textMatches(node, f.query)) return { ...node, children: [] }
    return null
  }
  if (f.mode === 'all') return { ...node, children: [] }
  if (f.mode === 'with-deficit' && node.deficit > 0) return { ...node, children: [] }
  return null
}

export function filterDeficitsTree(
  tree: readonly AssemblyNode[],
  filter: DeficitsFilter,
): AssemblyNode[] {
  if (
    filter.mode === 'all' &&
    filter.materials.size === 0 &&
    filter.parts.size === 0 &&
    filter.query.length === 0
  ) {
    return [...tree]
  }
  return tree.map((n) => filterAssembly(n, filter)).filter((n): n is AssemblyNode => n !== null)
}

export interface PartOption {
  id: number
  code: string
  name: string
}

export function collectPartOptions(tree: readonly AssemblyNode[]): PartOption[] {
  const out = new Map<number, PartOption>()
  const visited = new Set<number>()
  const visit = (node: AssemblyNode) => {
    if (visited.has(node.id)) return
    visited.add(node.id)
    for (const child of node.children ?? []) {
      if (child.kind === 'part') {
        const p = child as PartLeaf
        if (!out.has(p.id)) out.set(p.id, { id: p.id, code: p.code, name: p.name })
      } else {
        visit(child as AssemblyNode)
      }
    }
  }
  for (const root of tree) visit(root)
  return [...out.values()].sort((a, b) => a.code.localeCompare(b.code))
}
