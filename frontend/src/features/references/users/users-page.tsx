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
import type { UserOutFull } from '@/features/references/api'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Pencil, Plus, Search } from 'lucide-react'
import { useMemo, useState } from 'react'

import { UserCreateDialog } from './user-create-dialog'
import { UserEditDialog } from './user-edit-dialog'
import { usersListQuery } from './users-query'

export function UsersPage() {
  const { data: users } = useSuspenseQuery(usersListQuery())
  const isAdmin = useIsAdmin()
  const [filter, setFilter] = useState('')
  const [createOpen, setCreateOpen] = useState(false)
  const [editTarget, setEditTarget] = useState<UserOutFull | null>(null)
  const m = messages.references

  const filtered = useMemo(() => {
    const q = filter.trim().toLowerCase()
    if (!q) return users
    return users.filter(
      (u) =>
        u.tab_no.toLowerCase().includes(q) ||
        (u.full_name ?? '').toLowerCase().includes(q) ||
        (u.position_name ?? '').toLowerCase().includes(q),
    )
  }, [users, filter])

  return (
    <>
      <div className="mx-auto max-w-[1280px]">
        <header className="mb-6 flex items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-extrabold tracking-tight leading-[1.5]">
              {m.users.title}
            </h1>
            <div className="mt-1 text-sm text-muted-foreground">{m.users.subtitle}</div>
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
                <TableHead>{m.users.columns.tab_no}</TableHead>
                <TableHead>{m.users.columns.full_name}</TableHead>
                <TableHead>{m.users.columns.position}</TableHead>
                <TableHead>{m.users.columns.status}</TableHead>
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
                    {m.users.empty}
                  </TableCell>
                </TableRow>
              ) : (
                filtered.map((u) => (
                  <TableRow key={u.id}>
                    <TableCell className="font-mono text-xs tabular-nums">{u.tab_no}</TableCell>
                    <TableCell>{u.full_name || '—'}</TableCell>
                    <TableCell className="text-muted-foreground">
                      {u.position_name ? (
                        <>
                          <span className="font-mono text-xs">{u.position_code}</span>{' '}
                          {u.position_name}
                        </>
                      ) : (
                        '—'
                      )}
                    </TableCell>
                    <TableCell>
                      <StatusPill tone={u.is_active ? 'accent' : 'neutral'}>
                        {u.is_active ? 'активний' : 'не активний'}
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
                      </TableCell>
                    )}
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </div>
      </div>

      <UserCreateDialog open={createOpen} onOpenChange={setCreateOpen} />
      <UserEditDialog
        user={editTarget}
        open={editTarget !== null}
        onOpenChange={(o) => !o && setEditTarget(null)}
      />
    </>
  )
}
