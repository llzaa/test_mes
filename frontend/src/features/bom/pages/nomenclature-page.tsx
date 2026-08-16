import { PageHeader } from '@/components/layout/page-header'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from '@/components/ui/resizable'
import { messages } from '@/lib/i18n/messages'
import { Route } from '@/routes/projects/$projectId/_layout/nomenclature'
import { useSuspenseQuery } from '@tanstack/react-query'
import { ChevronsDownUp, ChevronsUpDown, Search, X } from 'lucide-react'
import { useCallback, useMemo, useState } from 'react'
import { InspectorPanel } from '../components/inspector/inspector-panel'
import { TreeEmptyState } from '../components/tree-empty-state'
import { TreeRowView } from '../components/tree-row'
import { useSelectedNode } from '../hooks/use-selected-node'
import {
  type TreeRow,
  allExpandableKeys,
  filterRowsBySearch,
  flattenStructureTree,
} from '../hooks/use-tree-flatten'
import { useTreeKeyboard } from '../hooks/use-tree-keyboard'
import { nomenclatureTreeQuery } from '../queries/nomenclature-tree-query'
import type { NodeKind } from '../types'

const SC = messages.bom.summaryChips
const TC = messages.bom.treeControls

/**
 * Read-only two-pane page: tree on the left, inspector that appears on the
 * right whenever something is selected. The tree fills the viewport when
 * `selected === null`; selecting a row reveals the inspector. Tree
 * expand/collapse state is purely local; selection is URL-driven via
 * `?node=` so links + history-back behave naturally.
 *
 * Search filter runs entirely client-side. While the search input is non-
 * empty we auto-expand the *entire* tree so matches in deep branches are
 * reachable; clearing the input restores the user's previous expand state.
 */
export function NomenclaturePage() {
  const { projectId } = Route.useParams()
  const projectIdNum = Number(projectId)
  const tree = useSuspenseQuery(nomenclatureTreeQuery(projectIdNum)).data
  const { selected, selectByRef, clear } = useSelectedNode()

  const [expanded, setExpanded] = useState<ReadonlySet<string>>(() => new Set())
  const [search, setSearch] = useState('')
  const isSearching = search.trim().length > 0

  // When searching, walk the *fully-expanded* tree so we can match deep rows;
  // when idle, honour the user's expand-state for normal browsing.
  const effectiveExpanded = useMemo(
    () => (isSearching ? allExpandableKeys(tree) : expanded),
    [isSearching, tree, expanded],
  )
  const baseRows = useMemo(
    () => flattenStructureTree(tree, effectiveExpanded),
    [tree, effectiveExpanded],
  )
  const rows = useMemo(
    () => (isSearching ? filterRowsBySearch(baseRows, search) : baseRows),
    [isSearching, baseRows, search],
  )

  const summary = useMemo(() => computeSummary(tree, baseRows), [tree, baseRows])

  const onToggle = useCallback((key: string) => {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }, [])

  const onExpandAll = useCallback(() => {
    setExpanded(allExpandableKeys(tree))
  }, [tree])

  const onCollapseAll = useCallback(() => {
    setExpanded(new Set())
  }, [])

  const keyboard = useTreeKeyboard({
    rows: rows.map((r) => ({
      key: r.key,
      kind: r.kind,
      hasChildren: r.hasChildren,
      isExpanded: r.isExpanded,
    })),
    onSelect: (key) => {
      const r = rows.find((x) => x.key === key)
      if (r) onSelect(r)
    },
    onToggle,
  })

  // Cyclic rows and the orphan-group virtual row aren't real entities to
  // select — clicking the orphan group expands it (handled inside the row);
  // cyclic refs deeplink to the original elsewhere in the tree.
  const onSelect = useCallback(
    (row: TreeRow) => {
      if (row.kind === 'cyclic') return
      if (row.isOrphan && row.entityId === -1) return
      const kind: NodeKind = row.kind === 'asm' ? 'assembly' : row.kind
      selectByRef({ kind, entityId: row.entityId })
    },
    [selectByRef],
  )

  const gridCols = 'grid-cols-[minmax(360px,1fr)_72px_96px_120px]'

  return (
    <>
      <ResizablePanelGroup
        direction="horizontal"
        autoSaveId="mes-nomenclature-layout"
        className="min-h-[calc(100vh-var(--header-h,80px))]"
      >
        <ResizablePanel
          id="tree"
          order={1}
          defaultSize={72}
          minSize={40}
          className="flex flex-col pr-3"
        >
          <PageHeader title={messages.nav.nomenclature} />

          <SummaryChips
            assemblies={summary.assemblies}
            parts={summary.parts}
            materials={summary.materials}
            totalWeightKg={summary.totalWeightKg}
          />

          <TreeToolbar
            search={search}
            onSearchChange={setSearch}
            onExpandAll={onExpandAll}
            onCollapseAll={onCollapseAll}
          />

          <div className="flex min-h-0 flex-1 flex-col rounded-md border border-border bg-card">
            <div className={`grid shrink-0 border-b border-border-strong bg-secondary ${gridCols}`}>
              <div className="px-3 py-1.5 text-2xs font-medium uppercase tracking-[0.04em] text-muted-foreground">
                {messages.bom.columns.structure}
              </div>
              <div className="px-3 py-1.5 text-right text-2xs font-medium uppercase tracking-[0.04em] text-muted-foreground">
                {messages.bom.columns.quantity}
              </div>
              <div className="px-3 py-1.5 text-right text-2xs font-medium uppercase tracking-[0.04em] text-muted-foreground">
                {messages.bom.columns.quantityTotal}
              </div>
              <div className="px-3 py-1.5 text-right text-2xs font-medium uppercase tracking-[0.04em] text-muted-foreground">
                {messages.bom.columns.weight}
              </div>
            </div>
            <div
              role="tree"
              aria-label={messages.nav.nomenclature}
              // biome-ignore lint/a11y/noNoninteractiveTabindex: tree is a focusable container per ARIA
              tabIndex={0}
              onKeyDown={keyboard.handleKeyDown}
              className="min-h-0 flex-1 overflow-auto outline-none focus-visible:ring-2 focus-visible:ring-ring/40 focus-visible:ring-offset-2"
            >
              {rows.length === 0 ? (
                isSearching ? (
                  <div className="px-3 py-6 text-sm text-muted-foreground">{TC.noMatches}</div>
                ) : (
                  <TreeEmptyState />
                )
              ) : (
                rows.map((row, idx) => {
                  const rowKind: NodeKind | null =
                    row.kind === 'cyclic'
                      ? null
                      : row.isOrphan && row.entityId === -1
                        ? null
                        : row.kind === 'asm'
                          ? 'assembly'
                          : row.kind
                  const isSelected =
                    selected !== null &&
                    rowKind !== null &&
                    selected.kind === rowKind &&
                    selected.entityId === row.entityId
                  return (
                    <TreeRowView
                      key={row.key}
                      row={row}
                      gridCols={gridCols}
                      isSelected={isSelected}
                      onSelect={() => {
                        keyboard.setFocusIndex(idx)
                        onSelect(row)
                      }}
                      onToggle={onToggle}
                      isFocused={idx === keyboard.focusIndex}
                    />
                  )
                })
              )}
            </div>
          </div>
        </ResizablePanel>
        {selected !== null && (
          <>
            <ResizableHandle withHandle />
            <ResizablePanel
              id="inspector"
              order={2}
              defaultSize={28}
              minSize={18}
              maxSize={45}
              className="pl-3"
            >
              <InspectorPanel projectId={projectIdNum} selected={selected} onClose={clear} />
            </ResizablePanel>
          </>
        )}
      </ResizablePanelGroup>
    </>
  )
}

/** Inline summary bar — counts + total weight rollup. All values come from
 *  the in-memory tree response; no extra fetch. */
function SummaryChips({
  assemblies,
  parts,
  materials,
  totalWeightKg,
}: {
  assemblies: number
  parts: number
  materials: number
  totalWeightKg: number | null
}) {
  return (
    <div className="mb-3 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
      <span className="rounded-full bg-secondary px-2 py-0.5 font-mono tabular-nums">
        {SC.assemblies(assemblies)}
      </span>
      <span className="rounded-full bg-secondary px-2 py-0.5 font-mono tabular-nums">
        {SC.parts(parts)}
      </span>
      <span className="rounded-full bg-secondary px-2 py-0.5 font-mono tabular-nums">
        {SC.materials(materials)}
      </span>
      {totalWeightKg !== null && (
        <span className="rounded-full bg-secondary px-2 py-0.5 font-mono tabular-nums">
          {SC.totalWeight(formatTotalWeight(totalWeightKg))}
        </span>
      )}
    </div>
  )
}

function TreeToolbar({
  search,
  onSearchChange,
  onExpandAll,
  onCollapseAll,
}: {
  search: string
  onSearchChange: (v: string) => void
  onExpandAll: () => void
  onCollapseAll: () => void
}) {
  return (
    <div className="mb-2 flex items-center gap-2">
      <div className="relative flex-1">
        <Search
          size={14}
          className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground"
          aria-hidden
        />
        <Input
          value={search}
          onChange={(e) => onSearchChange(e.target.value)}
          placeholder={TC.searchPlaceholder}
          aria-label={TC.searchPlaceholder}
          className="pl-8 pr-8"
        />
        {search && (
          <button
            type="button"
            onClick={() => onSearchChange('')}
            aria-label="Очистити пошук"
            className="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
          >
            <X size={14} />
          </button>
        )}
      </div>
      <Button type="button" variant="outline" size="sm" onClick={onExpandAll}>
        <ChevronsUpDown size={14} className="mr-1" aria-hidden />
        {TC.expandAll}
      </Button>
      <Button type="button" variant="outline" size="sm" onClick={onCollapseAll}>
        <ChevronsDownUp size={14} className="mr-1" aria-hidden />
        {TC.collapseAll}
      </Button>
    </div>
  )
}

interface Summary {
  assemblies: number
  parts: number
  materials: number
  /** Rolled-up total weight across the project, kg. Null when nothing
   *  in the BOM carries a `unit_weight_kg`. */
  totalWeightKg: number | null
}

/** Compute summary counts + total weight from the already-fetched tree.
 *  Counts come from the flat response (every entity is listed once); total
 *  weight is the sum of `weightKg` on every root-assembly row (which already
 *  contains the full rollup for its subtree). Sub-rows are NOT summed —
 *  they'd double-count the same physical assembly. */
function computeSummary(
  tree: {
    assemblies: ReadonlyArray<unknown>
    parts: ReadonlyArray<unknown>
    materials: ReadonlyArray<unknown>
    top_level_assembly_ids: ReadonlyArray<number>
  },
  baseRows: readonly TreeRow[],
): Summary {
  let totalWeight: number | null = null
  // Sum weights of root assemblies only — each root row already carries the
  // rollup for its subtree, so adding children would double-count.
  for (const r of baseRows) {
    if (r.depth === 0 && r.kind === 'asm' && !r.isOrphan && r.weightKg !== null) {
      totalWeight = (totalWeight ?? 0) + r.weightKg
    }
  }
  return {
    assemblies: tree.assemblies.length,
    parts: tree.parts.length,
    materials: tree.materials.length,
    totalWeightKg: totalWeight,
  }
}

/** Format total project weight: tonnes for ≥1000 kg, kg otherwise.
 *  Unit suffix included so the caller renders a stable chip without juggling
 *  tonne/kg branches at the call site. */
function formatTotalWeight(kg: number): string {
  if (kg >= 1000) {
    return `${(kg / 1000).toLocaleString('uk-UA', { maximumFractionDigits: 2 })} т`
  }
  return `${kg.toLocaleString('uk-UA', { maximumFractionDigits: 1 })} кг`
}
