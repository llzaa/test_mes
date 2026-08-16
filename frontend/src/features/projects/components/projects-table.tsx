import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { EmptyState } from '@/components/ui/empty-state'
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
import type { ProjectSchema } from '@/lib/api/generated/types.ts/projectSchema'
import { formatDate } from '@/lib/format/date'
import { messages } from '@/lib/i18n/messages'
import { useNavigate } from '@tanstack/react-router'
import { type ColumnDef, flexRender, getCoreRowModel, useReactTable } from '@tanstack/react-table'
import { FolderKanban, MoreHorizontal, Pencil, Trash2 } from 'lucide-react'
import { useMemo } from 'react'

interface ProjectsTableProps {
  projects: readonly ProjectSchema[]
  /** Override empty-state title — e.g. "не знайдено" when search filter is on. */
  emptyMessage?: string
  /** Admin actions — when omitted, the actions column is hidden for everyone. */
  onEdit?: (project: ProjectSchema) => void
  onDelete?: (project: ProjectSchema) => void
}

/**
 * Tabular projects view. Rows are clickable (and keyboard-activatable) and
 * navigate to `/projects/$projectId`. Numeric id is passed verbatim — router
 * params parsers handle number ↔ string round-trip.
 *
 * Sticky header is retained per design intent; in the current Shell layout the
 * y-scroll container is two levels above the table so the stick is mostly
 * cosmetic until tables grow taller than the viewport.
 *
 * When admin and `onEdit`/`onDelete` are provided, an "actions" column with a
 * 3-dot menu is appended. The trigger button stops propagation so the row
 * navigation doesn't fire when the menu opens.
 */
export function ProjectsTable({ projects, emptyMessage, onEdit, onDelete }: ProjectsTableProps) {
  const navigate = useNavigate()
  const isAdmin = useIsAdmin()
  const showActions = isAdmin && (onEdit !== undefined || onDelete !== undefined)

  const columns = useMemo<ColumnDef<ProjectSchema>[]>(() => {
    const cols: ColumnDef<ProjectSchema>[] = [
      {
        accessorKey: 'code',
        header: messages.projects.columns.code,
        cell: ({ getValue }) => (
          <span className="font-mono text-xs font-semibold tabular-nums tracking-tight text-accent">
            {String(getValue() ?? '')}
          </span>
        ),
      },
      {
        accessorKey: 'name',
        header: messages.projects.columns.name,
      },
      {
        accessorKey: 'customer_name',
        header: messages.projects.columns.customer,
        cell: ({ getValue }) => (
          <span className="text-muted-foreground">{String(getValue() ?? '')}</span>
        ),
      },
      {
        accessorKey: 'notes',
        header: messages.projects.columns.notes,
        cell: ({ getValue }) => {
          const raw = String(getValue() ?? '').trim()
          if (!raw) {
            return <span className="text-muted-foreground/50">—</span>
          }
          return (
            <span className="block max-w-[28ch] truncate text-muted-foreground" title={raw}>
              {raw}
            </span>
          )
        },
      },
      {
        accessorKey: 'is_active',
        header: messages.projects.columns.status,
        cell: ({ getValue }) =>
          getValue() ? (
            <StatusPill tone="accent">{messages.projects.status.active}</StatusPill>
          ) : (
            <StatusPill tone="neutral">{messages.projects.status.archived}</StatusPill>
          ),
      },
      {
        accessorKey: 'created_at',
        header: messages.projects.columns.created,
        cell: ({ getValue }) => {
          const raw = getValue() as string | undefined
          return raw ? (
            <span className="font-mono text-xs tabular-nums text-muted-foreground">
              {formatDate(new Date(raw))}
            </span>
          ) : null
        },
      },
    ]
    if (showActions) {
      cols.push({
        id: 'actions',
        header: '',
        cell: ({ row }) => (
          <ProjectRowActions project={row.original} onEdit={onEdit} onDelete={onDelete} />
        ),
      })
    }
    return cols
  }, [showActions, onEdit, onDelete])

  const table = useReactTable({
    data: projects as ProjectSchema[],
    columns,
    getCoreRowModel: getCoreRowModel(),
  })

  if (projects.length === 0) {
    return <EmptyState icon={FolderKanban} title={emptyMessage ?? messages.projects.empty} />
  }

  return (
    // Density override: handoff ProjectsList uses denser cells than the
    // default Table primitive (10×14 vs 14×20 padding, ≈38 px row height
    // instead of the 50 px default in tokens.bundle.css). Scoped to this
    // table only — other screens (WO list, BOM tree) keep the canonical
    // 50 px row.
    <div className="rounded-md border border-border bg-card [&_thead_th]:px-3.5 [&_thead_th]:py-2.5 [&_thead_th]:font-semibold [&_thead_th]:tracking-[-0.01em] [&_tbody_td]:px-3.5 [&_tbody_td]:py-2.5">
      <Table>
        <TableHeader className="sticky top-0 bg-secondary">
          {table.getHeaderGroups().map((headerGroup) => (
            <TableRow key={headerGroup.id}>
              {headerGroup.headers.map((header) => (
                <TableHead key={header.id}>
                  {header.isPlaceholder
                    ? null
                    : flexRender(header.column.columnDef.header, header.getContext())}
                </TableHead>
              ))}
            </TableRow>
          ))}
        </TableHeader>
        <TableBody>
          {table.getRowModel().rows.map((row) => {
            const projectId = row.original.id
            const goToProject = () =>
              navigate({
                to: '/projects/$projectId/',
                params: { projectId },
              })
            return (
              <TableRow
                key={row.id}
                className="cursor-pointer hover:bg-secondary/50"
                onClick={goToProject}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault()
                    goToProject()
                  }
                }}
                tabIndex={0}
              >
                {row.getVisibleCells().map((cell) => (
                  <TableCell key={cell.id}>
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </TableCell>
                ))}
              </TableRow>
            )
          })}
        </TableBody>
      </Table>
    </div>
  )
}

function ProjectRowActions({
  project,
  onEdit,
  onDelete,
}: {
  project: ProjectSchema
  onEdit?: (p: ProjectSchema) => void
  onDelete?: (p: ProjectSchema) => void
}) {
  return (
    <DropdownMenu>
      {/* asChild so the trigger doesn't render an extra <button> inside our Button. */}
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className="h-7 w-7"
          aria-label={messages.projects.buttons.actions}
          onClick={(e) => e.stopPropagation()}
          onKeyDown={(e) => e.stopPropagation()}
        >
          <MoreHorizontal size={14} />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => e.stopPropagation()}
      >
        {onEdit && (
          <DropdownMenuItem onSelect={() => onEdit(project)} className="cursor-pointer">
            <Pencil size={14} />
            {messages.projects.buttons.edit}
          </DropdownMenuItem>
        )}
        {onDelete && (
          <DropdownMenuItem
            onSelect={() => onDelete(project)}
            className="cursor-pointer text-destructive focus:text-destructive"
          >
            <Trash2 size={14} />
            {messages.projects.buttons.delete}
          </DropdownMenuItem>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
