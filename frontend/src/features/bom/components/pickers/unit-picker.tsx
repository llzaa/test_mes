import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { unitsQuery } from '../../queries/pickers-queries'
import { PickerShell } from './picker-shell'

interface UnitPickerProps {
  value: number | null
  onChange: (id: number | null) => void
  disabled?: boolean
  placeholder?: string
  id?: string
  name?: string
}

/**
 * UnitOfMeasure FK picker. Server-side search via `q`. Renders
 * `${short_name} (${name})` as the primary label and the canonical `code`
 * underneath in monospace — codes follow MES typography (JetBrains Mono).
 */
export function UnitPicker({ value, onChange, disabled, placeholder, id, name }: UnitPickerProps) {
  const [search, setSearch] = useState('')
  const { data: units, isLoading } = useQuery(unitsQuery(search || undefined))

  return (
    <PickerShell
      value={value}
      onChange={onChange}
      items={units ?? []}
      toId={(u) => u.id}
      toLabel={(u) => `${u.short_name} (${u.name})`}
      toSubLabel={(u) => u.code}
      search={search}
      onSearchChange={setSearch}
      isLoading={isLoading}
      placeholder={placeholder ?? 'Виберіть одиницю…'}
      emptyMessage="Не знайдено"
      disabled={disabled}
      id={id}
      name={name}
    />
  )
}
