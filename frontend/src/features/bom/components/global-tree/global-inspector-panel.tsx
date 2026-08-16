import { Button } from '@/components/ui/button'
import {
  appsBomApiGetAssembly,
  appsBomApiGetGroup,
  appsBomApiGetPart,
  appsCatalogApiGetMaterial,
  getAppsBomApiGetAssemblyQueryKey,
  getAppsBomApiGetGroupQueryKey,
  getAppsBomApiGetPartQueryKey,
  getAppsCatalogApiGetMaterialQueryKey,
} from '@/lib/api/generated/endpoints'
import type { AssemblyOut } from '@/lib/api/generated/types.ts/assemblyOut'
import type { MaterialOut } from '@/lib/api/generated/types.ts/materialOut'
import type { NomenclatureGroupOut } from '@/lib/api/generated/types.ts/nomenclatureGroupOut'
import type { PartOut } from '@/lib/api/generated/types.ts/partOut'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Pencil, Trash2, X } from 'lucide-react'
import { Suspense } from 'react'
import { ErrorBoundary } from 'react-error-boundary'

import type { GlobalSelected, NodeKind } from '../../types'
import { AssemblyForm } from '../inspector/assembly-form'
import { InspectorEmptyState } from '../inspector/inspector-empty-state'
import { MaterialForm } from '../inspector/material-form'
import { PartForm } from '../inspector/part-form'
import { AssemblyView, MaterialView, PartView } from '../inspector/view-mode-fields'
import { GlobalGroupForm } from './global-group-form'
import { GlobalGroupView } from './global-group-view'

interface GlobalInspectorPanelProps {
  selected: GlobalSelected
  /** URL `?mode=`. Ignored for non-admin users. */
  mode: 'view' | 'edit'
  isAdmin: boolean
  onClose: () => void
  onEnterEdit: () => void
  onExitEdit: () => void
  onCreated: () => void
  /** Open the delete-confirm dialog for the currently selected entity. */
  onRequestDelete?: () => void
}

/**
 * Inspector for the global Nomenclature page. Wraps the existing
 * Material/Part/Assembly forms with a project-aware shell that:
 *   - derives projectId from `selected.projectId` for view/edit;
 *   - passes `requireProjectPicker` when creating a Part/Assembly without a
 *     URL-preselected project;
 *   - renders Group view/edit (kind=group) using its own dedicated form.
 */
export function GlobalInspectorPanel({
  selected,
  mode,
  isAdmin,
  onClose,
  onEnterEdit,
  onExitEdit,
  onCreated,
  onRequestDelete,
}: GlobalInspectorPanelProps) {
  const showHeader = selected !== null
  const showEdit = showHeader && isAdmin && selected.kind !== 'new' && mode === 'view'
  // Delete is exposed only in view mode for the four deletable kinds. Edit-mode
  // already has its own delete affordance inside the form for some surfaces;
  // gating to view keeps the header from sprouting two destructive controls.
  const showDelete =
    showHeader &&
    isAdmin &&
    mode === 'view' &&
    onRequestDelete !== undefined &&
    selected.kind !== 'new' &&
    (selected.kind === 'material' ||
      selected.kind === 'part' ||
      selected.kind === 'assembly' ||
      selected.kind === 'group')
  const headerTitle = headerTitleFor(selected, mode)
  const subtitle = subtitleFor(mode, selected)

  return (
    <aside
      data-slot="global-inspector-panel"
      className="flex h-full flex-col overflow-hidden rounded-md border border-border bg-card"
    >
      <div
        data-slot="inspector-panel-header"
        className="sticky top-0 z-10 flex items-start justify-between gap-2 rounded-t-md border-b border-border bg-card px-3 py-2"
      >
        <div className="min-w-0 space-y-0.5">
          <h2 className="truncate text-sm font-semibold tracking-tight text-foreground">
            {headerTitle}
          </h2>
          {selected !== null && <p className="text-xs text-muted-foreground">{subtitle}</p>}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {showEdit && (
            <Button type="button" variant="outline" size="sm" onClick={onEnterEdit}>
              <Pencil className="mr-1 size-3.5" aria-hidden />
              {messages.bom.inspector.actions.edit}
            </Button>
          )}
          {showDelete && (
            <Button
              type="button"
              variant="ghost"
              size="icon"
              onClick={onRequestDelete}
              aria-label={messages.common.delete}
              className="text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
            >
              <Trash2 size={16} aria-hidden />
            </Button>
          )}
          {showHeader && (
            <Button
              type="button"
              variant="ghost"
              size="icon"
              onClick={onClose}
              aria-label={messages.bom.inspector.closePanel}
            >
              <X size={16} aria-hidden />
            </Button>
          )}
        </div>
      </div>
      <div className="flex-1 overflow-y-auto">
        {selected === null ? (
          <InspectorEmptyState />
        ) : (
          <div className="p-3">
            <ErrorBoundary
              resetKeys={[selected.kind, 'entityId' in selected ? selected.entityId : 'new', mode]}
              fallback={<span className="text-sm text-destructive">Не вдалося завантажити</span>}
            >
              <Suspense
                fallback={
                  <span className="text-sm text-muted-foreground">{messages.common.loading}</span>
                }
              >
                <Body
                  selected={selected}
                  mode={isAdmin ? mode : 'view'}
                  isAdmin={isAdmin}
                  onExitEdit={onExitEdit}
                  onCreated={onCreated}
                  onClose={onClose}
                />
              </Suspense>
            </ErrorBoundary>
          </div>
        )}
      </div>
    </aside>
  )
}

interface BodyProps {
  selected: NonNullable<GlobalSelected>
  mode: 'view' | 'edit'
  isAdmin: boolean
  onExitEdit: () => void
  onCreated: () => void
  onClose: () => void
}

function Body({ selected, mode, isAdmin, onExitEdit, onCreated, onClose }: BodyProps) {
  if (selected.kind === 'new') {
    return (
      <CreateBranch
        kind={selected.preselectKind}
        projectId={selected.projectId}
        groupId={selected.groupId}
        onCreated={onCreated}
        onCancel={onClose}
      />
    )
  }
  if (selected.kind === 'material') {
    return (
      <MaterialBranch
        entityId={selected.entityId}
        mode={mode}
        onExitEdit={onExitEdit}
        onCancel={onExitEdit}
      />
    )
  }
  if (selected.kind === 'part') {
    if (selected.projectId == null)
      return <span className="text-sm text-destructive">Project context missing.</span>
    return (
      <PartBranch
        projectId={selected.projectId}
        entityId={selected.entityId}
        mode={mode}
        onExitEdit={onExitEdit}
        onCancel={onExitEdit}
      />
    )
  }
  if (selected.kind === 'assembly') {
    if (selected.projectId == null)
      return <span className="text-sm text-destructive">Project context missing.</span>
    return (
      <AssemblyBranch
        projectId={selected.projectId}
        entityId={selected.entityId}
        mode={mode}
        onExitEdit={onExitEdit}
        onCancel={onExitEdit}
      />
    )
  }
  // group
  return (
    <GroupBranch
      groupId={selected.entityId}
      mode={mode}
      onSaved={onExitEdit}
      onCancel={onExitEdit}
    />
  )
}

function MaterialBranch({
  entityId,
  mode,
  onExitEdit,
  onCancel,
}: {
  entityId: number
  mode: 'view' | 'edit'
  onExitEdit: () => void
  onCancel: () => void
}) {
  const { data } = useSuspenseQuery({
    queryKey: getAppsCatalogApiGetMaterialQueryKey(entityId),
    queryFn: async ({ signal }) =>
      (await appsCatalogApiGetMaterial(entityId, { signal })) as unknown as MaterialOut,
  })
  if (mode === 'edit') {
    return (
      <MaterialForm
        projectId={0}
        mode="edit"
        initialValues={data}
        onSuccess={onExitEdit}
        onCancel={onCancel}
      />
    )
  }
  // Global view has no single project context — pass 0 so the used-in query
  // stays disabled (`projectId > 0` guard).
  return <MaterialView m={data} projectId={0} />
}

function PartBranch({
  projectId,
  entityId,
  mode,
  onExitEdit,
  onCancel,
}: {
  projectId: number
  entityId: number
  mode: 'view' | 'edit'
  onExitEdit: () => void
  onCancel: () => void
}) {
  const { data } = useSuspenseQuery({
    queryKey: getAppsBomApiGetPartQueryKey(projectId, entityId),
    queryFn: async ({ signal }) =>
      (await appsBomApiGetPart(projectId, entityId, { signal })) as unknown as PartOut,
  })
  if (mode === 'edit') {
    return (
      <PartForm
        projectId={projectId}
        mode="edit"
        initialValues={data}
        requireProjectPicker
        onSuccess={onExitEdit}
        onCancel={onCancel}
      />
    )
  }
  return <PartView p={data} projectId={projectId} />
}

function AssemblyBranch({
  projectId,
  entityId,
  mode,
  onExitEdit,
  onCancel,
}: {
  projectId: number
  entityId: number
  mode: 'view' | 'edit'
  onExitEdit: () => void
  onCancel: () => void
}) {
  const { data } = useSuspenseQuery({
    queryKey: getAppsBomApiGetAssemblyQueryKey(projectId, entityId),
    queryFn: async ({ signal }) =>
      (await appsBomApiGetAssembly(projectId, entityId, { signal })) as unknown as AssemblyOut,
  })
  if (mode === 'edit') {
    return (
      <AssemblyForm
        projectId={projectId}
        mode="edit"
        initialValues={data}
        requireProjectPicker
        onSuccess={onExitEdit}
        onCancel={onCancel}
      />
    )
  }
  return <AssemblyView a={data} projectId={projectId} />
}

function GroupBranch({
  groupId,
  mode,
  onSaved,
  onCancel,
}: {
  groupId: number
  mode: 'view' | 'edit'
  onSaved: () => void
  onCancel: () => void
}) {
  const { data } = useSuspenseQuery({
    queryKey: getAppsBomApiGetGroupQueryKey(groupId),
    queryFn: async ({ signal }) =>
      (await appsBomApiGetGroup(groupId, { signal })) as unknown as NomenclatureGroupOut,
  })
  if (mode === 'edit') {
    return <GlobalGroupForm initialValues={data} onSaved={onSaved} onCancel={onCancel} />
  }
  return <GlobalGroupView group={data} />
}

function CreateBranch({
  kind,
  projectId,
  groupId,
  onCreated,
  onCancel,
}: {
  kind: NodeKind
  projectId: number | null
  groupId: number | null
  onCreated: () => void
  onCancel: () => void
}) {
  if (kind === 'material') {
    return (
      <MaterialForm
        projectId={projectId ?? 0}
        mode="create"
        initialGroupId={groupId}
        onSuccess={onCreated}
        onCancel={onCancel}
      />
    )
  }
  if (kind === 'part') {
    return (
      <PartForm
        projectId={projectId ?? 0}
        mode="create"
        requireProjectPicker
        initialGroupId={groupId}
        onSuccess={onCreated}
        onCancel={onCancel}
      />
    )
  }
  return (
    <AssemblyForm
      projectId={projectId ?? 0}
      mode="create"
      requireProjectPicker
      initialGroupId={groupId}
      onSuccess={onCreated}
      onCancel={onCancel}
    />
  )
}

function headerTitleFor(selected: GlobalSelected, mode: 'view' | 'edit'): string {
  if (!selected) return messages.bom.inspector.emptyState.title
  const i = messages.bom.inspector.titles
  if (selected.kind === 'new') {
    const k = selected.preselectKind
    return { material: i.createMaterial, part: i.createPart, assembly: i.createAssembly }[k]
  }
  if (selected.kind === 'group') return mode === 'edit' ? 'Редагування папки' : 'Папка'
  if (mode === 'edit') {
    return { material: i.editMaterial, part: i.editPart, assembly: i.editAssembly }[selected.kind]
  }
  return `${{ material: i.viewMaterial, part: i.viewPart, assembly: i.viewAssembly }[selected.kind]} #${selected.entityId}`
}

function subtitleFor(mode: 'view' | 'edit', selected: GlobalSelected): string {
  if (!selected) return ''
  if (selected.kind === 'new') return messages.bom.inspector.subtitles.create
  if (mode === 'edit') return messages.bom.inspector.subtitles.edit
  return messages.bom.inspector.subtitles.view
}
