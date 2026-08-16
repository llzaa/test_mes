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
import type { UnitOut } from '@/features/references/api'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Pencil, Plus, Search, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { UnitCreateDialog } from './unit-create-dialog'
import { UnitDeleteDialog } from './unit-delete-dialog'
import { UnitEditDialog } from './unit-edit-dialog'
import { unitsListQuery } from './units-query'

export function UnitsPage() {
  const { data: units } = useSuspenseQuery(unitsListQuery())
  const isAdmin = useIsAdmin()
  const [filter, setFilter] = useState('')
  const [createOpen, setCreateOpen] = useState(false)
  const [editTarget, setEditTarget] = useState<UnitOut | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<UnitOut | null>(null)

  const filtered = useMemo(() => {
    const q = filter.trim().toLowerCase()
    if (!q) return units
    return units.filter(
      (u) =>
        u.code.toLowerCase().includes(q) ||
        u.name.toLowerCase().includes(q) ||
        u.short_name.toLowerCase().includes(q),
    )
  }, [units, filter])

  const m = messages.references
  return (
    <>
      <div className="mx-auto max-w-[1280px]">
        <header className="mb-6 flex items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-extrabold tracking-tight leading-[1.5]">
              {m.units.title}
            </h1>
            <div className="mt-1 text-sm text-muted-foreground">{m.units.subtitle}</div>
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
                <TableHead>{m.units.columns.code}</TableHead>
                <TableHead>{m.units.columns.name}</TableHead>
                <TableHead>{m.units.columns.shortName}</TableHead>
                <TableHead>{m.units.columns.status}</TableHead>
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
                    {m.units.empty}
                  </TableCell>
                </TableRow>
              ) : (
                filtered.map((u) => (
                  <TableRow key={u.id} className={u.is_active ? '' : 'opacity-60'}>
                    <TableCell className="font-mono text-xs tabular-nums">{u.code}</TableCell>
                    <TableCell>{u.name}</TableCell>
                    <TableCell className="font-mono text-xs">{u.short_name || '—'}</TableCell>
                    <TableCell>
                      <StatusPill tone={u.is_active ? 'accent' : 'neutral'}>
                        {u.is_active ? 'активна' : 'архів'}
                      </StatusPill>
                    </TableCell>
                    {isAdmin && (
                      <TableCell className="text-right">
                        <Button
                          variant="ghost"
                          size="icon-sm"
                          onClick={() => setEditTarget(u)}
                          aria-label={m.common.edit}
                        >
                          <Pencil size={14} />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon-sm"
                          onClick={() => setDeleteTarget(u)}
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

      <UnitCreateDialog open={createOpen} onOpenChange={setCreateOpen} />
      <UnitEditDialog
        unit={editTarget}
        open={editTarget !== null}
        onOpenChange={(o) => !o && setEditTarget(null)}
      />
      <UnitDeleteDialog
        unit={deleteTarget}
        open={deleteTarget !== null}
        onOpenChange={(o) => !o && setDeleteTarget(null)}
      />
    </>
  )
}
