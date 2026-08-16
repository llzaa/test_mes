import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'

import type { MaterialOut } from '@/lib/api/generated/types.ts/materialOut'
import { formatMaterial } from '@/lib/format/material'

import { projectMaterialsQuery } from '../../queries/bom-query'
import { PickerShell } from './picker-shell'

interface MaterialPickerProps {
  value: number | null
  onChange: (id: number | null) => void
  disabled?: boolean
  placeholder?: string
  id?: string
  name?: string
}

/**
 * Material FK picker. Backed by the global `projectMaterialsQuery` (which
 * post-global-catalog refactor ignores its `_projectId` argument). Filtering
 * is performed client-side because the catalog endpoint does not yet support
 * a `q` param and the catalog stays small.
 */
export function MaterialPicker({
  value,
  onChange,
  disabled,
  placeholder,
  id,
  name,
}: MaterialPickerProps) {
  const [search, setSearch] = useState('')
  // useQuery (not useSuspenseQuery) — picker is mounted inside forms that may
  // not have a Suspense boundary upstream. Keep pickers self-contained.
  const { data: materials, isLoading } = useQuery(projectMaterialsQuery(0))

  const filtered = useMemo<readonly MaterialOut[]>(() => {
    const list = materials ?? []
    if (!search) return list
    const s = search.toLowerCase()
    return list.filter((m) => {
      if (m.code.toLowerCase().includes(s)) return true
      if (m.name.toLowerCase().includes(s)) return true
      return false
    })
  }, [materials, search])

  return (
    <PickerShell
      value={value}
      onChange={onChange}
      items={filtered}
      toId={(m) => m.id}
      toLabel={(m) => formatMaterial(m)}
      toSubLabel={(m) => m.code}
      search={search}
      onSearchChange={setSearch}
      isLoading={isLoading}
      placeholder={placeholder ?? 'Виберіть матеріал…'}
      emptyMessage="Не знайдено"
      disabled={disabled}
      id={id}
      name={name}
    />
  )
}
