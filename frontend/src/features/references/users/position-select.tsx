import { positionsListQuery } from '@/features/references/positions/positions-query'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'

interface Props {
  id: string
  value: number | null
  onChange: (next: number | null) => void
}

export function PositionSelect({ id, value, onChange }: Props) {
  const { data: positions } = useSuspenseQuery(positionsListQuery())
  const m = messages.references.users.forms
  return (
    <select
      id={id}
      value={value ?? ''}
      onChange={(e) => {
        const v = e.target.value
        onChange(v === '' ? null : Number(v))
      }}
      className="flex h-9 w-full rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-xs outline-none transition-[color,box-shadow] focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50"
    >
      <option value="">{m.positionPlaceholder}</option>
      {positions
        .filter((p) => p.is_active)
        .map((p) => (
          <option key={p.id} value={p.id}>
            {p.code} · {p.name}
          </option>
        ))}
    </select>
  )
}
