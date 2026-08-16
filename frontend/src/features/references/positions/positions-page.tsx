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
import type { PositionOut } from '@/features/references/api'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Pencil, Plus, Search, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'

import { PositionCreateDialog } from './position-create-dialog'
import { PositionDeleteDialog } from './position-delete-dialog'
import { PositionEditDialog } from './position-edit-dialog'
import { positionsListQuery } from './positions-query'

export function PositionsPage() {
  const { data: positions } = useSuspenseQuery(positionsListQuery())
  const isAdmin = useIsAdmin()
  const [filter, setFilter] = useState('')
  const [createOpen, setCreateOpen] = useState(false)
  const [editTarget, setEditTarget] = useState<PositionOut | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<PositionOut | null>(null)
  const m = messages.references

  const filtered = useMemo(() => {
    const q = filter.trim().toLowerCase()
    if (!q) return positions
    return positions.filter(
      (p) => p.code.toLowerCase().includes(q) || p.name.toLowerCase().includes(q),
    )
  }, [positions, filter])

  return (
    <>
      <div className="mx-auto max-w-[1280px]">
        <header className="mb-6 flex items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-extrabold tracking-tight leading-[1.5]">
              {m.positions.title}
            </h1>
            <div className="mt-1 text-sm text-muted-foreground">{m.positions.subtitle}</div>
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
                <TableHead>{m.positions.columns.code}</TableHead>
                <TableHead>{m.positions.columns.name}</TableHead>
                <TableHead>{m.positions.columns.status}</TableHead>
                {isAdmin && (
                  <TableHead className="w-[120px] text-right">{m.common.actions}</TableHead>
                )}
              </TableRow>
            </TableHeader>
            <TableBody>
              {filtered.length === 0 ? (
                <TableRow>
                  <TableCell
                    colSpan={isAdmin ? 4 : 3}
                    className="text-center text-muted-foreground py-10"
                  >
                    {m.positions.empty}
                  </TableCell>
                </TableRow>
              ) : (
                filtered.map((p) => (
                  <TableRow key={p.id} className={p.is_active ? '' : 'opacity-60'}>
                    <TableCell className="font-mono text-xs tabular-nums">{p.code}</TableCell>
                    <TableCell>{p.name}</TableCell>
                    <TableCell>
                      <StatusPill tone={p.is_active ? 'accent' : 'neutral'}>
                        {p.is_active ? 'активна' : 'архів'}
                      </StatusPill>
                    </TableCell>
                    {isAdmin && (
                      <TableCell className="text-right">
                        <Button
                          variant="ghost"
                          size="icon-sm"
                          onClick={() => setEditTarget(p)}
                          aria-label={m.common.edit}
                        >
                          <Pencil size={14} />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon-sm"
                          onClick={() => setDeleteTarget(p)}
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

      <PositionCreateDialog open={createOpen} onOpenChange={setCreateOpen} />
      <PositionEditDialog
        pos={editTarget}
        open={editTarget !== null}
        onOpenChange={(o) => !o && setEditTarget(null)}
      />
      <PositionDeleteDialog
        pos={deleteTarget}
        open={deleteTarget !== null}
        onOpenChange={(o) => !o && setDeleteTarget(null)}
      />
    </>
  )
}
