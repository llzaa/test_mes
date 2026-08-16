import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'

import type { NomenclatureGroupOut } from '@/lib/api/generated/types.ts/nomenclatureGroupOut'

import { nomenclatureGroupsQuery } from '../../queries/pickers-queries'
import { PickerShell } from './picker-shell'

type GroupWithDepth = NomenclatureGroupOut & { depth: number }

/**
 * DFS-flatten the group list into a depth-tagged stream, sorting by `code`
 * at each level. Roots are entries with parent_id IS NULL within the
 * provided scope.
 */
function flattenGroupTree(groups: readonly NomenclatureGroupOut[]): GroupWithDepth[] {
  const byParent = new Map<number | null, NomenclatureGroupOut[]>()
  for (const g of groups) {
    const key = g.parent_id ?? null
    const bucket = byParent.get(key)
    if (bucket) bucket.push(g)
    else byParent.set(key, [g])
  }
  for (const bucket of byParent.values()) {
    bucket.sort((a, b) => a.code.localeCompare(b.code, 'uk'))
  }
  const out: GroupWithDepth[] = []
  const visit = (parentId: number | null, depth: number) => {
    const children = byParent.get(parentId) ?? []
    for (const child of children) {
      out.push({ ...child, depth })
      visit(child.id, depth + 1)
    }
  }
  visit(null, 0)
  return out
}

interface NomenclatureGroupPickerProps {
  value: number | null
  onChange: (id: number | null) => void
  /**
   * Scope filter:
   *   - number → list groups of that project,
   *   - `null` → list global groups (project_id IS NULL),
   *   - `undefined` → list everything (rarely useful).
   */
  projectId: number | null | undefined
  disabled?: boolean
  placeholder?: string
  id?: string
  name?: string
}

/**
 * NomenclatureGroup picker — used by Material/Part/Assembly forms to assign
 * an item into a folder. Project-scoped lists request `project_id=N`; the
 * "global" mode for Material picks `project_id=null` (which we serialise via
 * the params null-marshalling that the backend treats the same as omission).
 *
 * The combobox renders `code · name`; flat list (no parent indentation) — for
 * full-tree folder management the GlobalNomenclature tree itself is the UX.
 */
export function NomenclatureGroupPicker({
  value,
  onChange,
  projectId,
  disabled,
  placeholder,
  id,
  name,
}: NomenclatureGroupPickerProps) {
  const [search, setSearch] = useState('')
  const { data: groups, isLoading } = useQuery(nomenclatureGroupsQuery({ projectId }))

  const filtered = useMemo<readonly GroupWithDepth[]>(() => {
    const list = groups ?? []
    // Backend defaults `is_active=True`; second-level guard for stale cache.
    const active = list.filter((g) => g.is_active)
    // Hard filter to the chosen scope so a stale cache never leaks
    // cross-project folders into the dropdown.
    const scoped = active.filter((g) =>
      projectId === undefined ? true : g.project_id === projectId,
    )
    // Empty search → render as a DFS-sorted tree with depth indent.
    // Active search → flatten to a plain list (no indent) of name/code
    // matches; ancestor chains are dropped because typing in the box
    // implies "find by text", not "navigate".
    if (!search) {
      return flattenGroupTree(scoped)
    }
    const s = search.toLowerCase()
    return scoped
      .filter((g) => g.code.toLowerCase().includes(s) || g.name.toLowerCase().includes(s))
      .map((g) => ({ ...g, depth: 0 }))
  }, [groups, search, projectId])

  return (
    <PickerShell
      value={value}
      onChange={onChange}
      items={filtered}
      toId={(g) => g.id}
      toLabel={(g) => `${g.code} · ${g.name}`}
      toDepth={(g) => g.depth}
      search={search}
      onSearchChange={setSearch}
      isLoading={isLoading}
      placeholder={placeholder ?? 'Виберіть папку…'}
      emptyMessage="Папок не знайдено"
      disabled={disabled}
      id={id}
      name={name}
    />
  )
}
