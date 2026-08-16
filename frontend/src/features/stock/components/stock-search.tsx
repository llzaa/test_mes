import { Input } from '@/components/ui/input'
import { messages } from '@/lib/i18n/messages'
import { useEffect, useState } from 'react'

interface Props {
  value: string
  onChange: (next: string) => void
  debounceMs?: number
}

export function StockSearch({ value, onChange, debounceMs = 300 }: Props) {
  const [local, setLocal] = useState(value)

  useEffect(() => setLocal(value), [value])
  useEffect(() => {
    const h = setTimeout(() => {
      if (local !== value) onChange(local)
    }, debounceMs)
    return () => clearTimeout(h)
  }, [local, value, onChange, debounceMs])

  return (
    <Input
      type="search"
      placeholder={messages.stock.filters.searchPlaceholder}
      value={local}
      onChange={(e) => setLocal(e.target.value)}
      className="max-w-xs"
    />
  )
}
