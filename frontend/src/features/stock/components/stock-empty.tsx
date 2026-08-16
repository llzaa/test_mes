import { Button } from '@/components/ui/button'
import { messages } from '@/lib/i18n/messages'
import { Layers } from 'lucide-react'

interface Props {
  variant: 'all' | 'filtered' | 'warehouse'
  warehouseCode?: string
  onResetFilters?: () => void
}

export function StockEmpty({ variant, warehouseCode, onResetFilters }: Props) {
  const message =
    variant === 'all'
      ? messages.stock.emptyAll
      : variant === 'warehouse' && warehouseCode
        ? messages.stock.emptyWarehouse(warehouseCode)
        : messages.stock.emptyFiltered

  return (
    <div className="flex flex-col items-center gap-3 rounded-md border border-border bg-card px-6 py-12 text-center">
      <Layers className="size-8 text-muted-foreground" />
      <p className="text-sm text-muted-foreground">{message}</p>
      {variant === 'filtered' && onResetFilters && (
        <Button type="button" variant="outline" size="sm" onClick={onResetFilters}>
          {messages.stock.resetFilters}
        </Button>
      )}
    </div>
  )
}
