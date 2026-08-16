import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import {
  Box,
  ChevronDown,
  ChevronRight,
  Circle,
  Folder,
  FolderOpen,
  Globe,
  GripVertical,
  Layers,
  Package,
  Plus,
} from 'lucide-react'

import { useGlobalTreeDnd } from './use-global-tree-dnd'
import type { GlobalTreeRow } from './use-global-tree-flatten'

interface GlobalTreeRowProps {
  row: GlobalTreeRow
  gridCols: string
  isSelected: boolean
  isFocused?: boolean
  onSelect: () => void
  onToggle: (key: string) => void
  isAdmin?: boolean
  /** Folder kebab/inline actions visibility — global page exposes group CRUD. */
  onAddSubfolder?: (folderId: number, projectId: number | null) => void
  onRenameFolder?: (folderId: number) => void
  /** Drag-drop callbacks — page wires concrete API calls. */
  dndEnabled?: boolean
  onMoveItemToFolder?: (
    item: { kind: 'part' | 'assembly' | 'material'; id: number; projectId: number | null },
    targetGroupId: number | null,
    targetProjectId: number | null,
  ) => void
  onAttachToAssembly?: (
    source: { kind: 'part' | 'assembly'; id: number; projectId: number },
    targetAssemblyId: number,
    targetProjectId: number,
  ) => void
  onAttachMaterialToPart?: (materialId: number, partId: number, projectId: number) => void
}

/**
 * Renders one row of the global Nomenclature tree. Visual conventions:
 *
 *   - project-header: 🏭 lime icon + bold project code · name; depth 0.
 *   - global-header: 🌐 globe icon + label; depth 0.
 *   - folder: closed/open Folder icon + code · name (mono code).
 *   - assembly: 🧩 Box icon, bold; quantity in the rightmost column.
 *   - part: 🔩 Circle dot + code · name.
 *   - material: 📦 Package icon, muted code.
 *   - component: same as part/assembly but with quantity column populated.
 *   - cyclic: italic muted; no toggle/drag.
 *   - orphan-folder: greyed-out folder labelled "(Без папки)".
 */
export function GlobalTreeRowView({
  row,
  gridCols,
  isSelected,
  isFocused,
  onSelect,
  onToggle,
  isAdmin,
  dndEnabled,
  onAddSubfolder,
  onMoveItemToFolder,
  onAttachToAssembly,
  onAttachMaterialToPart,
}: GlobalTreeRowProps) {
  const indentPx = row.depth * 18 + 12
  const showToggle = row.hasChildren && row.kind !== 'cyclic'

  const { ref, isDragOver, isDragging } = useGlobalTreeDnd({
    row,
    enabled: Boolean(dndEnabled) && Boolean(isAdmin),
    onMoveItemToFolder,
    onAttachToAssembly,
    onAttachMaterialToPart,
  })

  const showDragHandle =
    Boolean(dndEnabled) &&
    Boolean(isAdmin) &&
    (row.kind === 'part' ||
      row.kind === 'assembly' ||
      row.kind === 'material' ||
      row.kind === 'component')

  const Icon = pickIcon(row)

  return (
    <div
      ref={ref}
      role="treeitem"
      aria-level={row.depth + 1}
      aria-expanded={row.hasChildren ? row.isExpanded : undefined}
      aria-selected={isSelected}
      aria-current={isFocused ? 'true' : undefined}
      data-row-key={row.key}
      data-row-kind={row.kind}
      data-is-active={String(row.isActive)}
      onClick={onSelect}
      onKeyDown={(e) => {
        if (e.key === ' ') {
          e.preventDefault()
          onSelect()
        }
      }}
      className={cn(
        'group relative grid cursor-pointer border-b border-border/50 text-sm transition-colors hover:bg-muted/40',
        gridCols,
        isSelected && 'bg-secondary',
        // Archived rows: heavy fade + greyscale + strikethrough. Single
        // `opacity-60` read as "loading", not "archived" — stack three cues
        // so the state is unambiguous at a glance. `line-through` on the
        // row cascades to text spans; SVG icons just ignore it.
        !row.isActive && 'opacity-50 grayscale line-through',
        isDragging && 'opacity-40',
        isDragOver && 'ring-2 ring-primary/40 bg-primary/5',
        isFocused && 'ring-1 ring-ring/50',
        row.kind === 'project-header' && 'bg-secondary/40',
        row.kind === 'global-header' && 'bg-secondary/40',
      )}
    >
      {showDragHandle && (
        <Tooltip>
          <TooltipTrigger asChild>
            <span
              aria-hidden
              className="absolute left-0.5 top-1/2 -translate-y-1/2 cursor-grab text-muted-foreground/30 transition-colors group-hover:text-muted-foreground active:cursor-grabbing"
            >
              <GripVertical size={12} />
            </span>
          </TooltipTrigger>
          <TooltipContent side="right">{messages.bom.treeDnd.handleTooltip}</TooltipContent>
        </Tooltip>
      )}
      <div
        className="flex min-w-0 items-center gap-2 px-3 py-1.5"
        style={{ paddingLeft: indentPx }}
      >
        {showToggle ? (
          <button
            type="button"
            aria-label={row.isExpanded ? 'Згорнути' : 'Розгорнути'}
            onClick={(e) => {
              e.stopPropagation()
              onToggle(row.key)
            }}
            className="flex size-5 shrink-0 items-center justify-center rounded text-muted-foreground hover:bg-muted hover:text-foreground"
          >
            {row.isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          </button>
        ) : (
          <span aria-hidden className="size-5 shrink-0" />
        )}
        <Icon
          size={iconSizeFor(row.kind)}
          className={cn(
            'shrink-0',
            row.kind === 'project-header' && 'text-primary',
            row.kind === 'global-header' && 'text-primary',
            row.kind === 'assembly' && 'text-primary',
            row.kind === 'folder' && (row.isExpanded ? 'text-primary' : 'text-muted-foreground'),
            row.kind === 'orphan-folder' && 'text-muted-foreground/60',
            row.kind === 'material' && 'text-muted-foreground',
            (row.kind === 'part' || row.kind === 'component') && 'text-muted-foreground',
            row.kind === 'cyclic' && 'text-muted-foreground/60',
          )}
          aria-hidden
        />
        <span
          className={cn(
            'truncate text-sm',
            (row.kind === 'project-header' ||
              row.kind === 'global-header' ||
              row.kind === 'assembly') &&
              'font-semibold text-foreground',
            row.kind === 'folder' && 'text-foreground',
            row.kind === 'orphan-folder' && 'text-muted-foreground italic',
            row.kind === 'material' && 'text-muted-foreground',
            row.kind === 'cyclic' && 'italic text-muted-foreground',
          )}
        >
          {row.name || row.code}
          {row.kind === 'cyclic' && ` (${messages.bom.cyclicRef})`}
        </span>
        {row.kind === 'folder' && isAdmin && onAddSubfolder ? (
          <button
            type="button"
            aria-label="Додати підпапку"
            onClick={(e) => {
              e.stopPropagation()
              onAddSubfolder(row.entityId, row.projectId)
            }}
            className="ml-auto inline-flex size-6 shrink-0 items-center justify-center rounded text-muted-foreground/60 transition-colors hover:bg-muted hover:text-foreground focus-visible:text-foreground"
          >
            <Plus size={14} />
          </button>
        ) : null}
      </div>
      <div className="flex items-center justify-end px-3 py-1.5 font-mono tabular-nums">
        <span>{row.quantity !== null ? row.quantity : '—'}</span>
      </div>
      <div className="px-3 py-1.5 text-right font-mono tabular-nums text-muted-foreground">—</div>
    </div>
  )
}

function pickIcon(row: GlobalTreeRow) {
  switch (row.kind) {
    case 'project-header':
      return Layers
    case 'global-header':
      return Globe
    case 'folder':
      return row.isExpanded ? FolderOpen : Folder
    case 'orphan-folder':
      return Folder
    case 'assembly':
      return Box
    case 'material':
      return Package
    case 'component':
      return Circle
    case 'part':
      return Circle
    case 'cyclic':
      return Box
    default:
      return Circle
  }
}

function iconSizeFor(kind: GlobalTreeRow['kind']): number {
  if (kind === 'project-header' || kind === 'global-header') return 16
  if (kind === 'folder' || kind === 'orphan-folder') return 14
  if (kind === 'assembly' || kind === 'cyclic') return 14
  if (kind === 'material') return 12
  return 10
}
