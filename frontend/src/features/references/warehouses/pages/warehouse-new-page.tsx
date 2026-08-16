import { messages } from '@/lib/i18n/messages'
import { Link } from '@tanstack/react-router'
import { ChevronLeft } from 'lucide-react'

import { WarehouseForm } from '../components/warehouse-form'

export function WarehouseNewPage() {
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
          <h1 className="text-2xl font-extrabold tracking-tight leading-[1.5]">{m.new}</h1>
          <div className="mt-1 text-sm text-muted-foreground">{m.subtitle}</div>
        </header>
        <div className="rounded-lg border border-border bg-card p-6">
          <WarehouseForm mode="create" />
        </div>
      </div>
    </>
  )
}
