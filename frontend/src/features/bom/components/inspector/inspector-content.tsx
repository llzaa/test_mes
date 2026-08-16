import {
  appsBomApiGetAssembly,
  appsBomApiGetPart,
  appsCatalogApiGetMaterial,
  getAppsBomApiGetAssemblyQueryKey,
  getAppsBomApiGetPartQueryKey,
  getAppsCatalogApiGetMaterialQueryKey,
} from '@/lib/api/generated/endpoints'
import type { AssemblyOut } from '@/lib/api/generated/types.ts/assemblyOut'
import type { MaterialOut } from '@/lib/api/generated/types.ts/materialOut'
import type { PartOut } from '@/lib/api/generated/types.ts/partOut'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Suspense } from 'react'
import { ErrorBoundary } from 'react-error-boundary'

import type { NodeKind, SelectedNodeRef } from '../../types'
import { AssemblyView, MaterialView, PartView } from './view-mode-fields'

export function kindTitle(selected: SelectedNodeRef | null): string {
  if (!selected) return ''
  return `${kindLabel(selected.kind)} #${selected.entityId}`
}

function kindLabel(kind: NodeKind): string {
  return {
    material: messages.bom.inspector.titles.viewMaterial,
    part: messages.bom.inspector.titles.viewPart,
    assembly: messages.bom.inspector.titles.viewAssembly,
  }[kind]
}

interface InspectorContentProps {
  projectId: number
  selected: SelectedNodeRef
}

/**
 * Container-agnostic body of the inspector. Resolves the selection into a
 * fetch + Suspense + ErrorBoundary frame for an existing entity. Read-only —
 * editing has been removed from this page (admins manage entities via the
 * global Nomenclature page).
 */
export function InspectorContent({ projectId, selected }: InspectorContentProps) {
  return (
    <ErrorBoundary resetKeys={[selected.kind, selected.entityId]} fallback={<ErrorFallback />}>
      <Suspense fallback={<LoadingFallback />}>
        <EntityShell
          key={`${selected.kind}-${selected.entityId}`}
          projectId={projectId}
          kind={selected.kind}
          entityId={selected.entityId}
        />
      </Suspense>
    </ErrorBoundary>
  )
}

interface EntityShellProps {
  projectId: number
  kind: NodeKind
  entityId: number
}

function EntityShell(props: EntityShellProps) {
  const { kind } = props
  if (kind === 'material') return <MaterialEntityLoader {...props} />
  if (kind === 'part') return <PartEntityLoader {...props} />
  return <AssemblyEntityLoader {...props} />
}

function LoadingFallback() {
  return <span className="text-sm text-muted-foreground">{messages.common.loading}</span>
}

function ErrorFallback() {
  return <span className="text-sm text-destructive">Не вдалося завантажити</span>
}

function MaterialEntityLoader({ projectId, entityId }: EntityShellProps) {
  const { data } = useSuspenseQuery({
    queryKey: getAppsCatalogApiGetMaterialQueryKey(entityId),
    queryFn: async ({ signal }) =>
      (await appsCatalogApiGetMaterial(entityId, { signal })) as unknown as MaterialOut,
  })
  return <MaterialView m={data} projectId={projectId} />
}

function PartEntityLoader({ projectId, entityId }: EntityShellProps) {
  const { data } = useSuspenseQuery({
    queryKey: getAppsBomApiGetPartQueryKey(projectId, entityId),
    queryFn: async ({ signal }) =>
      (await appsBomApiGetPart(projectId, entityId, { signal })) as unknown as PartOut,
  })
  return <PartView p={data} projectId={projectId} />
}

function AssemblyEntityLoader({ projectId, entityId }: EntityShellProps) {
  const { data } = useSuspenseQuery({
    queryKey: getAppsBomApiGetAssemblyQueryKey(projectId, entityId),
    queryFn: async ({ signal }) =>
      (await appsBomApiGetAssembly(projectId, entityId, { signal })) as unknown as AssemblyOut,
  })
  return <AssemblyView a={data} projectId={projectId} />
}
