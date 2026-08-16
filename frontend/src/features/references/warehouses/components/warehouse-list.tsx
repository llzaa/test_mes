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
import type { WarehouseOut } from '@/features/references/api'
import { usersListQuery } from '@/features/references/users/users-query'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { Pencil, Plus, Search, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'

import { warehousesListQuery } from '../queries/warehouse-query'
import { WarehouseDeleteDialog } from './warehouse-delete-dialog'

/**
 * Warehouse catalog list. Mirrors the structure of the other references
 * pages (units / operations) but drives the create/edit flows through routes
 * rather than dialogs — the form has more fields than fits cleanly in a
 * modal, and the routed approach also gives admins a deep-link for both
 * actions.
 */
export function WarehouseList() {
  const { data: warehouses } = useSuspenseQuery(warehousesListQuery())
  // Side query for the responsible join label.
  const { data: users } = useSuspenseQuery(usersListQuery())
  const isAdmin = useIsAdmin()
  const navigate = useNavigate()

  const [filter, setFilter] = useState('')
  const [deleteTarget, setDeleteTarget] = useState<WarehouseOut | null>(null)

  const userLabel = useMemo(() => {
    const map = new Map<number, string>()
    for (const u of users) {
      map.set(u.id, `${u.tab_no} · ${u.full_name || u.last_name || u.first_name || `#${u.id}`}`)
    }
    return map
  }, [users])

  const filtered = useMemo(() => {
    const q = filter.trim().toLowerCase()
    if (!q) return warehouses
    return warehouses.filter(
      (w) => w.code.toLowerCase().includes(q) || w.name.toLowerCase().includes(q),
    )
  }, [warehouses, filter])

  const m = messages.references.warehouses
  const common = messages.references.common

  return (
    <div className="mx-auto max-w-[1280px]">
      <header className="mb-6 flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight leading-[1.5]">{m.title}</h1>
          <div className="mt-1 text-sm text-muted-foreground">{m.subtitle}</div>
        </div>
        {isAdmin && (
          <Button onClick={() => navigate({ to: '/references/warehouses/new/' })}>
            <Plus size={14} />
            {m.new}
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
            placeholder={m.searchPlaceholder}
            className="pl-9"
          />
        </div>
      </div>

      <div className="overflow-hidden rounded-lg border border-border bg-card">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{m.columns.code}</TableHead>
              <TableHead>{m.columns.name}</TableHead>
              <TableHead>{m.columns.responsible}</TableHead>
              <TableHead>{m.columns.status}</TableHead>
              {isAdmin && <TableHead className="w-[120px] text-right">{common.actions}</TableHead>}
            </TableRow>
          </TableHeader>
          <TableBody>
            {filtered.length === 0 ? (
              <TableRow>
                <TableCell
                  colSpan={isAdmin ? 5 : 4}
                  className="text-center text-muted-foreground py-10"
                >
                  {m.empty}
                </TableCell>
              </TableRow>
            ) : (
              filtered.map((w) => (
                <TableRow key={w.id} className={w.is_active ? '' : 'opacity-60'}>
                  <TableCell className="font-mono text-xs tabular-nums">
                    {isAdmin ? (
                      <Link
                        to="/references/warehouses/$warehouseId/edit/"
                        params={{ warehouseId: w.id }}
                        className="hover:underline"
                      >
                        {w.code}
                      </Link>
                    ) : (
                      w.code
                    )}
                  </TableCell>
                  <TableCell>{w.name}</TableCell>
                  <TableCell className="text-xs text-muted-foreground">
                    {userLabel.get(w.responsible_id) ?? `#${w.responsible_id}`}
                  </TableCell>
                  <TableCell>
                    <StatusPill tone={w.is_active ? 'accent' : 'neutral'}>
                      {w.is_active ? 'активний' : 'архів'}
                    </StatusPill>
                  </TableCell>
                  {isAdmin && (
                    <TableCell className="text-right">
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        onClick={() =>
                          navigate({
                            to: '/references/warehouses/$warehouseId/edit/',
                            params: { warehouseId: w.id },
                          })
                        }
                        aria-label={common.edit}
                      >
                        <Pencil size={14} />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        onClick={() => setDeleteTarget(w)}
                        aria-label={common.delete}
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

      <WarehouseDeleteDialog
        warehouse={deleteTarget}
        open={deleteTarget !== null}
        onOpenChange={(o) => !o && setDeleteTarget(null)}
      />
    </div>
  )
}
