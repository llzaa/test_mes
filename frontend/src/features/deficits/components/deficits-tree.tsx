import { EmptyState } from '@/components/ui/empty-state'
import type { AssemblyNode } from '@/lib/api/generated/types.ts/assemblyNode'
import type { MaterialOut } from '@/lib/api/generated/types.ts/materialOut'
import type { PartLeaf } from '@/lib/api/generated/types.ts/partLeaf'
import type { Summary } from '@/lib/api/generated/types.ts/summary'
import { formatInteger, formatMaterial } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { Check, CheckCircle2, ChevronDown, ChevronRight } from 'lucide-react'
import { useCallback, useMemo, useRef, useState } from 'react'
import {
  ExpandCollapseToolbar,
  HEADER_LABEL_OFFSET,
  RowCount,
  VIEW_CARD_CLASS,
  VIEW_HEADER_CLASS,
} from './deficit-view-chrome'

interface DeficitsTreeProps {
  tree: readonly AssemblyNode[]
  summary: Summary
  /** Lookup by raw `material_code` (e.g. "MAT-031") → full schema for label. */
  materialByCode?: ReadonlyMap<string, MaterialOut>
  /** Overrides the empty-state message — used when filters hide every row. */
  emptyMessage?: string
}

/**
 * Flat row record produced by the tree walk.
 *
 * Same trick as `BomTree` — pre-compute rows on every (expanded, tree) change
 * so render is straightforward and Up/Down keyboard nav is index arithmetic.
 *
 * Column slots are fixed (3 numeric columns) — the field accessor diverges per
 * `kind`. For an assembly row the cells render `required / made / deficit`.
 * For a part row they render `required_from_path (/ project_total_required) /
 * project_made / project_deficit` — «Потрібно» shows two numbers («path /
 * project») when the same part appears in multiple assemblies; «Зроблено» and «Бракує»
 * are project-wide, because inventory is a single pool.
 */
type RowKind = 'assembly' | 'part' | 'cyclic'

interface TreeRow {
  key: string
  kind: RowKind
  depth: number
  // Display
  code: string
  name: string
  materialLabel: string | null // parts only — full readable label or fallback code
  // Required: path-scoped for part-rows; absolute for assembly-rows.
  required: number | null
  requiredProject: number | null // лише для part-row коли path ≠ project; інакше null
  made: number | null
  // Третя числова комірка — `deficit` (project-wide для деталі і вузла).
  deficit: number | null
  // Severity flags (pre-computed for fast render)
  partHasDeficit: boolean
  assemblyHasShortfall: boolean
  // Expansion
  hasChildren: boolean
  // Кількість прямих дочірніх рядків (інфо-лічильник біля назви вузла).
  childCount: number
  isExpanded: boolean
  toggleKey: string | null
  // Internal id for the entity rendered (used for stable highlight + tests)
  entityId: number
}

const ROOT_KEY = (id: number) => `a:${id}`
const PART_KEY = (parentKey: string, partId: number) => `${parentKey}>p:${partId}`
const ASSEMBLY_KEY = (parentKey: string, asmId: number) => `${parentKey}>a:${asmId}`

// Canonical grid (see deficit-view-chrome): structure | required 6rem | made
// 5.5rem | deficit 6rem — numeric tracks identical to the part and material
// lenses so columns line up across views. Mobile drops required.
const GRID_COLS =
  'grid-cols-[minmax(0,1fr)_6rem_5.5rem_6rem] gap-x-2 max-md:grid-cols-[minmax(0,1fr)_5.5rem_6rem]'

export function DeficitsTree({ tree, summary, materialByCode, emptyMessage }: DeficitsTreeProps) {
  const [expanded, setExpanded] = useState<ReadonlySet<string>>(() => new Set())
  const [selectedKey, setSelectedKey] = useState<string | null>(null)
  const containerRef = useRef<HTMLDivElement>(null)

  const rows = useMemo(
    () => buildRows(tree, expanded, materialByCode),
    [tree, expanded, materialByCode],
  )

  const toggle = useCallback((key: string) => {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }, [])

  const expand = useCallback((key: string) => {
    setExpanded((prev) => {
      if (prev.has(key)) return prev
      const next = new Set(prev)
      next.add(key)
      return next
    })
  }, [])

  const collapse = useCallback((key: string) => {
    setExpanded((prev) => {
      if (!prev.has(key)) return prev
      const next = new Set(prev)
      next.delete(key)
      return next
    })
  }, [])

  const allToggleKeys = useMemo(() => collectToggleKeys(tree), [tree])

  const expandAll = useCallback(() => {
    setExpanded(new Set(allToggleKeys))
  }, [allToggleKeys])

  const collapseAll = useCallback(() => {
    setExpanded(new Set())
  }, [])

  const canExpand = expanded.size < allToggleKeys.length
  const canCollapse = expanded.size > 0

  const selectedIndex = useMemo(() => {
    if (!selectedKey) return -1
    return rows.findIndex((r) => r.key === selectedKey)
  }, [rows, selectedKey])

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLDivElement>) => {
      if (rows.length === 0) return
      const idx = selectedIndex < 0 ? 0 : selectedIndex
      const current = rows[idx]
      switch (e.key) {
        case 'ArrowDown': {
          e.preventDefault()
          const next = Math.min(rows.length - 1, idx + 1)
          setSelectedKey(rows[next]?.key ?? null)
          break
        }
        case 'ArrowUp': {
          e.preventDefault()
          const next = Math.max(0, idx - 1)
          setSelectedKey(rows[next]?.key ?? null)
          break
        }
        case 'ArrowRight': {
          if (current?.hasChildren && current.toggleKey) {
            e.preventDefault()
            expand(current.toggleKey)
          }
          break
        }
        case 'ArrowLeft': {
          if (current?.hasChildren && current.toggleKey && current.isExpanded) {
            e.preventDefault()
            collapse(current.toggleKey)
          }
          break
        }
        case 'Enter': {
          if (current?.hasChildren && current.toggleKey) {
            e.preventDefault()
            toggle(current.toggleKey)
          }
          break
        }
      }
    },
    [rows, selectedIndex, expand, collapse, toggle],
  )

  // Empty state is *semantic*: no parts with deficit AND no assemblies needing
  // build. An empty `tree` array would also land here, which matches: nothing
  // to render is the same as nothing missing — unless the caller overrode the
  // message (e.g. filters hid every row of an otherwise non-empty project).
  const isAllCovered = summary.parts_with_deficit === 0 && summary.assemblies_with_deficit === 0

  if (rows.length === 0 || isAllCovered) {
    return <EmptyState icon={CheckCircle2} title={emptyMessage ?? messages.deficits.empty} />
  }

  return (
    <>
      <ExpandCollapseToolbar
        onExpandAll={expandAll}
        onCollapseAll={collapseAll}
        canExpand={canExpand}
        canCollapse={canCollapse}
      />
      <div className={VIEW_CARD_CLASS}>
        {/* Header */}
        <div className={cn(VIEW_HEADER_CLASS, 'sticky top-0 z-10', GRID_COLS)}>
          <span className={cn('whitespace-nowrap', HEADER_LABEL_OFFSET)}>
            {messages.deficits.columns.structure}
          </span>
          <span className="whitespace-nowrap text-right max-md:hidden">
            {messages.deficits.columns.required}
          </span>
          <span className="whitespace-nowrap text-right">{messages.deficits.columns.made}</span>
          <span className="whitespace-nowrap text-right">{messages.deficits.columns.deficit}</span>
        </div>

        {/* Body */}
        <div
          ref={containerRef}
          role="tree"
          // biome-ignore lint/a11y/noNoninteractiveTabindex: ARIA tree pattern needs focusable container — biome rule doesn't recognise `role="tree"` as interactive
          tabIndex={0}
          onKeyDown={handleKeyDown}
          aria-label={messages.nav.deficits}
          className="focus:outline-none"
        >
          {rows.map((row) => (
            <DeficitsRow
              key={row.key}
              row={row}
              isSelected={row.key === selectedKey}
              onSelect={() => setSelectedKey(row.key)}
              onToggle={(key) => toggle(key)}
            />
          ))}
        </div>
      </div>
    </>
  )
}

interface DeficitsRowProps {
  row: TreeRow
  isSelected: boolean
  onSelect: () => void
  onToggle: (key: string) => void
}

function DeficitsRow({ row, isSelected, onSelect, onToggle }: DeficitsRowProps) {
  const indentStyle = { paddingLeft: row.depth * 20 + 12 }

  // Deficit rows get a left accent bar + faint tint; the row text stays neutral
  // so the eye isn't fatigued — the only coloured number is «НЕ ВИСТАЧАЄ».
  // Part deficit = red (can't make); assembly shortfall = amber (still to build).
  const severityClass = row.partHasDeficit
    ? 'border-l-destructive bg-destructive/5 hover:bg-destructive/10'
    : row.assemblyHasShortfall
      ? 'border-l-status-issued bg-status-issued-bg/20 hover:bg-status-issued-bg/30'
      : 'border-l-transparent hover:bg-muted/50'

  const codeColor = row.kind === 'cyclic' ? 'text-muted-foreground' : 'text-foreground'

  return (
    <div
      role="treeitem"
      aria-level={row.depth + 1}
      aria-expanded={row.hasChildren ? row.isExpanded : undefined}
      aria-selected={isSelected}
      data-deficit-row-key={row.key}
      data-deficit-row-kind={row.kind}
      onClick={onSelect}
      onKeyDown={(e) => {
        if (e.key === ' ') {
          e.preventDefault()
          onSelect()
        }
      }}
      className={cn(
        'grid cursor-pointer border-l-2 border-b border-border/50 text-sm',
        GRID_COLS,
        severityClass,
        isSelected && 'ring-1 ring-inset ring-primary/40',
      )}
    >
      {/* Structure cell */}
      <div className="flex min-w-0 items-center gap-2 px-4 py-2.5" style={indentStyle}>
        {row.hasChildren && row.toggleKey ? (
          <button
            type="button"
            aria-label={row.isExpanded ? 'Згорнути' : 'Розгорнути'}
            onClick={(e) => {
              e.stopPropagation()
              if (row.toggleKey) onToggle(row.toggleKey)
            }}
            className={cn(
              'flex size-5 shrink-0 items-center justify-center rounded hover:bg-muted hover:text-foreground',
              row.assemblyHasShortfall ? 'text-status-issued' : 'text-muted-foreground',
            )}
          >
            {row.isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          </button>
        ) : (
          <span aria-hidden className="size-5 shrink-0" />
        )}
        <span
          className={cn(
            'truncate text-sm',
            row.kind === 'assembly' && 'font-semibold',
            row.kind === 'cyclic' && 'italic',
            codeColor,
          )}
        >
          {row.name || row.code}
          {row.kind === 'cyclic' && ` (${messages.deficits.badges.cyclicRef})`}
        </span>
        <RowCount value={row.childCount} />
        {/* Status badges trail the structure column */}
        {((row.kind === 'assembly' && !row.assemblyHasShortfall && row.deficit === 0) ||
          (row.kind === 'part' && !row.partHasDeficit)) && (
          <span
            aria-label={messages.deficits.badges.covered}
            className="ml-2 inline-flex size-4 shrink-0 items-center justify-center rounded-full bg-status-posted/20 text-status-posted"
          >
            <Check size={10} />
          </span>
        )}
      </div>

      {/* Required: для part — "42 / 44" коли project відрізняється від path. */}
      <div className="px-4 py-2.5 text-right font-mono tabular-nums max-md:hidden">
        {row.required !== null ? (
          row.requiredProject !== null ? (
            <>
              {formatInteger(row.required)}
              <span className="text-muted-foreground"> / {formatInteger(row.requiredProject)}</span>
            </>
          ) : (
            formatInteger(row.required)
          )
        ) : (
          '—'
        )}
      </div>

      {/* Made */}
      <div className="px-4 py-2.5 text-right font-mono tabular-nums">
        {row.made !== null ? formatInteger(row.made) : '—'}
      </div>

      {/* Deficit: project-wide для part і assembly. Позитивне (без знака). */}
      <div
        className={cn(
          'px-4 py-2.5 text-right font-mono tabular-nums',
          row.kind === 'part' && row.partHasDeficit && 'font-semibold text-destructive',
          row.kind === 'assembly' && row.assemblyHasShortfall && 'font-semibold text-status-issued',
          !row.partHasDeficit && !row.assemblyHasShortfall && 'text-muted-foreground',
        )}
      >
        {row.deficit !== null && row.deficit > 0 ? formatInteger(row.deficit) : '—'}
      </div>
    </div>
  )
}

/**
 * Walks the deficits tree and produces a flat list of visible rows.
 *
 * - Root assembly nodes always render.
 * - Children render only when their parent's `toggleKey` is in `expanded`.
 * - Cycle protection: if descending an assembly id we've already seen on the
 * path, emit a single `cyclic` row instead of recursing. The backend should
 * never return cycles in production data, but the guard is cheap and the
 * brief calls for it.
 */
function buildRows(
  tree: readonly AssemblyNode[],
  expanded: ReadonlySet<string>,
  materialByCode: ReadonlyMap<string, MaterialOut> | undefined,
): TreeRow[] {
  const out: TreeRow[] = []
  for (const root of tree) {
    walkAssembly(root, 0, ROOT_KEY(root.id), new Set<number>(), expanded, out, materialByCode)
  }
  return out
}

function walkAssembly(
  node: AssemblyNode,
  depth: number,
  key: string,
  ancestorAssemblyIds: ReadonlySet<number>,
  expanded: ReadonlySet<string>,
  out: TreeRow[],
  materialByCode: ReadonlyMap<string, MaterialOut> | undefined,
): void {
  const isExpanded = expanded.has(key)
  const hasChildren = (node.children?.length ?? 0) > 0

  const requiredAsm = node.required
  const madeAsm = node.made

  out.push({
    key,
    kind: 'assembly',
    depth,
    code: node.code,
    name: node.name,
    materialLabel: null,
    required: requiredAsm,
    requiredProject: null,
    made: madeAsm,
    deficit: node.deficit,
    partHasDeficit: false,
    assemblyHasShortfall: node.deficit > 0,
    hasChildren,
    childCount: node.children?.length ?? 0,
    isExpanded,
    toggleKey: hasChildren ? key : null,
    entityId: node.id,
  })

  if (!isExpanded || !hasChildren || !node.children) return

  const nextAncestors = new Set(ancestorAssemblyIds)
  nextAncestors.add(node.id)

  for (const child of node.children) {
    if (child.kind === 'part') {
      const leaf = child as PartLeaf
      const childKey = PART_KEY(key, leaf.id)
      // «Бракує» now project-wide (per CONTEXT.md): склад єдиний для проекту,
      // тому path-deficit штучний. Filter і колонка узгоджені на project-level.
      const hasDeficit = leaf.project_deficit > 0
      const matSchema = leaf.material_code ? materialByCode?.get(leaf.material_code) : undefined
      const materialLabel = matSchema ? formatMaterial(matSchema) : leaf.material_code || null
      // requiredProject показуємо тільки коли path ≠ project — інакше «42 / 42» виглядає шумно.
      const showProjectRequired =
        leaf.project_total_required !== leaf.required_from_path ? leaf.project_total_required : null
      out.push({
        key: childKey,
        kind: 'part',
        depth: depth + 1,
        code: leaf.code,
        name: leaf.name,
        materialLabel,
        required: leaf.required_from_path,
        requiredProject: showProjectRequired,
        made: leaf.project_made,
        deficit: leaf.project_deficit,
        partHasDeficit: hasDeficit,
        assemblyHasShortfall: false,
        hasChildren: false,
        childCount: 0,
        isExpanded: false,
        toggleKey: null,
        entityId: leaf.id,
      })
      continue
    }

    // child.kind === 'assembly'
    const sub = child as AssemblyNode
    if (ancestorAssemblyIds.has(sub.id)) {
      out.push({
        key: ASSEMBLY_KEY(key, sub.id),
        kind: 'cyclic',
        depth: depth + 1,
        code: sub.code,
        name: sub.name,
        materialLabel: null,
        required: null,
        requiredProject: null,
        made: null,
        deficit: null,
        partHasDeficit: false,
        assemblyHasShortfall: false,
        hasChildren: false,
        childCount: 0,
        isExpanded: false,
        toggleKey: null,
        entityId: sub.id,
      })
      continue
    }

    walkAssembly(
      sub,
      depth + 1,
      ASSEMBLY_KEY(key, sub.id),
      nextAncestors,
      expanded,
      out,
      materialByCode,
    )
  }
}

/**
 * Collect every toggleable key in the tree (assemblies with children, skipping
 * cyclic refs). Used by the expand-all / collapse-all toolbar buttons.
 */
function collectToggleKeys(tree: readonly AssemblyNode[]): string[] {
  const out: string[] = []
  for (const root of tree) {
    walkForToggleKeys(root, ROOT_KEY(root.id), new Set<number>(), out)
  }
  return out
}

function walkForToggleKeys(
  node: AssemblyNode,
  key: string,
  ancestors: ReadonlySet<number>,
  out: string[],
): void {
  const hasChildren = (node.children?.length ?? 0) > 0
  if (hasChildren) out.push(key)
  if (!node.children) return
  const next = new Set(ancestors)
  next.add(node.id)
  for (const child of node.children) {
    if (child.kind !== 'assembly') continue
    const sub = child as AssemblyNode
    if (ancestors.has(sub.id)) continue
    walkForToggleKeys(sub, ASSEMBLY_KEY(key, sub.id), next, out)
  }
}
