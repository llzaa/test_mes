import { useSuspenseQuery } from '@tanstack/react-query'
import { useNavigate, useSearch } from '@tanstack/react-router'
import { type ReactNode, Suspense, useEffect, useMemo, useState } from 'react'

import { PageHeader } from '@/components/layout/page-header'
import { EmptyState } from '@/components/ui/empty-state'
import { projectMaterialsQuery, projectPartsQuery } from '@/features/bom/queries/bom-query'
import { DeficitsAssemblyView } from '@/features/deficits/components/deficits-assembly-view'
import {
  type DeficitsFilterMode,
  DeficitsFilters,
  type DeficitsViewMode,
} from '@/features/deficits/components/deficits-filters'
import { DeficitsMaterialView } from '@/features/deficits/components/deficits-material-view'
import { DeficitsPartView } from '@/features/deficits/components/deficits-part-view'
import {
  DeficitsScopedCards,
  DeficitsSummaryCards,
} from '@/features/deficits/components/deficits-summary-cards'
import { DeficitsTree } from '@/features/deficits/components/deficits-tree'
import { collectPartOptions, filterDeficitsTree } from '@/features/deficits/lib/filter-tree'
import {
  aggregateParts,
  filterAssemblies,
  partsForMaterials,
  selectedPartRows,
} from '@/features/deficits/lib/part-views'
import { projectDeficitsQuery } from '@/features/deficits/queries/deficits-query'
import { ProjectSwitcher } from '@/features/projects/components/project-switcher'
import { projectsListQuery } from '@/features/projects/queries/projects-query'
import type { AssemblyNode } from '@/lib/api/generated/types.ts/assemblyNode'
import type { DeficitsResponse } from '@/lib/api/generated/types.ts/deficitsResponse'
import type { MaterialOut } from '@/lib/api/generated/types.ts/materialOut'
import type { PartLeaf } from '@/lib/api/generated/types.ts/partLeaf'
import type { PartSchema } from '@/lib/api/generated/types.ts/partSchema'
import { messages } from '@/lib/i18n/messages'
import { useKeepPreviousQuery } from '@/lib/query/use-keep-previous-query'
import { cn } from '@/lib/utils'

const EMPTY_STRINGS: ReadonlySet<string> = new Set<string>()
const EMPTY_NUMBERS: ReadonlySet<number> = new Set<number>()

/** Persist the last-viewed project so the report opens on it next time. */
const LAST_PROJECT_KEY = 'mes.reports.deficit.lastProjectId'
function readLastProject(): number | undefined {
  try {
    const v = localStorage.getItem(LAST_PROJECT_KEY)
    const n = v ? Number(v) : Number.NaN
    return Number.isFinite(n) ? n : undefined
  } catch {
    return undefined
  }
}
function writeLastProject(id: number): void {
  try {
    localStorage.setItem(LAST_PROJECT_KEY, String(id))
  } catch {
    // storage unavailable (private mode / quota) — last-project memory is best-effort
  }
}

function collectMaterialCodes(tree: readonly AssemblyNode[]): string[] {
  const set = new Set<string>()
  const visit = (children: readonly (AssemblyNode | PartLeaf)[] | undefined) => {
    for (const child of children ?? []) {
      if (child.kind === 'part') {
        const leaf = child as PartLeaf
        if (leaf.material_code) set.add(leaf.material_code)
      } else {
        visit((child as AssemblyNode).children)
      }
    }
  }
  for (const root of tree) visit(root.children)
  return [...set].sort()
}

/**
 * Thin data wrapper — fetches the three project-scoped queries with
 * keep-previous-data, so switching project dims the prior report instead of
 * unmounting it (no Suspense fallback flash, and the lens/scroll survive the
 * switch). First load (cold cache) shows a body-local placeholder.
 */
function DeficitContent({
  projectId,
  projectSelect,
}: {
  projectId: number
  projectSelect: ReactNode
}) {
  const deficits = useKeepPreviousQuery(projectDeficitsQuery(projectId))
  const materials = useKeepPreviousQuery(projectMaterialsQuery(projectId))
  const parts = useKeepPreviousQuery(projectPartsQuery(projectId))

  if (!deficits.data || !materials.data || !parts.data) {
    return (
      <div>
        <PageHeader title={messages.reports.deficit.title} actions={projectSelect} />
        <p className="text-muted-foreground">{messages.common.loading}</p>
      </div>
    )
  }

  return (
    <DeficitReportBody
      projectId={projectId}
      projectSelect={projectSelect}
      deficits={deficits.data}
      materials={materials.data}
      parts={parts.data}
      // projectMaterialsQuery is global (key stable across projects) — the dim
      // signal comes from the project-scoped deficits/parts queries.
      dim={deficits.isPlaceholderData || parts.isPlaceholderData}
    />
  )
}

function DeficitReportBody({
  projectId,
  projectSelect,
  deficits,
  materials,
  parts,
  dim,
}: {
  projectId: number
  projectSelect: ReactNode
  deficits: DeficitsResponse
  materials: readonly MaterialOut[]
  parts: readonly PartSchema[]
  dim: boolean
}) {
  const {
    project,
    summary,
    tree,
    parts_index: partsIndex,
    assemblies_index: assembliesIndex,
  } = deficits
  const materialByCode = useMemo(
    () => new Map(materials.map((m) => [m.code, m] as const)),
    [materials],
  )
  // Per-part weight (kg) for deficit-tonnage in the part/material flat views.
  const weightByPartId = useMemo(
    () => new Map(parts.map((p) => [p.id, Number(p.unit_weight_kg ?? 0)] as const)),
    [parts],
  )

  // The view (lens) is now an explicit choice — not derived from which filter
  // chip the user happened to touch. Switching lens clears the other lens's
  // selection so the two filters never bleed into one another.
  const [viewMode, setViewMode] = useState<DeficitsViewMode>('tree')
  const [mode, setMode] = useState<DeficitsFilterMode>('all')
  const [selectedMaterialCodes, setSelectedMaterialCodes] =
    useState<ReadonlySet<string>>(EMPTY_STRINGS)
  const [selectedPartIds, setSelectedPartIds] = useState<ReadonlySet<number>>(EMPTY_NUMBERS)
  const [query, setQuery] = useState('')

  // The component no longer remounts per project (the `key` remount that used
  // to flash a fallback is gone), so reset project-scoped selections on switch.
  // The lens (viewMode) intentionally persists — it's project-agnostic.
  // biome-ignore lint/correctness/useExhaustiveDependencies: reset only when the project changes
  useEffect(() => {
    setSelectedMaterialCodes(EMPTY_STRINGS)
    setSelectedPartIds(EMPTY_NUMBERS)
    setQuery('')
  }, [projectId])

  const handleViewModeChange = (next: DeficitsViewMode) => {
    setViewMode(next)
    if (next !== 'materials') setSelectedMaterialCodes(EMPTY_STRINGS)
    if (next !== 'parts') setSelectedPartIds(EMPTY_NUMBERS)
  }

  const availableMaterialCodes = useMemo(() => collectMaterialCodes(tree), [tree])
  const availableParts = useMemo(() => collectPartOptions(tree), [tree])
  const allPartIds = useMemo(() => new Set(partsIndex.map((p) => p.id)), [partsIndex])

  const filteredTree = useMemo(
    () =>
      filterDeficitsTree(tree, {
        mode,
        materials: EMPTY_STRINGS,
        parts: EMPTY_NUMBERS,
        query: query.trim(),
      }),
    [tree, mode, query],
  )
  const isFiltering = mode !== 'all' || query.trim().length > 0

  const trimmedQuery = query.trim()
  const onlyDeficit = mode === 'with-deficit'

  // "Show all" by default: an empty selection in a flat view means "every
  // material / every part", narrowed only by the search box and deficit toggle.
  const effectiveMaterialCodes = useMemo(
    () =>
      selectedMaterialCodes.size > 0 ? selectedMaterialCodes : new Set(availableMaterialCodes),
    [selectedMaterialCodes, availableMaterialCodes],
  )
  const effectivePartIds = useMemo(
    () => (selectedPartIds.size > 0 ? selectedPartIds : allPartIds),
    [selectedPartIds, allPartIds],
  )

  const partRows = useMemo(
    () =>
      viewMode === 'parts'
        ? selectedPartRows(partsIndex, effectivePartIds, { query: trimmedQuery, onlyDeficit })
        : [],
    [viewMode, partsIndex, effectivePartIds, trimmedQuery, onlyDeficit],
  )
  const materialRows = useMemo(
    () =>
      viewMode === 'materials'
        ? partsForMaterials(partsIndex, effectiveMaterialCodes, {
            query: trimmedQuery,
            onlyDeficit,
          })
        : [],
    [viewMode, partsIndex, effectiveMaterialCodes, trimmedQuery, onlyDeficit],
  )
  const assemblyRows = useMemo(
    () =>
      viewMode === 'assemblies'
        ? filterAssemblies(assembliesIndex, { query: trimmedQuery, onlyDeficit })
        : [],
    [viewMode, assembliesIndex, trimmedQuery, onlyDeficit],
  )
  // Scoped KPI totals for the contextual cards (visible subset only).
  const scopedTotals = useMemo(
    () => aggregateParts(viewMode === 'parts' ? partRows : materialRows, weightByPartId),
    [viewMode, partRows, materialRows, weightByPartId],
  )

  return (
    <div>
      <PageHeader
        title={messages.reports.deficit.title}
        subtitle={`${project.code} · ${project.name}`}
        actions={projectSelect}
      />
      {/* keep-previous-data: dim the report while a new project loads; the
          project picker in the header stays interactive (outside this wrapper). */}
      <div className={cn(dim && 'pointer-events-none opacity-60 transition-opacity')}>
        {viewMode === 'tree' || viewMode === 'assemblies' ? (
          <DeficitsSummaryCards summary={summary} />
        ) : (
          <DeficitsScopedCards totals={scopedTotals} />
        )}
        <DeficitsFilters
          viewMode={viewMode}
          onViewModeChange={handleViewModeChange}
          mode={mode}
          onModeChange={setMode}
          availableMaterialCodes={availableMaterialCodes}
          selectedMaterialCodes={selectedMaterialCodes}
          onMaterialsChange={setSelectedMaterialCodes}
          materialByCode={materialByCode}
          availableParts={availableParts}
          selectedPartIds={selectedPartIds}
          onPartsChange={setSelectedPartIds}
          query={query}
          onQueryChange={setQuery}
        />
        {viewMode === 'assemblies' ? (
          assemblyRows.length > 0 ? (
            <DeficitsAssemblyView rows={assemblyRows} />
          ) : (
            <EmptyState title={messages.deficits.emptyFiltered} />
          )
        ) : viewMode === 'parts' ? (
          partRows.length > 0 ? (
            <DeficitsPartView parts={partRows} tree={tree} weightByPartId={weightByPartId} />
          ) : (
            <EmptyState title={messages.deficits.emptyFiltered} />
          )
        ) : viewMode === 'materials' ? (
          materialRows.length > 0 ? (
            <DeficitsMaterialView
              rows={materialRows}
              weightByPartId={weightByPartId}
              materialByCode={materialByCode}
            />
          ) : (
            <EmptyState title={messages.deficits.emptyFiltered} />
          )
        ) : (
          <DeficitsTree
            tree={filteredTree}
            summary={summary}
            materialByCode={materialByCode}
            emptyMessage={isFiltering ? messages.deficits.emptyFiltered : undefined}
          />
        )}
      </div>
    </div>
  )
}

/**
 * Resolves the active project from the URL, with a last-viewed fallback, and
 * renders the report directly — no full-page project gate. The project is
 * picked / switched via the in-header combobox; `?project_id=` stays the source
 * of truth so links remain shareable.
 */
function DeficitsReport() {
  const { project_id } = useSearch({ strict: false }) as { project_id?: number }
  const navigate = useNavigate()
  const projects = useSuspenseQuery(projectsListQuery()).data

  const urlValid = project_id != null && projects.some((p) => p.id === project_id)
  const last = readLastProject()
  const lastValid = last != null && projects.some((p) => p.id === last) ? last : undefined
  const resolvedId = urlValid ? project_id : (lastValid ?? projects[0]?.id)

  useEffect(() => {
    if (resolvedId != null && resolvedId !== project_id) {
      void navigate({ to: '/reports/deficit/', search: { project_id: resolvedId }, replace: true })
    }
    if (resolvedId != null) writeLastProject(resolvedId)
  }, [resolvedId, project_id, navigate])

  if (resolvedId == null) {
    return (
      <div className="max-w-lg">
        <PageHeader title={messages.reports.deficit.title} />
        <p className="text-muted-foreground">{messages.reports.picker.empty}</p>
      </div>
    )
  }

  const projectSelect = (
    <div className="w-64">
      <ProjectSwitcher
        activeProjectId={resolvedId}
        onSelectProject={(id) =>
          void navigate({ to: '/reports/deficit/', search: { project_id: id } })
        }
      />
    </div>
  )

  // No `key` remount and no inner Suspense: DeficitContent uses keep-previous
  // data, so switching project dims the prior report instead of unmounting it.
  return <DeficitContent projectId={resolvedId} projectSelect={projectSelect} />
}

export function ReportsDeficitPage() {
  return (
    <Suspense fallback={<p className="text-muted-foreground">{messages.common.loading}</p>}>
      <DeficitsReport />
    </Suspense>
  )
}
