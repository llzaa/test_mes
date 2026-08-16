import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { StatusPill } from '@/components/ui/status-pill'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useIsAdmin } from '@/features/auth/hooks/use-is-admin'
import type { OperationOut } from '@/features/references/api'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Pencil, Plus, Search, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'

import { OperationCreateDialog } from './operation-create-dialog'
import { OperationDeleteDialog } from './operation-delete-dialog'
import { OperationEditDialog } from './operation-edit-dialog'
import { operationsListQuery } from './operations-query'

export function OperationsPage() {
  const { data: ops } = useSuspenseQuery(operationsListQuery())
  const isAdmin = useIsAdmin()
  const [filter, setFilter] = useState('')
  const [createOpen, setCreateOpen] = useState(false)
  const [editTarget, setEditTarget] = useState<OperationOut | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<OperationOut | null>(null)
  const m = messages.references

  const filtered = useMemo(() => {
    const q = filter.trim().toLowerCase()
    if (!q) return ops
    return ops.filter((o) => o.code.toLowerCase().includes(q) || o.name.toLowerCase().includes(q))
  }, [ops, filter])

  const typeLabel = (t: string) => m.operations.woTypeLabels[t as 'cutter'] ?? t

  return (
    <>
      <div className="mx-auto max-w-[1280px]">
        <header className="mb-6 flex items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-extrabold tracking-tight leading-[1.5]">
              {m.operations.title}
            </h1>
            <div className="mt-1 text-sm text-muted-foreground">{m.operations.subtitle}</div>
          </div>
          {isAdmin && (
            <Button onClick={() => setCreateOpen(true)}>
              <Plus size={14} />
              {m.common.newItem}
            </Button>
          )}
        </header>

        <div className="mb-3.5 flex items-center gap-3">
          <div className="relative max-w-[406px] flex-1">
            <Search
              size={14}
              className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground"
              aria-hidden="true"
            />
            <Input
              type="search"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              className="pl-9"
            />
          </div>
        </div>

        <div className="overflow-hidden rounded-lg border border-border bg-card">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{m.operations.columns.code}</TableHead>
                <TableHead>{m.operations.columns.name}</TableHead>
                <TableHead>{m.operations.columns.woTypes}</TableHead>
                <TableHead>{m.operations.columns.status}</TableHead>
                {isAdmin && (
                  <TableHead className="w-[120px] text-right">{m.common.actions}</TableHead>
                )}
              </TableRow>
            </TableHeader>
            <TableBody>
              {filtered.length === 0 ? (
                <TableRow>
                  <TableCell
                    colSpan={isAdmin ? 5 : 4}
                    className="text-center text-muted-foreground py-10"
                  >
                    {m.operations.empty}
                  </TableCell>
                </TableRow>
              ) : (
                filtered.map((op) => (
                  <TableRow key={op.id} className={op.is_active ? '' : 'opacity-60'}>
                    <TableCell className="font-mono text-xs tabular-nums">{op.code}</TableCell>
                    <TableCell>{op.name}</TableCell>
                    <TableCell className="text-xs text-muted-foreground">
                      {op.work_order_types.map(typeLabel).join(', ') || '—'}
                    </TableCell>
                    <TableCell>
                      <StatusPill tone={op.is_active ? 'accent' : 'neutral'}>
                        {op.is_active ? 'активна' : 'архів'}
                      </StatusPill>
                    </TableCell>
                    {isAdmin && (
                      <TableCell className="text-right">
                        <Button
                          variant="ghost"
                          size="icon-sm"
                          onClick={() => setEditTarget(op)}
                          aria-label={m.common.edit}
                        >
                          <Pencil size={14} />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon-sm"
                          onClick={() => setDeleteTarget(op)}
                          aria-label={m.common.delete}
                          className="text-muted-foreground hover:text-destructive"
                        >
                          <Trash2 size={14} />
                        </Button>
                      </TableCell>
                    )}
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </div>
      </div>

      <OperationCreateDialog open={createOpen} onOpenChange={setCreateOpen} />
      <OperationEditDialog
        op={editTarget}
        open={editTarget !== null}
        onOpenChange={(o) => !o && setEditTarget(null)}
      />
      <OperationDeleteDialog
        op={deleteTarget}
        open={deleteTarget !== null}
        onOpenChange={(o) => !o && setDeleteTarget(null)}
      />
    </>
  )
}
