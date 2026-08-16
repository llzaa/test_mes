import { usersListQuery } from '@/features/references/users/users-query'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'

interface Props {
  id: string
  value: number | null
  onChange: (next: number | null) => void
  'aria-invalid'?: boolean
}

/**
 * Responsible-user picker for the warehouse form. Required field, so the
 * blank option only exists as a placeholder; the wrapping form schema rejects
 * a `null` selection. Inactive users are hidden — assigning responsibility to
 * an archived account makes the audit trail confusing.
 */
export function WarehouseResponsibleSelect({
  id,
  value,
  onChange,
  'aria-invalid': ariaInvalid,
}: Props) {
  const { data: users } = useSuspenseQuery(usersListQuery())
  const m = messages.references.warehouses.forms
  return (
    <select
      id={id}
      value={value ?? ''}
      aria-invalid={ariaInvalid}
      onChange={(e) => {
        const v = e.target.value
        onChange(v === '' ? null : Number(v))
      }}
      className="flex h-9 w-full rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-xs outline-none transition-[color,box-shadow] focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50"
    >
      <option value="">{m.responsiblePlaceholder}</option>
      {users
        .filter((u) => u.is_active)
        .map((u) => (
          <option key={u.id} value={u.id}>
            {u.tab_no} · {u.full_name || u.last_name || u.first_name || `#${u.id}`}
          </option>
        ))}
    </select>
  )
}
