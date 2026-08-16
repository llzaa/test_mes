import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { formatDate, formatInteger } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ArrowUpRight } from 'lucide-react'
import { stockOriginsQuery } from '../queries/stock-origins-query'
import type { StockOriginEntry } from '../types'

const originKey = (o: StockOriginEntry, fallback: number): string =>
  o.ref_id != null && o.ref_kind != null
    ? `${o.ref_kind}:${o.ref_id}`
    : `${o.origin}:${fallback}`

const originLabel = (o: StockOriginEntry): string =>
  messages.stock.expand.originLabels[
    o.origin as keyof typeof messages.stock.expand.originLabels
  ] ?? o.origin

interface OriginLinkProps {
  entry: StockOriginEntry
}

function OriginRef({ entry }: OriginLinkProps) {
  if (entry.ref_kind === 'work_order' && entry.ref_id != null) {
    return (
      <Link
        to="/work-orders/$workOrderId/"
        params={{ workOrderId: entry.ref_id }}
        className="hover:underline"
      >
        {entry.label}
      </Link>
    )
  }
  if (entry.ref_kind === 'stock_receipt' && entry.ref_id != null) {
    return (
      <Link
        to="/stock-receipts/$stockReceiptId/"
        params={{ stockReceiptId: entry.ref_id }}
        className="hover:underline"
      >
        {entry.label}
      </Link>
    )
  }
  return <span>{entry.label}</span>
}

export function StockRowExpand({ stockKey }: { stockKey: string }) {
  const { data } = useSuspenseQuery(stockOriginsQuery(stockKey))

  if (data.origins.length === 0) {
    return (
      <div className="text-xs text-muted-foreground italic">
        {messages.stock.expand.empty}
      </div>
    )
  }

  const totalQty = data.origins.reduce((s, o) => s + o.quantity, 0)
  const summaryText = messages.stock.expand.summary(data.origins.length, totalQty)

  return (
    <div className="rounded-md border border-border bg-card/40">
      <div className="flex items-center justify-between border-b border-border px-3 py-2">
        <span className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">
          {messages.stock.expand.header}
        </span>
        <span className="text-[11px] text-muted-foreground tabular-nums">
          {summaryText}
        </span>
      </div>
      <div className="divide-y divide-border/60">
        {data.origins.map((o, i) => (
          <div
            key={originKey(o, i)}
            className="grid grid-cols-[auto_1fr_auto_auto_auto] items-center gap-3 px-3 py-2 text-xs hover:bg-secondary/30"
          >
            <Badge variant="outline" className="font-mono text-[10px]">
              {originLabel(o)}
            </Badge>
            <div className="text-foreground">
              <OriginRef entry={o} />
            </div>
            <span className="font-mono tabular-nums text-muted-foreground">
              {formatInteger(o.quantity)} {messages.stock.expand.unit}
            </span>
            <span className="font-mono tabular-nums text-muted-foreground">
              {formatDate(new Date(o.latest_at))}
            </span>
            {o.ref_id != null && o.ref_kind === 'work_order' ? (
              <Button asChild variant="ghost" size="icon" className="size-6">
                <Link
                  to="/work-orders/$workOrderId/"
                  params={{ workOrderId: o.ref_id }}
                  aria-label={messages.stock.expand.goToSource}
                >
                  <ArrowUpRight className="size-3.5" />
                </Link>
              </Button>
            ) : o.ref_id != null && o.ref_kind === 'stock_receipt' ? (
              <Button asChild variant="ghost" size="icon" className="size-6">
                <Link
                  to="/stock-receipts/$stockReceiptId/"
                  params={{ stockReceiptId: o.ref_id }}
                  aria-label={messages.stock.expand.goToSource}
                >
                  <ArrowUpRight className="size-3.5" />
                </Link>
              </Button>
            ) : (
              <span className="size-6" /> /* spacer */
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
