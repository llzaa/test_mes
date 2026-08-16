import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ChevronLeft } from 'lucide-react'

import { WarehouseForm } from '../components/warehouse-form'
import { warehouseQuery } from '../queries/warehouse-query'

interface Props {
  warehouseId: number
}

export function WarehouseEditPage({ warehouseId }: Props) {
  const { data: warehouse } = useSuspenseQuery(warehouseQuery(warehouseId))
  const m = messages.references.warehouses
  return (
    <>
      <div className="mx-auto max-w-[860px]">
        <Link
          to="/references/warehouses/"
          className="mb-4 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
        >
          <ChevronLeft size={14} />
          {m.backToList}
        </Link>
        <header className="mb-6">
          <h1 className="text-2xl font-extrabold tracking-tight leading-[1.5]">
            <span className="font-mono text-base text-muted-foreground">{warehouse.code}</span> ·{' '}
            {warehouse.name}
          </h1>
          <div className="mt-1 text-sm text-muted-foreground">{m.edit}</div>
        </header>
        <div className="rounded-lg border border-border bg-card p-6">
          <WarehouseForm mode="edit" initialValues={warehouse} />
        </div>
      </div>
    </>
  )
}
