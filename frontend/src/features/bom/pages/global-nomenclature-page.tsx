import { PageHeader } from '@/components/layout/page-header'
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from '@/components/ui/resizable'
import { useIsAdmin } from '@/features/auth/hooks/use-is-admin'
import {
  appsBomApiCreatePartEndpoint,
  appsBomApiUpdatePartEndpoint,
  appsCatalogApiUpdateMaterial,
} from '@/lib/api/generated/endpoints'
import { messages } from '@/lib/i18n/messages'
import { Route } from '@/routes/_app/nomenclature'
import { useQueryClient, useSuspenseQuery } from '@tanstack/react-query'
import { useCallback, useState } from 'react'
import { toast } from 'sonner'

import { CycleErrorChips } from '../components/cycle-error-toast'
import {
  type DeleteTarget,
  EntityDeleteDialog,
  type FolderCreateContext,
  FolderCreateDialog,
  FolderDeleteDialog,
  GlobalAddMenu,
  GlobalInspectorPanel,
  type GlobalTreeRow,
  GlobalTreeRowView,
  QuantityPromptDialog,
  useGlobalTreeFlatten,
} from '../components/global-tree'
import { useGlobalSelectedNode } from '../hooks/use-global-selected-node'
import { useCreateComponentGlobal, useUpdateAssemblyGlobal } from '../queries/global-mutations'
import {
  globalNomenclatureTreeQuery,
  invalidateGlobalNomenclatureTree,
} from '../queries/global-nomenclature-tree-query'
import { invalidateNomenclatureTree } from '../queries/invalidate-nomenclature-tree'
import { extractCyclePath } from '../queries/nomenclature-mutations'
import type { NodeKind } from '../types'

/**
 * Cross-project Nomenclature page (1С-style). Tree on the left, inspector on
 * the right. Tree contains:
 *   - one section per project (folder tree → items → recursive BOM expansion);
 *   - global Material catalog section.
 *
 * Mutations land via the global-mutations hooks; cache invalidation refreshes
 * both the per-project structure tree AND the global aggregator.
 */
export function GlobalNomenclaturePage() {
  const tree = useSuspenseQuery(globalNomenclatureTreeQuery()).data
  const search = Route.useSearch()
  const isAdmin = useIsAdmin()
  const { selected, selectByRef, startCreate, enterEdit, exitEdit, clear } = useGlobalSelectedNode()
  const panelMode: 'view' | 'edit' = search.mode === 'edit' ? 'edit' : 'view'

  // Auto-expand all section headers by default so the user lands on a useful
  // view rather than a fully-collapsed shell.
  const initialExpanded = useState<ReadonlySet<string>>(() => {
    const s = new Set<string>()
    for (const project of tree.projects) s.add(`proj:${project.id}`)
    s.add('glb')
    return s
  })[0]
  const [expanded, setExpanded] = useState<ReadonlySet<string>>(initialExpanded)
  const rows = useGlobalTreeFlatten(tree, expanded)

  const onToggle = useCallback((key: string) => {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }, [])

  // ─────────────────────── Mutations + DnD wiring
  const qc = useQueryClient()
  const createComponentMut = useCreateComponentGlobal()
  const updateAssemblyMut = useUpdateAssemblyGlobal()

  // Quantity-prompt state for the BOM-attach DnD path.
  const [pendingAttach, setPendingAttach] = useState<{
    source: { kind: 'part' | 'assembly'; id: number; projectId: number; code: string }
    target: { id: number; projectId: number; code: string }
  } | null>(null)

  const onMoveItemToFolder = useCallback(
    async (
      item: { kind: 'part' | 'assembly' | 'material'; id: number; projectId: number | null },
      targetGroupId: number | null,
      targetProjectId: number | null,
    ) => {
      try {
        if (item.kind === 'part' && item.projectId != null) {
          await appsBomApiUpdatePartEndpoint(item.projectId, item.id, {
            group_id: targetGroupId,
          })
          invalidateNomenclatureTree(qc, item.projectId)
        } else if (item.kind === 'assembly' && item.projectId != null) {
          await updateAssemblyMut.mutateAsync({
            projectId: item.projectId,
            assemblyId: item.id,
            payload: { group_id: targetGroupId },
          })
        } else if (item.kind === 'material') {
          await appsCatalogApiUpdateMaterial(item.id, { group_id: targetGroupId })
          invalidateGlobalNomenclatureTree(qc)
        }
        toast.success(messages.bom.editComponent.saved)
      } catch (err) {
        toast.error(err instanceof Error ? err.message : messages.bom.forms.common.saveError)
      }
      // Cross-project guard already enforced by canDropOnFolder; backend
      // independently validates. `targetProjectId` is informational here.
      void targetProjectId
    },
    [qc, updateAssemblyMut],
  )

  const onAttachToAssembly = useCallback(
    (
      source: { kind: 'part' | 'assembly'; id: number; projectId: number },
      targetAssemblyId: number,
      targetProjectId: number,
    ) => {
      // Surface the quantity prompt; commit happens in the dialog's onConfirm.
      const sourceCode = rows.find(
        (r) => r.entityId === source.id && (r.kind === 'part' || r.kind === 'assembly'),
      )?.code
      const targetCode = rows.find(
        (r) => r.kind === 'assembly' && r.entityId === targetAssemblyId,
      )?.code
      setPendingAttach({
        source: { ...source, code: sourceCode ?? `#${source.id}` },
        target: {
          id: targetAssemblyId,
          projectId: targetProjectId,
          code: targetCode ?? `#${targetAssemblyId}`,
        },
      })
    },
    [rows],
  )

  const confirmAttach = useCallback(
    async (quantity: number) => {
      if (!pendingAttach) return
      const { source, target } = pendingAttach
      try {
        await createComponentMut.mutateAsync({
          projectId: target.projectId,
          assemblyId: target.id,
          payload: {
            component_kind: source.kind === 'part' ? 'DET' : 'ASM',
            component_id: source.id,
            quantity,
          },
        })
        toast.success(messages.bom.addComponent.saved)
        setPendingAttach(null)
      } catch (err) {
        const cyclePath = extractCyclePath(err)
        if (cyclePath) {
          toast.error(
            <CycleErrorChips path={cyclePath} title={messages.bom.addComponent.cycleErrorTitle} />,
            { duration: 8000 },
          )
          setPendingAttach(null)
          return
        }
        toast.error(err instanceof Error ? err.message : messages.bom.forms.common.saveError)
      }
    },
    [pendingAttach, createComponentMut],
  )

  const onAttachMaterialToPart = useCallback(
    async (materialId: number, partId: number, projectId: number) => {
      try {
        await appsBomApiUpdatePartEndpoint(projectId, partId, { material_id: materialId })
        invalidateNomenclatureTree(qc, projectId)
        toast.success(messages.bom.editComponent.saved)
      } catch (err) {
        toast.error(err instanceof Error ? err.message : messages.bom.forms.common.saveError)
      }
    },
    [qc],
  )

  // ─────────────────────── Selection wiring
  const onSelect = useCallback(
    (row: GlobalTreeRow) => {
      if (row.kind === 'cyclic') return
      if (
        row.kind === 'project-header' ||
        row.kind === 'global-header' ||
        row.kind === 'orphan-folder'
      )
        return
      if (row.kind === 'folder') {
        selectByRef({ kind: 'group', entityId: row.entityId, projectId: row.projectId })
        return
      }
      if (row.kind === 'material') {
        selectByRef({ kind: 'material', entityId: row.entityId, projectId: null })
        return
      }
      if (row.kind === 'part' || row.kind === 'component') {
        selectByRef({ kind: 'part', entityId: row.entityId, projectId: row.projectId })
        return
      }
      if (row.kind === 'assembly') {
        selectByRef({ kind: 'assembly', entityId: row.entityId, projectId: row.projectId })
      }
    },
    [selectByRef],
  )

  const onAdd = useCallback(
    (kind: NodeKind) => {
      // No URL-preselect on toolbar add — the user will pick project / folder
      // inside the form (ProjectPicker + NomenclatureGroupPicker).
      startCreate(kind)
    },
    [startCreate],
  )

  // Touch unused vars to satisfy the noUnusedParameters lint without
  // dropping them (kept for documentation of the expected signature).
  void appsBomApiCreatePartEndpoint

  // ─────────────────────── Folder CRUD dialogs
  const [folderCreate, setFolderCreate] = useState<FolderCreateContext | null>(null)
  const [folderDelete, setFolderDelete] = useState<{ id: number; label: string | null } | null>(
    null,
  )

  const onAddFolderTopLevel = useCallback(() => {
    setFolderCreate({ parentId: null, projectId: null, allowProjectPick: true })
  }, [])

  const onAddSubfolder = useCallback((folderId: number, projectId: number | null) => {
    setFolderCreate({ parentId: folderId, projectId })
  }, [])

  // ─────────────────────── Delete dialogs
  // `entityDelete` covers material / part / assembly (shared confirm dialog).
  // Folder delete still goes through the dedicated FolderDeleteDialog because
  // the backend "reparent then hard-delete" semantics deserve a distinct
  // copy. Both are triggered from the inspector panel's trash icon.
  const [entityDelete, setEntityDelete] = useState<DeleteTarget | null>(null)
  const onRequestInspectorDelete = useCallback(() => {
    if (selected === null || selected.kind === 'new') return
    if (selected.kind === 'group') {
      const row = rows.find((r) => r.kind === 'folder' && r.entityId === selected.entityId)
      setFolderDelete({
        id: selected.entityId,
        label: row ? `${row.code} · ${row.name}` : null,
      })
      return
    }
    const row = rows.find(
      (r) =>
        (r.kind === selected.kind || (r.kind === 'component' && selected.kind === 'part')) &&
        r.entityId === selected.entityId,
    )
    const code = row?.code ?? `#${selected.entityId}`
    const name = row?.name ?? ''
    if (selected.kind === 'material') {
      setEntityDelete({ kind: 'material', id: selected.entityId, code, name })
      return
    }
    if (selected.projectId == null) return
    setEntityDelete({
      kind: selected.kind,
      id: selected.entityId,
      projectId: selected.projectId,
      code,
      name,
    })
  }, [rows, selected])

  const gridCols = 'grid-cols-[minmax(360px,1fr)_72px_120px]'

  return (
    <>
      <ResizablePanelGroup
        direction="horizontal"
        autoSaveId="mes-global-nomenclature-layout"
        className="min-h-[calc(100vh-var(--header-h,80px))]"
      >
        <ResizablePanel
          id="tree"
          order={1}
          defaultSize={70}
          minSize={40}
          className="flex flex-col pr-3"
        >
          <PageHeader
            title={messages.nav.nomenclature}
            actions={
              isAdmin ? <GlobalAddMenu onAdd={onAdd} onAddFolder={onAddFolderTopLevel} /> : null
            }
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
                {messages.bom.columns.weight}
              </div>
            </div>
            <div
              role="tree"
              aria-label={messages.nav.nomenclature}
              // biome-ignore lint/a11y/noNoninteractiveTabindex: tree is a focusable container per ARIA
              tabIndex={0}
              className="min-h-0 flex-1 overflow-auto outline-none focus-visible:ring-2 focus-visible:ring-ring/40"
            >
              {rows.map((row) => {
                const isSelected = selectedRowMatches(selected, row)
                return (
                  <GlobalTreeRowView
                    key={row.key}
                    row={row}
                    gridCols={gridCols}
                    isSelected={isSelected}
                    onSelect={() => onSelect(row)}
                    onToggle={onToggle}
                    isAdmin={isAdmin}
                    dndEnabled={isAdmin}
                    onAddSubfolder={onAddSubfolder}
                    onMoveItemToFolder={onMoveItemToFolder}
                    onAttachToAssembly={onAttachToAssembly}
                    onAttachMaterialToPart={onAttachMaterialToPart}
                  />
                )
              })}
            </div>
          </div>
        </ResizablePanel>
        {selected !== null && (
          <>
            <ResizableHandle withHandle />
            <ResizablePanel
              id="inspector"
              order={2}
              defaultSize={30}
              minSize={20}
              maxSize={50}
              className="pl-3"
            >
              <GlobalInspectorPanel
                selected={selected}
                mode={panelMode}
                isAdmin={isAdmin}
                onClose={clear}
                onEnterEdit={enterEdit}
                onExitEdit={exitEdit}
                onCreated={clear}
                onRequestDelete={onRequestInspectorDelete}
              />
            </ResizablePanel>
          </>
        )}
      </ResizablePanelGroup>

      <QuantityPromptDialog
        open={pendingAttach !== null}
        sourceCode={pendingAttach?.source.code ?? ''}
        targetCode={pendingAttach?.target.code ?? ''}
        onConfirm={confirmAttach}
        onCancel={() => setPendingAttach(null)}
      />

      <FolderCreateDialog
        open={folderCreate !== null}
        context={folderCreate}
        onOpenChange={(o) => (o ? null : setFolderCreate(null))}
      />

      <FolderDeleteDialog
        open={folderDelete !== null}
        folderId={folderDelete?.id ?? null}
        folderLabel={folderDelete?.label ?? null}
        onOpenChange={(o) => (o ? null : setFolderDelete(null))}
        onDeleted={clear}
      />

      <EntityDeleteDialog
        open={entityDelete !== null}
        target={entityDelete}
        onOpenChange={(o) => (o ? null : setEntityDelete(null))}
        onDeleted={clear}
      />
    </>
  )
}

function selectedRowMatches(
  selected: ReturnType<typeof useGlobalSelectedNode>['selected'],
  row: GlobalTreeRow,
): boolean {
  if (selected === null || selected.kind === 'new') return false
  if (selected.kind === 'group' && row.kind === 'folder' && selected.entityId === row.entityId) {
    return true
  }
  if (
    selected.kind === 'material' &&
    row.kind === 'material' &&
    selected.entityId === row.entityId
  ) {
    return true
  }
  if (
    selected.kind === 'part' &&
    (row.kind === 'part' || row.kind === 'component') &&
    selected.entityId === row.entityId &&
    selected.projectId === row.projectId
  ) {
    return true
  }
  if (
    selected.kind === 'assembly' &&
    row.kind === 'assembly' &&
    selected.entityId === row.entityId &&
    selected.projectId === row.projectId
  ) {
    return true
  }
  return false
}
