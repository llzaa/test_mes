import type { AssemblyOut } from '@/lib/api/generated/types.ts/assemblyOut'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { assembliesQuery } from '../../queries/pickers-queries'
import { PickerShell } from './picker-shell'

interface AssemblyPickerProps {
  projectId: number
  /** Hide this Assembly from the candidate list — typically the Asm being edited
   *  (in AsmForm edit-mode the form may want to show its current parent). For
   *  PartForm this is always undefined. */
  excludeAsmId?: number
  value: number | null
  onChange: (id: number | null) => void
  disabled?: boolean
  placeholder?: string
  id?: string
  /** Forwarded for Label/htmlFor association. */
  name?: string
}

/**
 * Project-scoped active-Assembly combobox. Used as the parent-Asm picker
 * in AssemblyForm (optional) and PartForm (required). Filters out
 * `excludeAsmId` client-side; backend has no per-call exclusion.
 *
 * Uses `useQuery` (not `useSuspenseQuery`) like MaterialPicker so the
 * picker stays self-contained — consumers don't need a Suspense boundary
 * upstream.
 */
export function AssemblyPicker({
  projectId,
  excludeAsmId,
  value,
  onChange,
  disabled,
  placeholder,
  id,
  name,
}: AssemblyPickerProps) {
  const [search, setSearch] = useState('')
  const { data, isLoading } = useQuery(assembliesQuery(projectId))

  const items = filterAssemblies(data ?? [], excludeAsmId, search)

  return (
    <PickerShell<AssemblyOut>
      id={id}
      name={name}
      value={value}
      onChange={onChange}
      items={items}
      toId={(a) => a.id}
      toLabel={(a) => (a.name && a.name !== a.code ? `${a.code} · ${a.name}` : a.code)}
      toSubLabel={(a) => (a.code === a.name ? undefined : a.name)}
      search={search}
      onSearchChange={setSearch}
      isLoading={isLoading}
      placeholder={placeholder ?? 'Виберіть вузол…'}
      emptyMessage="Не знайдено"
      disabled={disabled}
      clearLabel="Очистити"
    />
  )
}

/**
 * Pure helper for the picker's filter logic. Exported so we can test
 * the active-only filter, exclude-self filter, and case-insensitive
 * substring search without driving the cmdk popover end-to-end.
 */
export function filterAssemblies(
  data: readonly AssemblyOut[],
  excludeAsmId: number | undefined,
  search: string,
): AssemblyOut[] {
  const visible = data.filter((a) => a.is_active && a.id !== excludeAsmId)
  const q = search.trim().toLocaleLowerCase('uk-UA')
  if (!q) return visible
  return visible.filter(
    (a) =>
      a.code.toLocaleLowerCase('uk-UA').includes(q) ||
      a.name.toLocaleLowerCase('uk-UA').includes(q),
  )
}
