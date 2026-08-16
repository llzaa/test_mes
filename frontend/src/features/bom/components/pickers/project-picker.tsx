import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'

import type { ProjectSchema } from '@/lib/api/generated/types.ts/projectSchema'

import { projectsQuery } from '../../queries/pickers-queries'
import { PickerShell } from './picker-shell'

interface ProjectPickerProps {
  value: number | null
  onChange: (id: number | null) => void
  disabled?: boolean
  placeholder?: string
  id?: string
  name?: string
}

/**
 * Project FK picker. Backed by `projectsQuery()`. Used by the global
 * Nomenclature page's PartForm / AssemblyForm in "global create" mode where
 * the user must pick which project the new entity belongs to before any
 * project-scoped fields (folder, drawing) make sense.
 */
export function ProjectPicker({
  value,
  onChange,
  disabled,
  placeholder,
  id,
  name,
}: ProjectPickerProps) {
  const [search, setSearch] = useState('')
  const { data: projects, isLoading } = useQuery(projectsQuery())

  const filtered = useMemo<readonly ProjectSchema[]>(() => {
    const list = projects ?? []
    const active = list.filter((p) => p.is_active)
    if (!search) return active
    const s = search.toLowerCase()
    return active.filter(
      (p) =>
        p.code.toLowerCase().includes(s) ||
        p.name.toLowerCase().includes(s) ||
        p.customer_name.toLowerCase().includes(s),
    )
  }, [projects, search])

  return (
    <PickerShell
      value={value}
      onChange={onChange}
      items={filtered}
      toId={(p) => p.id}
      toLabel={(p) => `${p.code} · ${p.name}`}
      toSubLabel={(p) => p.customer_name || undefined}
      search={search}
      onSearchChange={setSearch}
      isLoading={isLoading}
      placeholder={placeholder ?? 'Виберіть проєкт…'}
      emptyMessage="Не знайдено"
      disabled={disabled}
      id={id}
      name={name}
    />
  )
}
